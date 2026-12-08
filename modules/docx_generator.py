"""
DOCX Newsletter Generator.
Produces a Word-compatible .docx newsletter matching the Reference PDF's structure and alignment:
  - Cover page with institution details
  - Executive summary table
  - Category-wise event sections starting on fresh pages with double-ruled headings
  - Framed event cards with description first, then centered photographs below
  - Georgia 10.5pt typography and cantSplit rows so text and photos never separate
"""

from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime

from PIL import Image as PILImage
from docx import Document
from docx.shared import Inches, Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

from modules.statistics import StatisticsEngine


def _hex_to_rgb(hex_color: str):
    """Convert #RRGGBB hex string to (r, g, b) tuple."""
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))


def _set_cell_bg(cell, hex_color: str):
    """Set table cell background color via OOXML shading."""
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color.lstrip("#"))
    tcPr.append(shd)


def _set_cell_margins(cell, top=180, bottom=180, left=240, right=240):
    """Set OOXML cell padding in dxa (1 pt = 20 dxa)."""
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def _set_cell_borders(cell, color="000000", sz="12", val="single"):
    """Set clean outer border on a single-cell event frame."""
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = OxmlElement("w:tcBorders")
    for side in ("top", "left", "bottom", "right"):
        b = OxmlElement(f"w:{side}")
        b.set(qn("w:val"), val)
        b.set(qn("w:sz"), sz)
        b.set(qn("w:space"), "0")
        b.set(qn("w:color"), color)
        tcBorders.append(b)
    tcPr.append(tcBorders)


def _set_borderless_table(tbl):
    """Remove all borders from an inner photo-grid table."""
    tblPr = tbl._tbl.tblPr
    tblBorders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        b = OxmlElement(f"w:{side}")
        b.set(qn("w:val"), "none")
        tblBorders.append(b)
    tblPr.append(tblBorders)


def _prevent_row_split(row):
    """Keep an event card together on one page (w:cantSplit)."""
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def _add_category_header(doc: Document, title: str):
    """Add Reference-style double-ruled centered category heading."""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(12)
    pPr = p._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    for side, val, sz in [("top", "double", "12"), ("bottom", "single", "8")]:
        b = OxmlElement(f"w:{side}")
        b.set(qn("w:val"), val)
        b.set(qn("w:sz"), sz)
        b.set(qn("w:space"), "6")
        b.set(qn("w:color"), "1E1C1C")
        pBdr.append(b)
    pPr.append(pBdr)
    run = p.add_run(title.upper())
    run.font.name = "Georgia"
    run.font.size = Pt(20)
    run.font.color.rgb = RGBColor(0, 0, 0)


class DocxNewsletterGenerator:
    """Generates a Word (.docx) newsletter from the final approved event state."""

    def __init__(self, output_path: Path):
        self.output_path = output_path
        self.output_path.parent.mkdir(parents=True, exist_ok=True)

    def _fit_inches(self, img_path: Path, max_w: float, max_h: float) -> float:
        """Compute proportional width in inches respecting both max_w and max_h."""
        try:
            with PILImage.open(img_path) as im:
                w, h = im.size
            if w <= 0 or h <= 0:
                return max_w
            scale = min(max_w / float(w), max_h / float(h))
            return w * scale
        except Exception:
            return max_w

    def generate_docx(
        self,
        events: List[Dict],
        categories: List[str],
        report_settings: Dict,
        color_map: Optional[Dict] = None,
    ) -> Path:
        """Build and write the DOCX document."""
        doc = Document()

        # Base style: Georgia 10.5pt
        normal_style = doc.styles["Normal"]
        normal_style.font.name = "Georgia"
        normal_style.font.size = Pt(10.5)

        # Page margins matching Reference A4 proportions
        for section in doc.sections:
            section.page_width = Cm(21.0)
            section.page_height = Cm(29.7)
            section.top_margin = Cm(1.5)
            section.bottom_margin = Cm(1.5)
            section.left_margin = Cm(1.5)
            section.right_margin = Cm(1.5)

        inst_name = report_settings.get("institution_name", "Institution")
        dept_name = report_settings.get("department_name", "Department")
        report_title = report_settings.get("report_title", "Department Event Newsletter")
        subtitle = report_settings.get("subtitle", "")
        academic_year = report_settings.get("academic_year", "")
        reporting_period = report_settings.get("reporting_period", "")
        logo_path = report_settings.get("logo_path")
        primary_hex = report_settings.get("primary_color", "#1E3A8A").lstrip("#")
        secondary_hex = report_settings.get("secondary_color", "#D97706").lstrip("#")
        primary_rgb = _hex_to_rgb("#" + primary_hex)
        secondary_rgb = _hex_to_rgb("#" + secondary_hex)

        # ----------------------------------------------------------------
        # 1. COVER PAGE
        # ----------------------------------------------------------------
        if logo_path and Path(logo_path).exists():
            try:
                p_logo = doc.add_paragraph()
                p_logo.alignment = WD_ALIGN_PARAGRAPH.CENTER
                run_logo = p_logo.add_run()
                run_logo.add_picture(str(logo_path), width=Inches(1.5))
            except Exception:
                pass

        p_inst = doc.add_paragraph()
        p_inst.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run_inst = p_inst.add_run(inst_name.upper())
        run_inst.font.name = "Georgia"
        run_inst.font.bold = True
        run_inst.font.size = Pt(20)
        run_inst.font.color.rgb = RGBColor(*primary_rgb)

        p_dept = doc.add_paragraph()
        p_dept.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run_dept = p_dept.add_run(dept_name)
        run_dept.font.name = "Georgia"
        run_dept.font.size = Pt(13)
        run_dept.font.color.rgb = RGBColor(55, 65, 81)

        p_divider = doc.add_paragraph("─" * 50)
        p_divider.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_divider.runs[0].font.color.rgb = RGBColor(*secondary_rgb)

        p_title = doc.add_paragraph()
        p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run_title = p_title.add_run(report_title.upper())
        run_title.font.name = "Georgia"
        run_title.font.bold = True
        run_title.font.size = Pt(24)
        run_title.font.color.rgb = RGBColor(*primary_rgb)

        if subtitle:
            p_sub = doc.add_paragraph()
            p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run_sub = p_sub.add_run(subtitle)
            run_sub.font.name = "Georgia"
            run_sub.font.italic = True
            run_sub.font.size = Pt(12)
            run_sub.font.color.rgb = RGBColor(75, 85, 99)

        doc.add_paragraph()

        meta_table = doc.add_table(rows=4, cols=2)
        meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        meta_data = [
            ("Academic Year", academic_year),
            ("Reporting Period", reporting_period),
            ("Total Events", f"{len(events)} Events"),
            ("Compiled On", datetime.now().strftime("%B %d, %Y")),
        ]
        for row_idx, (label, value) in enumerate(meta_data):
            row = meta_table.rows[row_idx]
            lc, vc = row.cells[0], row.cells[1]
            lc.text = label
            vc.text = value
            lc.paragraphs[0].runs[0].font.bold = True
            lc.paragraphs[0].runs[0].font.size = Pt(9.5)
            vc.paragraphs[0].runs[0].font.size = Pt(9.5)

        doc.add_page_break()

        # ----------------------------------------------------------------
        # 2. EXECUTIVE SUMMARY
        # ----------------------------------------------------------------
        h_exec = doc.add_heading("Executive Summary & Event Metrics", level=1)
        h_exec.runs[0].font.name = "Georgia"
        h_exec.runs[0].font.color.rgb = RGBColor(*primary_rgb)

        summary_text = (
            f"This newsletter provides a structured compilation of {len(events)} events conducted during "
            f"the academic session {academic_year} ({reporting_period}). All events have been categorised "
            "and verified to reflect departmental contributions across co-curricular, technical, and "
            "community outreach domains."
        )
        p_summary = doc.add_paragraph(summary_text)
        p_summary.runs[0].font.name = "Georgia"
        p_summary.runs[0].font.size = Pt(10.5)

        doc.add_paragraph()

        cat_counts = StatisticsEngine.get_category_counts(events, categories)
        summary_stats = StatisticsEngine.get_summary_stats(events, categories)

        stats_tbl = doc.add_table(rows=1, cols=3)
        stats_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        stats_tbl.style = "Table Grid"
        hdr_cells = stats_tbl.rows[0].cells
        for cell, label in zip(hdr_cells, ["Category", "Count", "Share (%)"]):
            cell.text = label
            run = cell.paragraphs[0].runs[0]
            run.font.name = "Georgia"
            run.font.bold = True
            run.font.color.rgb = RGBColor(255, 255, 255)
            run.font.size = Pt(9.5)
            _set_cell_bg(cell, "#" + primary_hex)

        for cat in categories:
            cnt = cat_counts.get(cat, 0)
            pct = summary_stats["category_percentages"].get(cat, 0.0)
            row = stats_tbl.add_row()
            row.cells[0].text = cat
            row.cells[1].text = str(cnt)
            row.cells[2].text = f"{pct}%"
            for cell in row.cells:
                cell.paragraphs[0].runs[0].font.name = "Georgia"
                cell.paragraphs[0].runs[0].font.size = Pt(9.5)

        total_row = stats_tbl.add_row()
        for cell, val in zip(total_row.cells, ["TOTAL", str(len(events)), "100.0%"]):
            cell.text = val
            run = cell.paragraphs[0].runs[0]
            run.font.name = "Georgia"
            run.font.bold = True
            run.font.size = Pt(9.5)
            _set_cell_bg(cell, "E2E8F0")

        # ----------------------------------------------------------------
        # 3. CATEGORY-WISE EVENT SECTIONS (Reference Layout)
        # ----------------------------------------------------------------
        active_cats = [c for c in categories if cat_counts.get(c, 0) > 0]

        for cat in active_cats:
            cat_events = [e for e in events if e.get("category") == cat]
            if not cat_events:
                continue

            doc.add_page_break()
            _add_category_header(doc, cat)

            for ev in cat_events:
                event_name = (ev.get("event_name") or "").strip()
                desc = (ev.get("description") or "").strip()
                photos = [Path(p) for p in ev.get("images", []) if Path(p).exists()]

                # Build framed paragraph block (top rule -> text -> centered photos -> bottom rule)
                p_top = doc.add_paragraph()
                p_top.paragraph_format.space_before = Pt(4)
                p_top.paragraph_format.space_after = Pt(6)
                p_top.paragraph_format.keep_with_next = True
                pPr = p_top._p.get_or_add_pPr()
                pBdr = OxmlElement("w:pBdr")
                top_b = OxmlElement("w:top")
                top_b.set(qn("w:val"), "single")
                top_b.set(qn("w:sz"), "12")
                top_b.set(qn("w:space"), "4")
                top_b.set(qn("w:color"), "000000")
                pBdr.append(top_b)
                pPr.append(pBdr)

                has_text = False
                if event_name and event_name.lower() != "untitled event":
                    if not desc or event_name.lower() not in desc.lower():
                        r_title = p_top.add_run(event_name)
                        r_title.font.name = "Georgia"
                        r_title.font.bold = True
                        r_title.font.size = Pt(10.5)
                        has_text = True
                        if desc:
                            p_top.add_run("\n")

                if desc:
                    paras = [pt.strip() for pt in desc.split("\n\n") if pt.strip()]
                    for idx_para, para_text in enumerate(paras):
                        target_p = p_top if idx_para == 0 else doc.add_paragraph()
                        target_p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                        target_p.paragraph_format.left_indent = Inches(0.15)
                        target_p.paragraph_format.right_indent = Inches(0.15)
                        target_p.paragraph_format.space_before = Pt(0)
                        target_p.paragraph_format.space_after = Pt(6)
                        target_p.paragraph_format.line_spacing = 1.25
                        target_p.paragraph_format.keep_together = True
                        if photos or idx_para < len(paras) - 1:
                            target_p.paragraph_format.keep_with_next = True
                        r_desc = target_p.add_run(para_text)
                        r_desc.font.name = "Georgia"
                        r_desc.font.size = Pt(10.5)
                        has_text = True
                elif has_text:
                    p_top.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    p_top.paragraph_format.left_indent = Inches(0.15)
                    p_top.paragraph_format.right_indent = Inches(0.15)

                # Photographs centered below description
                if len(photos) == 1:
                    p_img = doc.add_paragraph()
                    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    p_img.paragraph_format.space_before = Pt(4)
                    p_img.paragraph_format.space_after = Pt(4)
                    p_img.paragraph_format.keep_with_next = True
                    w_in = self._fit_inches(photos[0], 3.7, 2.0)
                    p_img.add_run().add_picture(str(photos[0]), width=Inches(w_in))
                elif len(photos) > 1:
                    for i in range(0, len(photos), 2):
                        pair = photos[i:i + 2]
                        if len(pair) == 1:
                            p_img = doc.add_paragraph()
                            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                            p_img.paragraph_format.space_before = Pt(4)
                            p_img.paragraph_format.space_after = Pt(4)
                            p_img.paragraph_format.keep_with_next = True
                            w_in = self._fit_inches(pair[0], 3.4, 1.8)
                            p_img.add_run().add_picture(str(pair[0]), width=Inches(w_in))
                        else:
                            img_tbl = doc.add_table(rows=1, cols=2)
                            img_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                            img_tbl.autofit = False
                            _set_borderless_table(img_tbl)
                            _prevent_row_split(img_tbl.rows[0])
                            for j, photo_path in enumerate(pair):
                                icell = img_tbl.rows[0].cells[j]
                                icell.width = Inches(3.2)
                                icell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                                _set_cell_margins(icell, top=40, bottom=40, left=60, right=60)
                                ip = icell.paragraphs[0]
                                ip.alignment = WD_ALIGN_PARAGRAPH.CENTER
                                ip.paragraph_format.space_before = Pt(0)
                                ip.paragraph_format.space_after = Pt(0)
                                w_in = self._fit_inches(photo_path, 2.95, 1.75)
                                try:
                                    ip.add_run().add_picture(str(photo_path), width=Inches(w_in))
                                except Exception:
                                    pass

                # Bottom border closing the event card
                p_bot = doc.add_paragraph()
                p_bot.paragraph_format.space_before = Pt(0)
                p_bot.paragraph_format.space_after = Pt(10)
                pPr_b = p_bot._p.get_or_add_pPr()
                pBdr_b = OxmlElement("w:pBdr")
                bot_b = OxmlElement("w:bottom")
                bot_b.set(qn("w:val"), "single")
                bot_b.set(qn("w:sz"), "12")
                bot_b.set(qn("w:space"), "4")
                bot_b.set(qn("w:color"), "000000")
                pBdr_b.append(bot_b)
                pPr_b.append(pBdr_b)

        doc.save(str(self.output_path))
        return self.output_path
