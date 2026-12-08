"""
Full End-to-End Smoke Test.
Loads all sample documents, runs the complete pipeline, generates all three output
formats, and verifies correctness throughout.
"""

import shutil
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import BASE_DIR, ASSETS_DIR, DEFAULT_REPORT_SETTINGS
from modules.keyword_manager import KeywordManager
from modules.document_processor import DocumentProcessor
from modules.event_detector import EventDetector
from modules.event_extractor import EventExtractor
from modules.classifier import EventClassifier
from modules.statistics import StatisticsEngine
from modules.pdf_generator import PDFNewsletterGenerator
from modules.docx_generator import DocxNewsletterGenerator
from modules.excel_generator import ExcelReportGenerator


class TestSmokeFullWorkflow(unittest.TestCase):
    """End-to-end smoke test: ingest → classify → generate all outputs."""

    @classmethod
    def setUpClass(cls):
        cls.test_dir = BASE_DIR / "temp" / "test_smoke"
        cls.test_dir.mkdir(parents=True, exist_ok=True)
        cls.km = KeywordManager()
        cls.samples_dir = ASSETS_DIR / "sample_docs"

        cls.sample_files = [
            cls.samples_dir / "cse_events_compendium.pdf",
            cls.samples_dir / "department_guest_lectures.docx",
            cls.samples_dir / "cybersecurity_workshop_poster.png",
        ]

        # Regenerate samples if any are missing
        for sf in cls.sample_files:
            if not sf.exists():
                try:
                    import subprocess
                    subprocess.run(
                        ["python3", str(ASSETS_DIR / "generate_sample_docs.py")],
                        cwd=str(BASE_DIR),
                        capture_output=True,
                        timeout=60,
                    )
                except Exception:
                    pass

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.test_dir, ignore_errors=True)

    def _run_pipeline(self):
        """Run full ingestion → detection → extraction → classification pipeline."""
        processor = DocumentProcessor(self.test_dir)
        classifier = EventClassifier(self.km)
        all_events = []

        for sample_path in self.sample_files:
            if not sample_path.exists():
                continue
            doc_res = processor.process_file(sample_path)
            if not doc_res.get("success"):
                continue
            segments = EventDetector.detect_events_from_document(doc_res)
            for seg in segments:
                ev = EventExtractor.extract_event_data(seg)
                ev = classifier.classify_event(ev)
                all_events.append(ev)

        return all_events

    def test_pipeline_extracts_minimum_events(self):
        events = self._run_pipeline()
        self.assertGreaterEqual(len(events), 4, "Pipeline should extract at least 4 events")

    def test_all_events_have_names(self):
        events = self._run_pipeline()
        for ev in events:
            self.assertTrue(
                ev.get("event_name", "").strip(),
                f"Event ID {ev.get('id')} has no name"
            )

    def test_no_event_has_zero_confidence(self):
        events = self._run_pipeline()
        for ev in events:
            self.assertGreater(
                ev.get("confidence", 0.0), 0.0,
                f"Event '{ev.get('event_name')}' has zero confidence"
            )

    def test_expected_categories_present(self):
        events = self._run_pipeline()
        found_categories = {ev.get("category") for ev in events}
        # Sample docs contain Workshop, Hackathon, Codathon, Outreach
        expected = {"Workshop", "Hackathon", "Codathon", "Outreach Activity"}
        for cat in expected:
            self.assertIn(cat, found_categories, f"Expected category '{cat}' not found in results")

    def test_statistics_total_matches_event_count(self):
        events = self._run_pipeline()
        stats = StatisticsEngine.get_summary_stats(events, self.km.get_categories())
        self.assertEqual(stats["total_events"], len(events))

    def test_pdf_generation_succeeds(self):
        events = self._run_pipeline()
        pdf_path = self.test_dir / "smoke_test.pdf"
        gen = PDFNewsletterGenerator(pdf_path)
        gen.generate_pdf(
            events=events,
            categories=self.km.get_categories(),
            report_settings=DEFAULT_REPORT_SETTINGS,
            temp_dir=self.test_dir,
            color_map=self.km.colors,
        )
        self.assertTrue(pdf_path.exists())
        self.assertGreater(pdf_path.stat().st_size, 1000)

    def test_pdf_no_white_text_corruption(self):
        """Verify the EventMetaText style is NOT white (style mutation bug was fixed)."""
        from modules.pdf_generator import PDFNewsletterGenerator as _G
        gen = _G.__new__(_G)
        from reportlab.lib.styles import getSampleStyleSheet
        gen.styles = getSampleStyleSheet()
        gen._init_custom_styles()
        from reportlab.lib import colors
        # EventMetaText should NOT be white
        meta_style = gen.styles["EventMetaText"]
        self.assertNotEqual(
            meta_style.textColor, colors.white,
            "EventMetaText style has white text — style mutation bug not fixed!"
        )
        # HeaderCell SHOULD be white
        header_style = gen.styles["HeaderCell"]
        self.assertEqual(header_style.textColor, colors.white)

    def test_docx_generation_succeeds(self):
        events = self._run_pipeline()
        docx_path = self.test_dir / "smoke_test.docx"
        gen = DocxNewsletterGenerator(docx_path)
        gen.generate_docx(
            events=events,
            categories=self.km.get_categories(),
            report_settings=DEFAULT_REPORT_SETTINGS,
            color_map=self.km.colors,
        )
        self.assertTrue(docx_path.exists())
        self.assertGreater(docx_path.stat().st_size, 1000)

    def test_excel_generation_succeeds_with_all_sheets(self):
        import openpyxl
        events = self._run_pipeline()
        xlsx_path = self.test_dir / "smoke_test.xlsx"
        gen = ExcelReportGenerator(xlsx_path)
        gen.generate_excel(
            events=events,
            categories=self.km.get_categories(),
            report_settings=DEFAULT_REPORT_SETTINGS,
            color_map=self.km.colors,
        )
        self.assertTrue(xlsx_path.exists())
        wb = openpyxl.load_workbook(str(xlsx_path))
        self.assertIn("Summary", wb.sheetnames)
        self.assertIn("Full Event List", wb.sheetnames)
        self.assertGreaterEqual(len(wb.sheetnames), 3)

    def test_all_three_outputs_exist_and_non_empty(self):
        events = self._run_pipeline()
        settings = dict(DEFAULT_REPORT_SETTINGS)

        pdf_path = self.test_dir / "triple_pdf.pdf"
        PDFNewsletterGenerator(pdf_path).generate_pdf(
            events=events, categories=self.km.get_categories(),
            report_settings=settings, temp_dir=self.test_dir,
        )

        docx_path = self.test_dir / "triple_docx.docx"
        DocxNewsletterGenerator(docx_path).generate_docx(
            events=events, categories=self.km.get_categories(),
            report_settings=settings,
        )

        xlsx_path = self.test_dir / "triple_xlsx.xlsx"
        ExcelReportGenerator(xlsx_path).generate_excel(
            events=events, categories=self.km.get_categories(),
            report_settings=settings,
        )

        for path, name in [(pdf_path, "PDF"), (docx_path, "DOCX"), (xlsx_path, "Excel")]:
            self.assertTrue(path.exists(), f"{name} output file does not exist")
            self.assertGreater(path.stat().st_size, 0, f"{name} output file is empty")


if __name__ == "__main__":
    unittest.main()
