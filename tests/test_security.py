"""
Security Module Unit Tests.
Covers filename sanitisation, HTML escaping, file magic-byte validation,
and session path containment.
"""

import io
import unittest
import zipfile
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.security import (
    html_escape,
    sanitize_filename,
    validate_file_magic,
    validate_session_path,
    check_session_upload_limits,
)


class TestHtmlEscape(unittest.TestCase):

    def test_script_tag_escaped(self):
        raw = "<script>alert('xss')</script>"
        result = html_escape(raw)
        self.assertNotIn("<script>", result)
        self.assertIn("&lt;script&gt;", result)

    def test_quotes_escaped(self):
        raw = 'He said "hello" & \'world\''
        result = html_escape(raw)
        self.assertNotIn('"', result)
        self.assertIn("&amp;", result)

    def test_none_returns_empty(self):
        self.assertEqual(html_escape(None), "")

    def test_clean_string_unchanged_in_meaning(self):
        raw = "Department of CSE"
        # Content should be there after escaping (no special chars to escape)
        self.assertIn("Department of CSE", html_escape(raw))

    def test_img_onerror_escaped(self):
        raw = '<img src=x onerror="alert(1)">'
        result = html_escape(raw)
        self.assertNotIn("<img", result)


class TestSanitizeFilename(unittest.TestCase):

    def test_path_traversal_stripped(self):
        result = sanitize_filename("../../etc/passwd.pdf")
        self.assertNotIn("/", result)
        self.assertNotIn("..", result)
        self.assertIn("passwd.pdf", result)

    def test_windows_path_stripped(self):
        result = sanitize_filename("C:\\Windows\\System32\\file.pdf")
        self.assertNotIn("\\", result)
        self.assertNotIn(":", result)

    def test_special_chars_replaced(self):
        result = sanitize_filename("my file (2026).pdf")
        self.assertNotIn(" ", result)
        self.assertNotIn("(", result)
        self.assertNotIn(")", result)

    def test_safe_filename_unchanged(self):
        result = sanitize_filename("event_report_2026.pdf")
        self.assertEqual(result, "event_report_2026.pdf")

    def test_empty_filename(self):
        result = sanitize_filename("")
        self.assertEqual(result, "upload")

    def test_max_length_enforced(self):
        long_name = "a" * 300 + ".pdf"
        result = sanitize_filename(long_name)
        self.assertLessEqual(len(result), 200)


class TestValidateFileMagic(unittest.TestCase):

    def test_valid_pdf_magic(self):
        pdf_bytes = b"%PDF-1.4 some pdf content here"
        self.assertTrue(validate_file_magic(pdf_bytes, "pdf"))

    def test_invalid_pdf_magic(self):
        fake_bytes = b"This is not a PDF"
        self.assertFalse(validate_file_magic(fake_bytes, "pdf"))

    def test_valid_png_magic(self):
        # PNG magic: \x89PNG
        png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
        self.assertTrue(validate_file_magic(png_bytes, "png"))

    def test_invalid_png_magic(self):
        self.assertFalse(validate_file_magic(b"not a png", "png"))

    def test_valid_jpeg_magic(self):
        # JPEG magic: \xff\xd8\xff
        jpg_bytes = b"\xff\xd8\xff\xe0" + b"\x00" * 100
        self.assertTrue(validate_file_magic(jpg_bytes, "jpg"))

    def test_valid_docx_magic(self):
        # DOCX is a ZIP — create a minimal valid ZIP
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("word/document.xml", "<root/>")
        docx_bytes = buf.getvalue()
        self.assertTrue(validate_file_magic(docx_bytes, "docx"))

    def test_invalid_docx_magic(self):
        self.assertFalse(validate_file_magic(b"not a zip", "docx"))

    def test_empty_bytes_always_false(self):
        self.assertFalse(validate_file_magic(b"", "pdf"))


class TestValidateSessionPath(unittest.TestCase):

    def test_valid_child_path(self):
        base = Path("/tmp/sessions")
        child = Path("/tmp/sessions/session_abc123/uploads/file.pdf")
        self.assertTrue(validate_session_path(child, base))

    def test_traversal_path_rejected(self):
        base = Path("/tmp/sessions")
        evil = Path("/tmp/sessions/../../../etc/passwd")
        self.assertFalse(validate_session_path(evil, base))

    def test_sibling_path_rejected(self):
        base = Path("/tmp/sessions")
        sibling = Path("/tmp/other_dir/file.pdf")
        self.assertFalse(validate_session_path(sibling, base))


class TestSessionLimits(unittest.TestCase):

    def test_file_count_limit(self):
        records = [{"size_bytes": 1024} for _ in range(50)]
        err = check_session_upload_limits(records, 1024)
        self.assertIsNotNone(err)
        self.assertIn("50", err)

    def test_size_limit_exceeded(self):
        # 199 MB already uploaded, trying to add 2 MB more
        records = [{"size_bytes": 199 * 1024 * 1024}]
        err = check_session_upload_limits(records, 2 * 1024 * 1024)
        self.assertIsNotNone(err)
        self.assertIn("200MB", err)

    def test_within_limits_no_error(self):
        records = [{"size_bytes": 5 * 1024 * 1024}]
        err = check_session_upload_limits(records, 5 * 1024 * 1024)
        self.assertIsNone(err)


if __name__ == "__main__":
    unittest.main()
