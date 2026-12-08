"""
Export Module Unit Tests.
Covers DOCX, Excel, and all-three-format generation with correctness verification.
"""

import shutil
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import BASE_DIR, ASSETS_DIR, DEFAULT_REPORT_SETTINGS
from modules.keyword_manager import KeywordManager
from modules.docx_generator import DocxNewsletterGenerator
from modules.excel_generator import ExcelReportGenerator
from modules.pdf_generator import PDFNewsletterGenerator


SAMPLE_PHOTO = ASSETS_DIR / "sample_docs" / "gen_ai_workshop.jpg"
SAMPLE_PHOTO_2 = ASSETS_DIR / "sample_docs" / "hackathon_teams.jpg"


def _make_events(n: int = 3):
    """Create n simple test events."""
    categories = ["Workshop", "Hackathon", "Seminar / Guest Lecture"]
    events = []
    for i in range(n):
        events.append({
            "id": f"ev_export_{i}",
            "event_name": f"Test Event {i + 1}",
            "category": categories[i % len(categories)],
            "date": f"{10 + i} September 2026",
            "time": "10:00 AM",
            "venue": f"Room {i + 101}",
            "organizer": "Department of CSE",
            "department": "CSE",
            "club": "IEEE",
            "participants": str(50 + i * 10),
            "team_size": "4",
            "description": f"This is a detailed description for test event number {i + 1}.",
            "images": [str(SAMPLE_PHOTO)] if SAMPLE_PHOTO.exists() else [],
            "confidence": 0.92,
            "confidence_level": "HIGH",
            "needs_review": False,
            "source_file": "test.pdf",
        })
    return events


class TestDocxGenerator(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.test_dir = BASE_DIR / "temp" / "test_export_docx"
        cls.test_dir.mkdir(parents=True, exist_ok=True)
        cls.km = KeywordManager()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.test_dir, ignore_errors=True)

    def test_docx_produces_valid_file(self):
        events = _make_events(3)
        out_path = self.test_dir / "test_output.docx"
        gen = DocxNewsletterGenerator(out_path)
        result_path = gen.generate_docx(
            events=events,
            categories=self.km.get_categories(),
            report_settings=DEFAULT_REPORT_SETTINGS,
            color_map=self.km.colors,
        )
        self.assertTrue(result_path.exists())
        self.assertGreater(result_path.stat().st_size, 0)

        # Verify it can be opened as a valid DOCX
        import docx as python_docx
        doc = python_docx.Document(str(result_path))
        # Should have paragraphs
        all_text = "\n".join(p.text for p in doc.paragraphs)
        self.assertIn("Test Event 1", all_text)

    def test_docx_contains_all_events(self):
        events = _make_events(5)
        out_path = self.test_dir / "test_all_events.docx"
        gen = DocxNewsletterGenerator(out_path)
        gen.generate_docx(
            events=events,
            categories=self.km.get_categories(),
            report_settings=DEFAULT_REPORT_SETTINGS,
        )
        import docx as python_docx
        doc = python_docx.Document(str(out_path))
        all_text = "\n".join(p.text for p in doc.paragraphs)
        for i in range(1, 6):
            self.assertIn(f"Test Event {i}", all_text)

    def test_docx_with_no_photos_no_crash(self):
        events = _make_events(2)
        for ev in events:
            ev["images"] = []  # No photos
        out_path = self.test_dir / "test_no_photos.docx"
        gen = DocxNewsletterGenerator(out_path)
        # Should not raise
        gen.generate_docx(
            events=events,
            categories=self.km.get_categories(),
            report_settings=DEFAULT_REPORT_SETTINGS,
        )
        self.assertTrue(out_path.exists())


class TestExcelGenerator(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.test_dir = BASE_DIR / "temp" / "test_export_excel"
        cls.test_dir.mkdir(parents=True, exist_ok=True)
        cls.km = KeywordManager()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.test_dir, ignore_errors=True)

    def test_excel_produces_valid_file(self):
        events = _make_events(4)
        out_path = self.test_dir / "test_output.xlsx"
        gen = ExcelReportGenerator(out_path)
        result = gen.generate_excel(
            events=events,
            categories=self.km.get_categories(),
            report_settings=DEFAULT_REPORT_SETTINGS,
            color_map=self.km.colors,
        )
        self.assertTrue(result.exists())
        self.assertGreater(result.stat().st_size, 0)

    def test_excel_has_required_sheets(self):
        import openpyxl
        events = _make_events(4)
        out_path = self.test_dir / "test_sheets.xlsx"
        gen = ExcelReportGenerator(out_path)
        gen.generate_excel(
            events=events,
            categories=self.km.get_categories(),
            report_settings=DEFAULT_REPORT_SETTINGS,
            color_map=self.km.colors,
        )
        wb = openpyxl.load_workbook(str(out_path))
        sheet_names = wb.sheetnames
        self.assertIn("Summary", sheet_names)
        self.assertIn("Full Event List", sheet_names)
        # At least one per-category sheet should exist
        self.assertGreaterEqual(len(sheet_names), 3)

    def test_excel_full_event_list_contains_all_events(self):
        import openpyxl
        events = _make_events(4)
        out_path = self.test_dir / "test_event_list.xlsx"
        gen = ExcelReportGenerator(out_path)
        gen.generate_excel(
            events=events,
            categories=self.km.get_categories(),
            report_settings=DEFAULT_REPORT_SETTINGS,
        )
        wb = openpyxl.load_workbook(str(out_path))
        ws = wb["Full Event List"]
        all_values = [str(cell.value) for row in ws.iter_rows(values_only=True) for cell in row if cell is not None]
        for i in range(1, 5):
            self.assertIn(f"Test Event {i}", " ".join(all_values))


class TestAllFormatsContainEventName(unittest.TestCase):
    """Verify all three output formats correctly include event names."""

    @classmethod
    def setUpClass(cls):
        cls.test_dir = BASE_DIR / "temp" / "test_export_all_formats"
        cls.test_dir.mkdir(parents=True, exist_ok=True)
        cls.km = KeywordManager()
        cls.events = [
            {
                "id": "ev_all_1",
                "event_name": "Unique Event Name XYZ_12345",
                "category": "Workshop",
                "date": "15 September 2026",
                "time": "9:00 AM",
                "venue": "Lab 1",
                "organizer": "CSE Dept",
                "department": "CSE",
                "club": "",
                "participants": "60",
                "team_size": "",
                "description": "A unique workshop description.",
                "images": [str(SAMPLE_PHOTO)] if SAMPLE_PHOTO.exists() else [],
                "confidence": 0.95,
                "confidence_level": "HIGH",
                "needs_review": False,
                "source_file": "test.pdf",
            }
        ]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.test_dir, ignore_errors=True)

    def test_all_three_formats_contain_event_name(self):
        TARGET = "Unique Event Name XYZ_12345"

        # PDF
        pdf_path = self.test_dir / "all_formats.pdf"
        pdf_gen = PDFNewsletterGenerator(pdf_path)
        pdf_gen.generate_pdf(
            events=self.events,
            categories=self.km.get_categories(),
            report_settings=DEFAULT_REPORT_SETTINGS,
            temp_dir=self.test_dir,
        )
        import pymupdf as fitz
        doc = fitz.open(pdf_path)
        pdf_text = "".join(p.get_text() for p in doc)
        doc.close()
        self.assertIn(TARGET, pdf_text, "Event name not found in PDF")

        # DOCX
        docx_path = self.test_dir / "all_formats.docx"
        docx_gen = DocxNewsletterGenerator(docx_path)
        docx_gen.generate_docx(
            events=self.events,
            categories=self.km.get_categories(),
            report_settings=DEFAULT_REPORT_SETTINGS,
        )
        import docx as python_docx
        doc_w = python_docx.Document(str(docx_path))
        docx_text = "\n".join(p.text for p in doc_w.paragraphs)
        self.assertIn(TARGET, docx_text, "Event name not found in DOCX")

        # Excel
        xlsx_path = self.test_dir / "all_formats.xlsx"
        xl_gen = ExcelReportGenerator(xlsx_path)
        xl_gen.generate_excel(
            events=self.events,
            categories=self.km.get_categories(),
            report_settings=DEFAULT_REPORT_SETTINGS,
        )
        import openpyxl
        wb = openpyxl.load_workbook(str(xlsx_path))
        ws = wb["Full Event List"]
        all_values = " ".join(
            str(cell.value) for row in ws.iter_rows(values_only=True)
            for cell in row if cell is not None
        )
        self.assertIn(TARGET, all_values, "Event name not found in Excel")


if __name__ == "__main__":
    unittest.main()
