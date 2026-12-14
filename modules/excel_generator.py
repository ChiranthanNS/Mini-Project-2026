"""
Excel Report Generator.
Produces an .xlsx file with:
  - "Summary" sheet: category counts, percentages, and a pie chart
  - "Full Event List" sheet: every event as a row with all fields
  - Per-category sheets: one sheet per active category
"""

from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime

import openpyxl
from openpyxl import Workbook
from openpyxl.styles import (
    Font, PatternFill, Alignment, Border, Side, GradientFill
)
from openpyxl.chart import PieChart, Reference
from openpyxl.chart.series import DataPoint
from openpyxl.utils import get_column_letter

from modules.statistics import StatisticsEngine


def _hex_fill(hex_color: str) -> PatternFill:
    """Return a solid PatternFill for the given #RRGGBB hex color."""
    color = hex_color.lstrip("#")
    return PatternFill(start_color=color, end_color=color, fill_type="solid")


def _thin_border() -> Border:
    thin = Side(style="thin", color="CBD5E1")
    return Border(left=thin, right=thin, top=thin, bottom=thin)


def _auto_width(ws, min_width: int = 12, max_width: int = 50):
    """Auto-size columns in a worksheet based on content length."""
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            if cell.value:
                max_len = max(max_len, len(str(cell.value)))
        ws.column_dimensions[col_letter].width = min(max(max_len + 2, min_width), max_width)


class ExcelReportGenerator:
    """Generates an Excel (.xlsx) report from the final approved event state."""

    def __init__(self, output_path: Path):
        self.output_path = output_path
        self.output_path.parent.mkdir(parents=True, exist_ok=True)

    def generate_excel(
        self,
        events: List[Dict],
        categories: List[str],
        report_settings: Dict,
        color_map: Optional[Dict] = None,
    ) -> Path:
        """Build and write the Excel workbook."""
        wb = Workbook()
        # Remove default sheet
        default_ws = wb.active
        wb.remove(default_ws)

        primary_hex = report_settings.get("primary_color", "#1E3A8A").lstrip("#")
        secondary_hex = report_settings.get("secondary_color", "#D97706").lstrip("#")
        inst_name = report_settings.get("institution_name", "Institution")
        dept_name = report_settings.get("department_name", "Department")
        report_title = report_settings.get("report_title", "Event Newsletter")
        academic_year = report_settings.get("academic_year", "")
        reporting_period = report_settings.get("reporting_period", "")

        cat_counts = StatisticsEngine.get_category_counts(events, categories)
        summary_stats = StatisticsEngine.get_summary_stats(events, categories)

        # ----------------------------------------------------------------
        # Sheet 1: Summary
        # ----------------------------------------------------------------
        ws_summary = wb.create_sheet("Summary")

        # Header block
        ws_summary.merge_cells("A1:E1")
        ws_summary["A1"] = inst_name.upper()
        ws_summary["A1"].font = Font(bold=True, size=14, color="FFFFFF")
        ws_summary["A1"].fill = _hex_fill("#" + primary_hex)
        ws_summary["A1"].alignment = Alignment(horizontal="center", vertical="center")
        ws_summary.row_dimensions[1].height = 28

        ws_summary.merge_cells("A2:E2")
        ws_summary["A2"] = dept_name
        ws_summary["A2"].font = Font(size=11, color="374151")
        ws_summary["A2"].alignment = Alignment(horizontal="center")

        ws_summary.merge_cells("A3:E3")
        ws_summary["A3"] = f"{report_title}  |  {academic_year}  |  {reporting_period}"
        ws_summary["A3"].font = Font(italic=True, size=10, color="6B7280")
        ws_summary["A3"].alignment = Alignment(horizontal="center")

        ws_summary.append([])  # row 4 blank

        # Column headers row 5
        headers = ["Category", "Event Count", "Share (%)", "", ""]
        ws_summary.append(headers)
        for col_idx, hdr in enumerate(headers, start=1):
            cell = ws_summary.cell(row=5, column=col_idx)
            cell.font = Font(bold=True, size=10, color="FFFFFF")
            cell.fill = _hex_fill("#" + primary_hex)
            cell.border = _thin_border()
            cell.alignment = Alignment(horizontal="center")

        # Data rows
        for row_idx, cat in enumerate(categories, start=6):
            cnt = cat_counts.get(cat, 0)
            pct = summary_stats["category_percentages"].get(cat, 0.0)
            cat_color = (color_map or {}).get(cat, "#6B7280")

            ws_summary.cell(row=row_idx, column=1).value = cat
            ws_summary.cell(row=row_idx, column=2).value = cnt
            ws_summary.cell(row=row_idx, column=3).value = pct

            # Colour-code category name cell
            ws_summary.cell(row=row_idx, column=1).fill = _hex_fill(cat_color)
            ws_summary.cell(row=row_idx, column=1).font = Font(color="FFFFFF", bold=True, size=9)

            for col_idx in range(1, 4):
                ws_summary.cell(row=row_idx, column=col_idx).border = _thin_border()
                ws_summary.cell(row=row_idx, column=col_idx).alignment = Alignment(horizontal="center")

        # Total row
        total_row = 6 + len(categories)
        ws_summary.cell(row=total_row, column=1).value = "TOTAL"
        ws_summary.cell(row=total_row, column=2).value = len(events)
        ws_summary.cell(row=total_row, column=3).value = "100.0%"
        for col_idx in range(1, 4):
            cell = ws_summary.cell(row=total_row, column=col_idx)
            cell.font = Font(bold=True, size=10)
            cell.fill = _hex_fill("#E2E8F0")
            cell.border = _thin_border()
            cell.alignment = Alignment(horizontal="center")

        # Pie chart
        active_cats = [c for c in categories if cat_counts.get(c, 0) > 0]
        if active_cats:
            # Build a mini data range for the chart in a hidden area (column G onwards)
            chart_data_start = 6
            ws_summary.cell(row=chart_data_start - 1, column=7).value = "Category"
            ws_summary.cell(row=chart_data_start - 1, column=8).value = "Count"
            for i, cat in enumerate(active_cats):
                ws_summary.cell(row=chart_data_start + i, column=7).value = cat
                ws_summary.cell(row=chart_data_start + i, column=8).value = cat_counts[cat]

            pie = PieChart()
            pie.title = "Event Distribution by Category"
            labels = Reference(ws_summary, min_col=7, min_row=chart_data_start,
                                max_row=chart_data_start + len(active_cats) - 1)
            data = Reference(ws_summary, min_col=8, min_row=chart_data_start - 1,
                              max_row=chart_data_start + len(active_cats) - 1)
            pie.add_data(data, titles_from_data=True)
            pie.set_categories(labels)
            pie.style = 10
            pie.width = 14
            pie.height = 10
            ws_summary.add_chart(pie, "A" + str(total_row + 3))

        # Metadata footer
        ws_summary.cell(row=total_row + 2, column=1).value = (
            f"Compiled on {datetime.now().strftime('%B %d, %Y')}  |  "
            f"Total Events: {len(events)}"
        )
        ws_summary.cell(row=total_row + 2, column=1).font = Font(italic=True, size=9, color="9CA3AF")

        _auto_width(ws_summary)

        # ----------------------------------------------------------------
        # Sheet 2: Full Event List
        # ----------------------------------------------------------------
        ws_all = wb.create_sheet("Full Event List")

        all_headers = [
            "No.", "Event Name", "Category", "Date", "Time", "Venue",
            "Organizer", "Department", "Club / Chapter",
            "Participants", "Team Size", "Confidence (%)",
            "Confidence Level", "Needs Review", "Source File",
        ]
        ws_all.append(all_headers)
        for col_idx, hdr in enumerate(all_headers, start=1):
            cell = ws_all.cell(row=1, column=col_idx)
            cell.font = Font(bold=True, size=9, color="FFFFFF")
            cell.fill = _hex_fill("#" + primary_hex)
            cell.border = _thin_border()
            cell.alignment = Alignment(horizontal="center", wrap_text=True)
        ws_all.row_dimensions[1].height = 20

        for ev_idx, ev in enumerate(events, start=1):
            cat = ev.get("category", "Other")
            cat_color = (color_map or {}).get(cat, "#6B7280").lstrip("#")
            row_data = [
                ev_idx,
                ev.get("event_name", ""),
                cat,
                ev.get("date", ""),
                ev.get("time", ""),
                ev.get("venue", ""),
                ev.get("organizer", ""),
                ev.get("department", ""),
                ev.get("club", ""),
                ev.get("participants", ""),
                ev.get("team_size", ""),
                int(ev.get("confidence", 0.0) * 100),
                ev.get("confidence_level", "LOW"),
                "Yes" if ev.get("needs_review") else "No",
                ev.get("source_file", ""),
            ]
            ws_all.append(row_data)
            row_num = ws_all.max_row
            # Colour category cell
            ws_all.cell(row=row_num, column=3).fill = _hex_fill("#" + cat_color)
            ws_all.cell(row=row_num, column=3).font = Font(color="FFFFFF", size=9)
            # Needs review highlighting
            if ev.get("needs_review"):
                ws_all.cell(row=row_num, column=14).fill = _hex_fill("#FEF9C3")
                ws_all.cell(row=row_num, column=14).font = Font(color="92400E", bold=True, size=9)
            for col_idx in range(1, len(all_headers) + 1):
                ws_all.cell(row=row_num, column=col_idx).border = _thin_border()
                ws_all.cell(row=row_num, column=col_idx).font = Font(size=9)
                ws_all.cell(row=row_num, column=col_idx).alignment = Alignment(wrap_text=True, vertical="top")

        _auto_width(ws_all)
        # Freeze header row
        ws_all.freeze_panes = "A2"

        # ----------------------------------------------------------------
        # Sheets 3+: Per-category sheets
        # ----------------------------------------------------------------
        import re as _re
        for cat in active_cats:
            cat_events = [e for e in events if e.get("category") == cat]
            if not cat_events:
                continue

            # Worksheet names max 31 chars in Excel and cannot contain \ / ? * [ ] :
            safe_cat = _re.sub(r'[\\/?*\[\]:]', '-', cat).strip()
            sheet_name = safe_cat[:28] + "..." if len(safe_cat) > 31 else safe_cat
            if sheet_name in wb.sheetnames:
                sheet_name = f"{sheet_name[:27]}_{len(wb.sheetnames)}"
            ws_cat = wb.create_sheet(sheet_name)

            cat_color_hex = (color_map or {}).get(cat, "#1E3A8A").lstrip("#")

            # Category header
            ws_cat.merge_cells("A1:H1")
            ws_cat["A1"] = f"{cat.upper()}  —  {len(cat_events)} Events"
            ws_cat["A1"].font = Font(bold=True, size=13, color="FFFFFF")
            ws_cat["A1"].fill = _hex_fill("#" + cat_color_hex)
            ws_cat["A1"].alignment = Alignment(horizontal="center", vertical="center")
            ws_cat.row_dimensions[1].height = 26

            cat_headers = ["No.", "Event Name", "Date", "Venue", "Organizer",
                           "Participants", "Confidence (%)", "Description"]
            ws_cat.append(cat_headers)
            for col_idx, hdr in enumerate(cat_headers, start=1):
                cell = ws_cat.cell(row=2, column=col_idx)
                cell.font = Font(bold=True, size=9, color="FFFFFF")
                cell.fill = _hex_fill("#475569")
                cell.border = _thin_border()
                cell.alignment = Alignment(horizontal="center")

            for ev_idx, ev in enumerate(cat_events, start=1):
                desc = (ev.get("description", "") or "")
                desc_short = desc[:200] + "..." if len(desc) > 200 else desc
                row_data = [
                    ev_idx,
                    ev.get("event_name", ""),
                    ev.get("date", ""),
                    ev.get("venue", ""),
                    ev.get("organizer", ""),
                    ev.get("participants", ""),
                    int(ev.get("confidence", 0.0) * 100),
                    desc_short,
                ]
                ws_cat.append(row_data)
                row_num = ws_cat.max_row
                for col_idx in range(1, len(cat_headers) + 1):
                    ws_cat.cell(row=row_num, column=col_idx).border = _thin_border()
                    ws_cat.cell(row=row_num, column=col_idx).font = Font(size=9)
                    ws_cat.cell(row=row_num, column=col_idx).alignment = Alignment(
                        wrap_text=True, vertical="top"
                    )
                # Alternate row shading
                if ev_idx % 2 == 0:
                    for col_idx in range(1, len(cat_headers) + 1):
                        ws_cat.cell(row=row_num, column=col_idx).fill = _hex_fill("#F8FAFC")

            ws_cat.freeze_panes = "A3"
            _auto_width(ws_cat)
            ws_cat.column_dimensions["H"].width = 40  # description column wider

        # Default active sheet is the 1st sheet ("Summary")
        wb.active = 0
        wb.save(str(self.output_path))
        return self.output_path
