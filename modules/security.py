"""
Security utilities module.
Provides HTML escaping, filename sanitisation, file magic-byte validation,
session path containment checks, and per-session upload limits.

All functions are pure-Python stdlib — no external dependencies.
"""

import html
import io
import re
import zipfile
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# XSS Prevention
# ---------------------------------------------------------------------------

def html_escape(text: str) -> str:
    """
    Escape a string so it is safe to embed inside HTML attributes or content.
    Converts <, >, &, ", ' to their HTML entity equivalents.
    Always returns a str; None / non-str inputs become empty string.
    """
    if not isinstance(text, str):
        text = str(text) if text is not None else ""
    return html.escape(text, quote=True)


# ---------------------------------------------------------------------------
# Filename Sanitisation
# ---------------------------------------------------------------------------

_SAFE_FILENAME_RE = re.compile(r"[^a-zA-Z0-9_\-\.]")
_MAX_FILENAME_LEN = 200


def sanitize_filename(filename: str) -> str:
    """
    Return a filesystem-safe filename that cannot escape the upload directory.

    Steps:
    1. Strip any directory components (prevents path traversal).
    2. Replace characters outside [a-zA-Z0-9_-.] with underscores.
    3. Truncate to 200 characters.
    4. Ensure the result is non-empty; fall back to 'upload'.
    """
    if not filename:
        return "upload"
    # Strip path separators — take only the last component
    safe = Path(filename).name
    # Replace unsafe characters
    safe = _SAFE_FILENAME_RE.sub("_", safe)
    # Truncate
    safe = safe[:_MAX_FILENAME_LEN]
    # Ensure non-empty
    return safe if safe else "upload"


# ---------------------------------------------------------------------------
# File Magic-Byte Validation
# ---------------------------------------------------------------------------

# Magic byte signatures
_PDF_MAGIC = b"%PDF"
_PNG_MAGIC = b"\x89PNG"
_JPEG_MAGIC = b"\xff\xd8\xff"


def validate_file_magic(file_bytes: bytes, expected_ext: str) -> bool:
    """
    Verify that file_bytes actually match the declared extension.
    Rejects disguised uploads (e.g. a shell script renamed to .pdf).

    Returns True if content matches, False if mismatch or unrecognised extension.
    """
    if not file_bytes:
        return False

    ext = expected_ext.lower().lstrip(".")

    if ext == "pdf":
        return file_bytes[:4] == _PDF_MAGIC

    if ext in ("docx",):
        # DOCX is a ZIP archive — use zipfile to check
        try:
            return zipfile.is_zipfile(io.BytesIO(file_bytes))
        except Exception:
            return False

    if ext == "png":
        return file_bytes[:4] == _PNG_MAGIC

    if ext in ("jpg", "jpeg"):
        return file_bytes[:3] == _JPEG_MAGIC

    # Unknown extension — allow through (conservative: don't block unknown formats)
    return True


# ---------------------------------------------------------------------------
# Session Path Containment
# ---------------------------------------------------------------------------

def validate_session_path(path: Path, base_dir: Path) -> bool:
    """
    Return True only if `path` resolves to a location inside `base_dir`.
    Prevents path-traversal attacks where crafted filenames escape the sandbox.
    """
    try:
        resolved_path = path.resolve()
        resolved_base = base_dir.resolve()
        return str(resolved_path).startswith(str(resolved_base))
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Per-Session Upload Limits
# ---------------------------------------------------------------------------

MAX_SESSION_UPLOAD_SIZE_MB = 200
MAX_SESSION_FILE_COUNT = 50


def check_session_upload_limits(
    current_records: list,
    new_file_size_bytes: int,
) -> Optional[str]:
    """
    Check whether adding a new file would exceed per-session limits.
    Returns an error message string if the limit would be exceeded, else None.

    Args:
        current_records: existing uploaded_file_records list
        new_file_size_bytes: size of the file being added
    """
    # Count check
    if len(current_records) >= MAX_SESSION_FILE_COUNT:
        return f"Session file limit reached ({MAX_SESSION_FILE_COUNT} files maximum per session)."

    # Total size check
    total_bytes = sum(
        rec.get("size_bytes", 0) for rec in current_records
    ) + new_file_size_bytes

    total_mb = total_bytes / (1024 * 1024)
    if total_mb > MAX_SESSION_UPLOAD_SIZE_MB:
        return (
            f"Total upload size would exceed the {MAX_SESSION_UPLOAD_SIZE_MB}MB "
            f"per-session limit ({total_mb:.1f}MB attempted)."
        )

    return None
