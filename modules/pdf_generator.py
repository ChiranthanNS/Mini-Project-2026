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

    def __init__(self, title: str, width: float = CONTENT_W, logo_path: Optional[str] = None, primary_color: str = "#156082"):
        super().__init__()
        self.title = title.upper()
        self.width = width
        self.height = 66.0
        self.logo_path = logo_path if (logo_path and Path(logo_path).exists()) else None
        self.primary_color = primary_color

    def wrap(self, availWidth, availHeight):
        return self.width, self.height

    def draw(self):
        c = self.canv
        c.saveState()

        # Subtle warm neutral background matching Page 1 (#EBE8E7)
        rule_x0 = 10.0
        rule_x1 = self.width - 10.0
        c.setFillColor(colors.HexColor("#EBE8E7"))
        c.rect(rule_x0, 4.0, rule_x1 - rule_x0, self.height - 9.5, fill=1, stroke=0)

        # Top double rules & bottom rule in reference teal-blue (#156082)
        c.setStrokeColor(colors.HexColor(self.primary_color))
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

        # Centered category heading in reference theme color
        c.setFillColor(colors.HexColor(self.primary_color))
        font_size = 22 if len(self.title) <= 22 else 18
        c.setFont(FONT_BOLD, font_size)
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
            total_row_gaps = self.row_gap * max(0, len(self.img_rows) - 1)
            avail_img_h = max(
                40.0,
                self.max_height - (self.pad_top + self.ph + gap + self.pad_bot + total_row_gaps),
            )
            pure_imgs_h = sum(max(d[2] for d in r) for r in self.img_rows)
            if pure_imgs_h > 0:
                scale = min(1.0, avail_img_h / pure_imgs_h)
                self.img_rows = [
                    [(p, dw * scale, dh * scale) for p, dw, dh in row]
                    for row in self.img_rows
                ]
                self.imgs_h = pure_imgs_h * scale + total_row_gaps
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
        self.page_offset = 0
        self.skip_first_page_footer = True

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages + self.page_offset)
            super().showPage()
        super().save()

    def draw_page_decorations(self, total_pages: int):
        if self.skip_first_page_footer and self._pageNumber == 1:
            return

        self.saveState()
        self.setFont(FONT_REG, 8.5)
        self.setFillColor(colors.HexColor("#4B5563"))

        margin = MARGIN_X
        footer_dept = getattr(self, "footer_dept", "Academic Newsletter")
        page_str = f"Page {self._pageNumber + self.page_offset} of {total_pages}"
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
        self.logo_error = None
        self._logo_cache: Dict[str, Path] = {}

    def _validate_logo(self, logo_path: Optional[str]) -> Optional[Path]:
        """
        Validate uploaded logo file.
        
        Checks:
        - Format: PNG, JPG, or JPEG
        - File size: < 5MB
        - Dimensions: >= 200x200 pixels
        
        Args:
            logo_path: Path to logo file (can be None or string)
            
        Returns:
            Path object if valid, None if invalid or not provided
            
        Side effects:
            Sets self.logo_error with error message if validation fails
        """
        self.logo_error = None
        
        # Return None if no logo provided
        if not logo_path:
            return None

        cache_key = str(logo_path)
        if cache_key in self._logo_cache and self._logo_cache[cache_key].exists():
            return self._logo_cache[cache_key]
        
        try:
            # Convert to Path object
            logo_file = Path(logo_path)
            
            # Check if file exists
            if not logo_file.exists():
                self.logo_error = "Logo file does not exist"
                return None
            
            # Check file format (case-insensitive)
            valid_extensions = {'.png', '.jpg', '.jpeg'}
            file_ext = logo_file.suffix.lower()
            if file_ext not in valid_extensions:
                self.logo_error = f"Invalid logo format. Must be PNG, JPG, or JPEG (got {file_ext})"
                return None
            
            # Check file size (< 5MB = 5 * 1024 * 1024 bytes)
            max_size = 5 * 1024 * 1024
            file_size = logo_file.stat().st_size
            if file_size >= max_size:
                file_size_mb = file_size / (1024 * 1024)
                self.logo_error = f"Logo file too large: {file_size_mb:.2f}MB (max 5MB)"
                return None
            
            # Check dimensions using PIL and auto-resize if > 1000px
            try:
                with PILImage.open(logo_file) as img:
                    width, height = img.size
                    
                    if width < 200 or height < 200:
                        self.logo_error = f"Logo dimensions too small: {width}x{height} (minimum 200x200)"
                        return None

                    if width > 1000 or height > 1000:
                        resized = img.copy()
                        resized.thumbnail((1000, 1000), PILImage.Resampling.LANCZOS)
                        resized_path = self.output_path.parent / f"resized_{logo_file.name}"
                        resized.save(resized_path)
                        logo_file = resized_path
            except Exception as e:
                self.logo_error = f"Failed to read logo image: {str(e)}"
                return None
            
            # All validations passed
            self._logo_cache[cache_key] = logo_file
            return logo_file
            
        except Exception as e:
            self.logo_error = f"Logo validation error: {str(e)}"
            return None

    def _get_proportional_dimensions(
        self, orig_width: float, orig_height: float, max_w: float, max_h: float
    ) -> Tuple[float, float]:
        """
        Calculate proportional dimensions to fit image within max_w x max_h while preserving aspect ratio.
        
        Args:
            orig_width: Original image width
            orig_height: Original image height
            max_w: Maximum allowed width
            max_h: Maximum allowed height
            
        Returns:
            Tuple of (width, height) that fits within constraints while maintaining aspect ratio
        """
        if orig_width <= 0 or orig_height <= 0:
            return max_w, max_h
        
        # Calculate scale factor to fit within both dimensions
        scale = min(max_w / float(orig_width), max_h / float(orig_height))
        
        return orig_width * scale, orig_height * scale

    def _build_fixed_first_page(self, c: canvas.Canvas, settings: Dict, page_width: float, page_height: float) -> None:
        """
        Render cover page with absolute positioning matching reference newsletter layout.
        
        Layout coordinates (from bottom):
        - Logo: (center_x, 650), max width 180pt, max height 120pt
        - Institution name: (center_x, 580), 20pt Helvetica-Bold
        - Horizontal divider: y=560, width=400pt, 2pt thickness
        - Report title: (center_x, 520), 26pt Helvetica-Bold
        - Volume/Issue: (center_x, 490), 14pt Helvetica
        - Metadata table: starting at y=420, 4 rows with borders
        - Compilation date: (center_x, 50), 11pt Helvetica-Oblique
        
        Args:
            c: ReportLab Canvas object
            settings: Dictionary containing institution_name, department_name, report_title,
                     volume_issue, reporting_period, logo_path, primary_color, secondary_color,
                     total_events
            page_width: Page width in points
            page_height: Page height in points
        
        Validates: Requirements 1.1, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8
        """
        center_x = page_width / 2
        
        # Logo rendering
        logo_path = settings.get("logo_path")
        if logo_path:
            validated_logo = self._validate_logo(logo_path)
            if validated_logo and validated_logo.exists():
                try:
                    # Load image to get original dimensions
                    with PILImage.open(validated_logo) as img:
                        orig_w, orig_h = img.size
                    
                    # Calculate proportional dimensions (max 180x120)
                    logo_w, logo_h = self._get_proportional_dimensions(orig_w, orig_h, 180, 120)
                    
                    # Draw logo centered at y=650
                    c.drawImage(str(validated_logo), center_x - logo_w/2, 650, width=logo_w, height=logo_h)
                except Exception as e:
                    # Fallback: logo validation or loading failed, skip rendering
                    pass
        
        # Institution name (uppercase, centered, 20pt Helvetica-Bold)
        institution_name = settings.get("institution_name", "")
        if institution_name:
            c.setFont("Helvetica-Bold", 20)
            c.drawCentredString(center_x, 580, institution_name.upper())
        
        # Horizontal divider (y=560, width=400pt, 2pt thickness)
        divider_width = 400
        secondary_color = settings.get("secondary_color", "#D97706")
        c.setStrokeColor(colors.HexColor(secondary_color))
        c.setLineWidth(2)
        c.line(center_x - divider_width/2, 560, center_x + divider_width/2, 560)
        
        # Report title (bold, uppercase, centered, 26pt)
        report_title = settings.get("report_title", "Department Event Newsletter")
        c.setFont("Helvetica-Bold", 26)
        c.drawCentredString(center_x, 520, report_title.upper())
        
        # Volume/Issue (centered, 14pt Helvetica)
        volume_issue = settings.get("volume_issue", "")
        if volume_issue:
            c.setFont("Helvetica", 14)
            c.drawCentredString(center_x, 490, volume_issue)
        
        # Metadata table (starting at y=420)
        # Table structure: 4 rows with label and value columns
        table_data = [
            ["Department:", settings.get("department_name", "")],
            ["Reporting Period:", settings.get("reporting_period", "")],
            ["Total Events:", f"{settings.get('total_events', 0)} Events"],
            ["Compilation Date:", datetime.now().strftime("%B %d, %Y")]
        ]
        
        table_y_start = 420
        row_height = 25
        col_widths = [160, 240]
        table_width = sum(col_widths)
        table_x_start = center_x - table_width / 2
        
        # Draw table with borders
        c.setStrokeColor(colors.grey)
        c.setLineWidth(0.5)
        
        for row_idx, (label, value) in enumerate(table_data):
            y = table_y_start - (row_idx * row_height)
            
            # Draw cell borders
            # Left column (label)
            c.rect(table_x_start, y - row_height, col_widths[0], row_height)
            # Right column (value)
            c.rect(table_x_start + col_widths[0], y - row_height, col_widths[1], row_height)
            
            # Alternating row backgrounds (light grey for even rows)
            if row_idx % 2 == 0:
                c.setFillColor(colors.HexColor("#F9FAFB"))
                c.rect(table_x_start, y - row_height, table_width, row_height, fill=1, stroke=0)
                c.setStrokeColor(colors.grey)
            
            # Draw text in cells
            # Label (bold, left-aligned with padding)
            c.setFillColor(colors.black)
            c.setFont("Helvetica-Bold", 11)
            c.drawString(table_x_start + 10, y - 15, label)
            
            # Value (regular, left-aligned with padding)
            c.setFont("Helvetica", 11)
            c.drawString(table_x_start + col_widths[0] + 10, y - 15, value)
        
        # Compilation date footer (centered, italic, 11pt)
        c.setFillColor(colors.grey)
        c.setFont("Helvetica-Oblique", 11)
        compilation_text = f"Compiled on {datetime.now().strftime('%B %d, %Y')}"
        c.drawCentredString(center_x, 50, compilation_text)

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
        from config import ASSETS_DIR
        default_cover_pdf = ASSETS_DIR / "default_cover_page.pdf"
        use_default_cover = bool(report_settings.get("use_default_cover", True)) and default_cover_pdf.exists()

        build_target = self.output_path.with_suffix(".body_tmp.pdf") if use_default_cover else self.output_path

        doc = SimpleDocTemplate(
            str(build_target),
            pagesize=(PAGE_W, PAGE_H),
            leftMargin=MARGIN_X,
            rightMargin=MARGIN_X,
            topMargin=26,
            bottomMargin=32,
        )

        flowables = []

        # ----------------------------------------------------
        # 1. COVER PAGE (rendered via onFirstPage callback, or prepended from default_cover_page.pdf)
        # ----------------------------------------------------
        # Extract settings for first page callback
        inst_name = report_settings.get("institution_name", "Institution")
        dept_name = report_settings.get("department_name", "Department")
        report_title = report_settings.get("report_title", "Department Event Newsletter")
        academic_year = report_settings.get("academic_year", "")
        reporting_period = report_settings.get("reporting_period", "")
        logo_path = report_settings.get("logo_path")
        primary_color = report_settings.get("primary_color", "#1E3A8A")
        secondary_color = report_settings.get("secondary_color", "#D97706")
        
        # Prepare settings for _build_fixed_first_page
        first_page_settings = {
            "institution_name": inst_name,
            "department_name": dept_name,
            "report_title": report_title,
            "volume_issue": report_settings.get("volume_issue", ""),
            "reporting_period": report_settings.get("reporting_period", ""),
            "logo_path": logo_path,
            "primary_color": primary_color,
            "secondary_color": secondary_color,
            "total_events": len(events),
        }
        
        # Add page break only when ReportLab renders the cover page itself
        if not use_default_cover:
            flowables.append(PageBreak())

        # ----------------------------------------------------
        # 2. EXECUTIVE SUMMARY & STATISTICS PAGE
        # ----------------------------------------------------
        flowables.append(Paragraph("EXECUTIVE SUMMARY & EVENT METRICS", self.styles["SectionHeading"]))
        flowables.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor(primary_color), spaceAfter=15))

        summary_p = (
            f"This newsletter provides a structured compilation of <b>{len(events)} Events</b> conducted during the "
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
            flowables.append(CategoryHeaderFlowable(cat, width=CONTENT_W, logo_path=logo_path, primary_color=primary_color))
            flowables.append(Spacer(1, 10))

            for ev in cat_events:
                photos = [p for p in ev.get("images", []) if Path(p).exists()][:6]
                para = self._build_event_paragraph(ev)
                card = OrnateEventCard(para, photos, width=CONTENT_W, max_height=690.0)
                flowables.append(card)
                flowables.append(Spacer(1, 10))

        def _draw_theme_background(canvas_obj):
            """Draw the reference warm off-white (#EBE8E7) background and subtle border frame."""
            canvas_obj.saveState()
            canvas_obj.setFillColor(colors.HexColor("#EBE8E7"))
            canvas_obj.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
            canvas_obj.setStrokeColor(colors.HexColor("#156082"))
            canvas_obj.setLineWidth(1.5)
            canvas_obj.rect(18, 18, PAGE_W - 36, PAGE_H - 36, fill=0, stroke=1)
            canvas_obj.restoreState()

        def on_first_page(canvas_obj, doc_obj):
            if use_default_cover:
                _draw_theme_background(canvas_obj)
                canvas_obj.header_text = f"{inst_name} — {report_title}"
                canvas_obj.footer_dept = dept_name
                canvas_obj.page_offset = 1
                canvas_obj.skip_first_page_footer = False
            else:
                self._build_fixed_first_page(
                    canvas_obj,
                    first_page_settings,
                    PAGE_W,
                    PAGE_H,
                )

        def on_later_pages(canvas_obj, doc_obj):
            _draw_theme_background(canvas_obj)
            canvas_obj.header_text = f"{inst_name} — {report_title}"
            canvas_obj.footer_dept = dept_name
            if use_default_cover:
                canvas_obj.page_offset = 1
                canvas_obj.skip_first_page_footer = False

        doc.build(
            flowables,
            canvasmaker=NumberedCanvas,
            onFirstPage=on_first_page,
            onLaterPages=on_later_pages,
        )

        if use_default_cover:
            import pymupdf as fitz
            cover_doc = fitz.open(str(default_cover_pdf))
            body_doc = fitz.open(str(build_target))
            merged_doc = fitz.open()
            # Scale Page 1 to exact PAGE_W x PAGE_H so all pages have identical dimensions
            cover_page = merged_doc.new_page(width=PAGE_W, height=PAGE_H)
            cover_page.show_pdf_page(fitz.Rect(0, 0, PAGE_W, PAGE_H), cover_doc, 0)
            merged_doc.insert_pdf(body_doc)
            cover_doc.close()
            body_doc.close()
            merged_doc.save(str(self.output_path))
            merged_doc.close()
            try:
                build_target.unlink()
            except Exception:
                pass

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
