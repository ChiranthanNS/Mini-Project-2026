"""
Publication-Quality PDF Newsletter Generator using ReportLab.
Matches the Reference Output layout:
  - Cover page and Executive Summary & Metrics page
  - Category-wise sections starting on fresh pages with double-ruled headers
  - 8-segment concave-corner ornate event cards (description first, centered photos below)
  - Georgia typography (with Times-Roman fallback) and running Page X of Y footers
Strictly generates from the final user-approved state.
"""

from pathlib import Path
from typing import Dict, List, Optional, Tuple
from datetime import datetime
from PIL import Image as PILImage

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_CENTER
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    Flowable,
    HRFlowable,
    Image as RLImage,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from modules.image_processor import ImageProcessor
from modules.statistics import StatisticsEngine
from config import CATEGORY_COLORS


PAGE_W = 595.5
PAGE_H = 842.25
MARGIN_X = 36.0
CONTENT_W = PAGE_W - 2 * MARGIN_X  # 523.5 pt


def _register_fonts() -> Tuple[str, str, str]:
    """Register Georgia fonts on Windows if available, else fall back to Times."""
    candidates = {
        "Georgia": Path(r"C:\Windows\Fonts\georgia.ttf"),
        "Georgia-Bold": Path(r"C:\Windows\Fonts\georgiab.ttf"),
        "Georgia-Italic": Path(r"C:\Windows\Fonts\georgiai.ttf"),
    }
    try:
        if all(p.exists() for p in candidates.values()):
            for name, path in candidates.items():
                if name not in pdfmetrics.getRegisteredFontNames():
                    pdfmetrics.registerFont(TTFont(name, str(path)))
            return "Georgia", "Georgia-Bold", "Georgia-Italic"
    except Exception:
        pass
    return "Times-Roman", "Times-Bold", "Times-Italic"


FONT_REG, FONT_BOLD, FONT_ITALIC = _register_fonts()


def _xml_escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _fit_dims(w: float, h: float, max_w: float, max_h: float) -> Tuple[float, float]:
    if w <= 0 or h <= 0:
        return max_w, max_h
    scale = min(max_w / float(w), max_h / float(h))
    return w * scale, h * scale


class CategoryHeaderFlowable(Flowable):
    """Reference-style double-ruled category header with optional logo and centered title."""

    def __init__(self, title: str, width: float = CONTENT_W, logo_path: Optional[str] = None):
        super().__init__()
        self.title = title.upper()
        self.width = width
        self.height = 66.0
        self.logo_path = logo_path if (logo_path and Path(logo_path).exists()) else None

    def wrap(self, availWidth, availHeight):
        return self.width, self.height

    def draw(self):
        c = self.canv
        c.saveState()

        # Top double rules & bottom rule
        rule_x0 = 10.0
        rule_x1 = self.width - 10.0
        c.setStrokeColorRGB(0.1176, 0.1098, 0.1098)
        c.setLineWidth(2.25)
        c.line(rule_x0, self.height - 2.0, rule_x1, self.height - 2.0)
        c.setLineWidth(1.50)
        c.line(rule_x0, self.height - 5.5, rule_x1, self.height - 5.5)
        c.line(rule_x0, 4.0, rule_x1, 4.0)

        # Optional left logo
        if self.logo_path:
            try:
                with PILImage.open(self.logo_path) as im:
                    lw, lh = _fit_dims(im.size[0], im.size[1], 56.0, 50.0)
                c.drawImage(
                    self.logo_path,
                    rule_x0,
                    6.0 + (52.0 - lh) / 2.0,
                    width=lw,
                    height=lh,
                    mask="auto",
                )
            except Exception:
                pass

        # Centered category heading
        c.setFillColorRGB(0, 0, 0)
        font_size = 22 if len(self.title) <= 22 else 18
        c.setFont(FONT_REG, font_size)
        c.drawCentredString(self.width / 2.0, 23.0, self.title)
        c.restoreState()


class OrnateEventCard(Flowable):
    """
    Reference-style 8-segment concave-corner ornate frame containing:
      1. Event description (and bold event title if not already in description)
      2. Centered photo grid below the text (1 centered, or rows of 2 centered)
    """

    def __init__(
        self,
        paragraph: Paragraph,
        image_paths: List[str],
        width: float = CONTENT_W,
        max_height: float = 680.0,
    ):
        super().__init__()
        self.paragraph = paragraph
        self.width = width
        self.max_height = max_height
        self.pad_x = 18.0
        self.pad_top = 13.0
        self.pad_bot = 13.0
        self.text_w = self.width - 2 * self.pad_x
        self.text_img_gap = 9.0
        self.row_gap = 8.0
        self.col_gap = 18.0

        self.images_meta = []
        for p in image_paths:
            try:
                with PILImage.open(p) as im:
                    self.images_meta.append((p, im.size[0], im.size[1]))
            except Exception:
                continue

        self.pw, self.ph = self.paragraph.wrap(self.text_w, 2000)
        self.img_rows, self.imgs_h = self._compute_image_rows()

        gap = self.text_img_gap if (self.ph > 0 and self.img_rows) else 0.0
        total_h = self.pad_top + self.ph + gap + self.imgs_h + self.pad_bot

        # Scale images down proportionally if card exceeds single-page height
        if total_h > self.max_height and self.img_rows and self.imgs_h > 0:
            avail_img_h = max(60.0, self.max_height - (self.pad_top + self.ph + gap + self.pad_bot))
            scale = avail_img_h / self.imgs_h
            self.img_rows = [
                [(p, dw * scale, dh * scale) for p, dw, dh in row]
                for row in self.img_rows
            ]
            self.imgs_h = avail_img_h
            total_h = self.pad_top + self.ph + gap + self.imgs_h + self.pad_bot

        self.height = total_h

    def _compute_image_rows(self):
        if not self.images_meta:
            return [], 0.0
        rows = []
        if len(self.images_meta) == 1:
            p, w, h = self.images_meta[0]
            dw, dh = _fit_dims(w, h, min(270.0, self.text_w), 140.0)
            rows.append([(p, dw, dh)])
        else:
            for i in range(0, len(self.images_meta), 2):
                pair = self.images_meta[i:i + 2]
                if len(pair) == 1:
                    p, w, h = pair[0]
                    dw, dh = _fit_dims(w, h, min(250.0, self.text_w), 130.0)
                    rows.append([(p, dw, dh)])
                else:
                    max_each_w = (self.text_w - self.col_gap) / 2.0
                    p1, w1, h1 = pair[0]
                    p2, w2, h2 = pair[1]
                    d1 = _fit_dims(w1, h1, min(215.0, max_each_w), 128.0)
                    d2 = _fit_dims(w2, h2, min(215.0, max_each_w), 128.0)
                    target_h = min(d1[1], d2[1], 128.0)
                    d1 = _fit_dims(w1, h1, min(215.0, max_each_w), target_h)
                    d2 = _fit_dims(w2, h2, min(215.0, max_each_w), target_h)
                    rows.append([(p1, d1[0], d1[1]), (p2, d2[0], d2[1])])
        total_h = sum(max(d[2] for d in r) for r in rows) + self.row_gap * (len(rows) - 1)
        return rows, total_h

    def wrap(self, availWidth, availHeight):
        return self.width, self.height

    def draw(self):
        c = self.canv
        x0, y0 = 0.0, 0.0
        x1, y1 = self.width, self.height
        r = 15.6
        k = 0.55228475 * r

        c.saveState()
        c.setStrokeColorRGB(0, 0, 0)
        c.setLineWidth(2.0)
        p = c.beginPath()
        p.moveTo(x1 - r, y1)
        p.lineTo(x0 + r, y1)
        p.curveTo(x0 + r, y1 - k, x0 + k, y1 - r, x0, y1 - r)
        p.lineTo(x0, y0 + r)
        p.curveTo(x0 + k, y0 + r, x0 + r, y0 + k, x0 + r, y0)
        p.lineTo(x1 - r, y0)
        p.curveTo(x1 - r, y0 + k, x1 - k, y0 + r, x1, y0 + r)
        p.lineTo(x1, y1 - r)
        p.curveTo(x1 - k, y1 - r, x1 - r, y1 - k, x1 - r, y1)
        c.drawPath(p, stroke=1, fill=0)

        # Draw text at top of card
        if self.ph > 0:
            self.paragraph.drawOn(c, self.pad_x, self.height - self.pad_top - self.ph)

        # Draw centered image rows below text
        if self.img_rows:
            gap = self.text_img_gap if self.ph > 0 else 0.0
            img_y_cursor = self.height - self.pad_top - self.ph - gap
            for row in self.img_rows:
                row_h = max(dh for _, _, dh in row)
                cgap = self.col_gap if len(row) > 1 else 0.0
                row_w = sum(dw for _, dw, _ in row) + cgap * (len(row) - 1)
                ix = (self.width - row_w) / 2.0
                for img_path, dw, dh in row:
                    iy = img_y_cursor - row_h + (row_h - dh) / 2.0
                    c.drawImage(img_path, ix, iy, width=dw, height=dh, mask="auto")
                    ix += dw + cgap
                img_y_cursor -= (row_h + self.row_gap)

        c.restoreState()


class NumberedCanvas(canvas.Canvas):
    """
    Two-pass canvas that dynamically calculates total pages
    and prints subtle 'Page X of Y' footers on pages 2+.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []
        self.header_text = "Department Event Newsletter"
        self.footer_dept = "Academic Newsletter"

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            super().showPage()
        super().save()

    def draw_page_decorations(self, total_pages: int):
        if self._pageNumber == 1:
            return

        self.saveState()
        self.setFont(FONT_REG, 8.5)
        self.setFillColor(colors.HexColor("#4B5563"))

        margin = MARGIN_X
        footer_dept = getattr(self, "footer_dept", "Academic Newsletter")
        page_str = f"Page {self._pageNumber} of {total_pages}"
        self.drawString(margin, 16, footer_dept)
        self.drawRightString(PAGE_W - margin, 16, page_str)
        self.restoreState()


class PDFNewsletterGenerator:
    """Generates the professional academic event newsletter PDF matching the reference layout."""

    def __init__(self, output_path: Path):
        self.output_path = output_path
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self.styles = getSampleStyleSheet()
        self._init_custom_styles()

    def _init_custom_styles(self):
        """Create typography styles matching the reference Georgia formatting."""
        self.styles.add(
            ParagraphStyle(
                name="CoverInst",
                parent=self.styles["Normal"],
                fontName=FONT_BOLD,
                fontSize=20,
                leading=25,
                textColor=colors.HexColor("#1E3A8A"),
                alignment=TA_CENTER,
                spaceAfter=6,
            )
        )
        self.styles.add(
            ParagraphStyle(
                name="CoverDept",
                parent=self.styles["Normal"],
                fontName=FONT_REG,
                fontSize=14,
                leading=18,
                textColor=colors.HexColor("#374151"),
                alignment=TA_CENTER,
                spaceAfter=20,
            )
        )
        self.styles.add(
            ParagraphStyle(
                name="CoverTitle",
                parent=self.styles["Normal"],
                fontName=FONT_BOLD,
                fontSize=26,
                leading=32,
                textColor=colors.HexColor("#1E3A8A"),
                alignment=TA_CENTER,
                spaceAfter=10,
            )
        )
        self.styles.add(
            ParagraphStyle(
                name="CoverSubtitle",
                parent=self.styles["Normal"],
                fontName=FONT_ITALIC,
                fontSize=13,
                leading=17,
                textColor=colors.HexColor("#4B5563"),
                alignment=TA_CENTER,
                spaceAfter=25,
            )
        )
        self.styles.add(
            ParagraphStyle(
                name="SectionHeading",
                parent=self.styles["Normal"],
                fontName=FONT_BOLD,
                fontSize=17,
                leading=22,
                textColor=colors.HexColor("#1E3A8A"),
                spaceBefore=10,
                spaceAfter=8,
                keepWithNext=True,
            )
        )
        self.styles.add(
            ParagraphStyle(
                name="EventMetaText",
                parent=self.styles["Normal"],
                fontName=FONT_REG,
                fontSize=9.5,
                leading=13,
                textColor=colors.HexColor("#374151"),
            )
        )
        self.styles.add(
            ParagraphStyle(
                name="EventDescText",
                parent=self.styles["Normal"],
                fontName=FONT_REG,
                fontSize=10.5,
                leading=14.2,
                textColor=colors.black,
                alignment=TA_LEFT,
            )
        )
        self.styles.add(
            ParagraphStyle(
                name="HeaderCell",
                parent=self.styles["Normal"],
                fontName=FONT_BOLD,
                fontSize=9.5,
                leading=13,
                textColor=colors.white,
            )
        )

    def _build_event_paragraph(self, ev: Dict) -> Paragraph:
        """Build a clean, left-aligned Georgia paragraph preserving event name and description."""
        event_name = (ev.get("event_name") or "").strip()
        description = (ev.get("description") or "").strip()

        parts = []
        if event_name and event_name.lower() != "untitled event":
            # Include event_name in bold if not already present in description
            if not description or event_name.lower() not in description.lower():
                parts.append(f"<b>{_xml_escape(event_name)}</b>")

        if description:
            lines = [_xml_escape(ln) for ln in description.splitlines()]
            parts.append("<br/>".join(lines))

        if not parts:
            parts.append("<i>Event details unavailable</i>")

        html = "<br/>".join(parts)
        return Paragraph(html, self.styles["EventDescText"])

    def generate_pdf(
        self,
        events: List[Dict],
        categories: List[str],
        report_settings: Dict,
        temp_dir: Path,
        color_map: Optional[Dict] = None,
    ) -> Path:
        """Build and write the PDF document based on final approved events state."""
        doc = SimpleDocTemplate(
            str(self.output_path),
            pagesize=(PAGE_W, PAGE_H),
            leftMargin=MARGIN_X,
            rightMargin=MARGIN_X,
            topMargin=26,
            bottomMargin=32,
        )

        flowables = []

        # ----------------------------------------------------
        # 1. COVER PAGE
        # ----------------------------------------------------
        inst_name = report_settings.get("institution_name", "Institution")
        dept_name = report_settings.get("department_name", "Department")
        report_title = report_settings.get("report_title", "Department Event Newsletter")
        subtitle = report_settings.get("subtitle", "")
        academic_year = report_settings.get("academic_year", "")
        reporting_period = report_settings.get("reporting_period", "")
        logo_path = report_settings.get("logo_path")
        primary_color = report_settings.get("primary_color", "#1E3A8A")
        secondary_color = report_settings.get("secondary_color", "#D97706")

        flowables.append(Spacer(1, 20))

        if logo_path and Path(logo_path).exists():
            try:
                with PILImage.open(logo_path) as pimg:
                    orig_w, orig_h = pimg.size
                w, h = ImageProcessor.get_proportional_dimensions(orig_w, orig_h, 140, 100)
                rl_logo = RLImage(str(logo_path), width=w, height=h)
                rl_logo.hAlign = "CENTER"
                flowables.append(rl_logo)
                flowables.append(Spacer(1, 15))
            except Exception:
                pass

        flowables.append(Paragraph(_xml_escape(inst_name.upper()), self.styles["CoverInst"]))
        flowables.append(Paragraph(_xml_escape(dept_name), self.styles["CoverDept"]))
        flowables.append(HRFlowable(width="80%", thickness=2, color=colors.HexColor(secondary_color), spaceAfter=25))
        flowables.append(Paragraph(_xml_escape(report_title.upper()), self.styles["CoverTitle"]))
        if subtitle:
            flowables.append(Paragraph(_xml_escape(subtitle), self.styles["CoverSubtitle"]))
        else:
            flowables.append(Spacer(1, 15))

        meta_data = [
            [
                Paragraph("<b>Academic Year:</b>", self.styles["EventMetaText"]),
                Paragraph(_xml_escape(academic_year), self.styles["EventMetaText"]),
            ],
            [
                Paragraph("<b>Reporting Period:</b>", self.styles["EventMetaText"]),
                Paragraph(_xml_escape(reporting_period), self.styles["EventMetaText"]),
            ],
            [
                Paragraph("<b>Total Events Documented:</b>", self.styles["EventMetaText"]),
                Paragraph(f"<b>{len(events)} Events</b>", self.styles["EventMetaText"]),
            ],
            [
                Paragraph("<b>Date of Compilation:</b>", self.styles["EventMetaText"]),
                Paragraph(datetime.now().strftime("%B %d, %Y"), self.styles["EventMetaText"]),
            ],
        ]
        meta_table = Table(meta_data, colWidths=[160, 220])
        meta_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
                ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#CBD5E1")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
            ])
        )
        meta_table.hAlign = "CENTER"
        flowables.append(meta_table)
        flowables.append(PageBreak())

        # ----------------------------------------------------
        # 2. EXECUTIVE SUMMARY & STATISTICS PAGE
        # ----------------------------------------------------
        flowables.append(Paragraph("EXECUTIVE SUMMARY & EVENT METRICS", self.styles["SectionHeading"]))
        flowables.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor(primary_color), spaceAfter=15))

        summary_p = (
            f"This newsletter provides a structured compilation of <b>{len(events)} events</b> conducted during the "
            f"academic session {_xml_escape(academic_year)} ({_xml_escape(reporting_period)}). All events have been categorized and verified "
            "to reflect departmental contributions across co-curricular, technical, and community outreach domains."
        )
        flowables.append(Paragraph(summary_p, self.styles["EventDescText"]))
        flowables.append(Spacer(1, 12))

        cat_counts = StatisticsEngine.get_category_counts(events, categories)
        summary_stats = StatisticsEngine.get_summary_stats(events, categories)

        table_rows = [[
            Paragraph("<b>Category</b>", self.styles["HeaderCell"]),
            Paragraph("<b>Count</b>", self.styles["HeaderCell"]),
            Paragraph("<b>Share (%)</b>", self.styles["HeaderCell"]),
        ]]
        for cat in categories:
            cnt = cat_counts.get(cat, 0)
            pct = summary_stats["category_percentages"].get(cat, 0.0)
            table_rows.append([
                Paragraph(f"<b>{_xml_escape(cat)}</b>", self.styles["EventMetaText"]),
                Paragraph(str(cnt), self.styles["EventMetaText"]),
                Paragraph(f"{pct}%", self.styles["EventMetaText"]),
            ])
        table_rows.append([
            Paragraph("<b>TOTAL</b>", self.styles["EventMetaText"]),
            Paragraph(f"<b>{len(events)}</b>", self.styles["EventMetaText"]),
            Paragraph("<b>100.0%</b>", self.styles["EventMetaText"]),
        ])

        stats_table = Table(table_rows, colWidths=[220, 80, 90])
        stats_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(primary_color)),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E2E8F0")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("ALIGN", (1, 0), (-1, -1), "CENTER"),
            ])
        )
        stats_table.hAlign = "CENTER"
        flowables.append(stats_table)
        flowables.append(Spacer(1, 15))

        chart_png_path = temp_dir / "pdf_pie_chart.png"
        chart_path = StatisticsEngine.generate_matplotlib_pie_chart(
            cat_counts, chart_png_path, color_map=color_map
        )
        if chart_path and chart_path.exists():
            rl_chart = RLImage(str(chart_path), width=390, height=260)
            rl_chart.hAlign = "CENTER"
            flowables.append(rl_chart)

        # ----------------------------------------------------
        # 3. CATEGORY-WISE EVENT SECTIONS (Reference Layout)
        # ----------------------------------------------------
        available_categories = [cat for cat in categories if cat_counts.get(cat, 0) > 0]

        for cat in available_categories:
            cat_events = [e for e in events if e.get("category") == cat]
            if not cat_events:
                continue

            flowables.append(PageBreak())
            flowables.append(CategoryHeaderFlowable(cat, width=CONTENT_W, logo_path=logo_path))
            flowables.append(Spacer(1, 10))

            for ev in cat_events:
                photos = [p for p in ev.get("images", []) if Path(p).exists()]
                para = self._build_event_paragraph(ev)
                card = OrnateEventCard(para, photos, width=CONTENT_W, max_height=690.0)
                flowables.append(card)
                flowables.append(Spacer(1, 10))

        def on_first_page(canvas_obj, doc_obj):
            pass

        def on_later_pages(canvas_obj, doc_obj):
            canvas_obj.header_text = f"{inst_name} — {report_title}"
            canvas_obj.footer_dept = dept_name

        doc.build(
            flowables,
            canvasmaker=NumberedCanvas,
            onFirstPage=on_first_page,
            onLaterPages=on_later_pages,
        )

        return self.output_path

    def _build_photo_layout_reference(self, image_paths: List[str]) -> Optional[Table]:
        """Legacy helper kept for backward compatibility if called directly."""
        if not image_paths:
            return None
        rl_images = []
        for p in image_paths:
            try:
                with PILImage.open(p) as img:
                    orig_w, orig_h = img.size
                rl_images.append((p, orig_w, orig_h))
            except Exception:
                continue
        if not rl_images:
            return None

        if len(rl_images) == 1:
            p, ow, oh = rl_images[0]
            w, h = _fit_dims(ow, oh, 270.0, 140.0)
            t = Table([[RLImage(p, width=w, height=h)]], colWidths=[CONTENT_W])
            t.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER")]))
            return t

        grid_rows = []
        for i in range(0, len(rl_images), 2):
            row_cells = []
            for j in range(2):
                if i + j < len(rl_images):
                    p, ow, oh = rl_images[i + j]
                    w, h = _fit_dims(ow, oh, 215.0, 128.0)
                    row_cells.append(RLImage(p, width=w, height=h))
                else:
                    row_cells.append("")
            grid_rows.append(row_cells)
        t = Table(grid_rows, colWidths=[CONTENT_W / 2.0, CONTENT_W / 2.0])
        t.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        return t
