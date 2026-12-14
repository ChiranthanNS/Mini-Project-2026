"""
Automated Event Classification and Newsletter Generator
Main Streamlit Application — Production Entry Point.
"""

from pathlib import Path
import os
import shutil
import uuid
import time
import datetime
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

from config import BASE_DIR, TEMP_DIR, ASSETS_DIR, DEFAULT_REPORT_SETTINGS, GEMINI_API_KEY
from modules.keyword_manager import KeywordManager
from modules.ocr_processor import OCRProcessor
from modules.pdf_generator import PDFNewsletterGenerator
from modules.docx_generator import DocxNewsletterGenerator
from modules.excel_generator import ExcelReportGenerator
from modules.security import validate_session_path, html_escape
from ui.upload import render_upload_page
from ui.processing import execute_processing_pipeline
from ui.review import render_review_page
from ui.dashboard import render_dashboard_page
from ui.settings import render_settings_page
from ui.pdf_preview import render_pdf_preview_page
from ui.categories_management import render_categories_management_page

st.set_page_config(
    page_title="Event Classification & Newsletter Generator",
    page_icon="📰",
    layout="wide",
    initial_sidebar_state="expanded",
)

# No custom CSS - use standard Streamlit theme

# ---------------------------------------------------------------------------
# Session State Initialisation
# ---------------------------------------------------------------------------

# How long a session is kept before auto-cleanup (seconds)
_SESSION_MAX_AGE_SECONDS = 4 * 60 * 60  # 4 hours


def _cleanup_old_sessions():
    """Remove temp session directories older than SESSION_MAX_AGE on startup."""
    if not TEMP_DIR.exists():
        return
    cutoff = time.time() - _SESSION_MAX_AGE_SECONDS
    for child in TEMP_DIR.iterdir():
        if child.is_dir() and child.name.startswith("session_"):
            try:
                if child.stat().st_mtime < cutoff:
                    shutil.rmtree(child, ignore_errors=True)
            except Exception:
                pass


def init_session_state():
    """Initialise all session state variables and temporary directory."""
    # Clean up old stale sessions on first run
    if "startup_cleanup_done" not in st.session_state:
        _cleanup_old_sessions()
        st.session_state.startup_cleanup_done = True

    if "session_id" not in st.session_state:
        st.session_state.session_id = str(uuid.uuid4())[:8]
        st.session_state.session_created_at = time.time()

    session_temp_dir = TEMP_DIR / f"session_{st.session_state.session_id}"

    # Security: validate the session temp path is inside TEMP_DIR
    if not validate_session_path(session_temp_dir, TEMP_DIR):
        st.error("Session path validation failed. Please reload the page.")
        st.stop()

    session_temp_dir.mkdir(parents=True, exist_ok=True)
    st.session_state.session_temp_dir = session_temp_dir

    # Session timeout check
    created_at = st.session_state.get("session_created_at", time.time())
    if time.time() - created_at > _SESSION_MAX_AGE_SECONDS:
        st.warning("⏰ Your session has expired after 4 hours. Starting a fresh session.")
        clear_session_and_restart()

    defaults = {
        "current_step": "upload",
        "events": [],
        "uploaded_file_records": [],
        "keyword_manager": KeywordManager(),
        "report_settings": {
            **dict(DEFAULT_REPORT_SETTINGS),
            "logo_path": str(ASSETS_DIR / "default_logo.png")
            if (ASSETS_DIR / "default_logo.png").exists()
            else None,
        },
        "first_page_config": {
            "institution_name": DEFAULT_REPORT_SETTINGS.get("institution_name", "VIDYAVARDHAKA COLLEGE OF ENGINEERING").upper(),
            "department_name": DEFAULT_REPORT_SETTINGS.get("department_name", "Department of Computer Science & Engineering"),
            "report_title": DEFAULT_REPORT_SETTINGS.get("report_title", "Department Event Newsletter"),
            "volume_issue": DEFAULT_REPORT_SETTINGS.get("volume_issue", "Volume 3, Issue 2"),
            "reporting_period": DEFAULT_REPORT_SETTINGS.get("reporting_period", "June 2026 – September 2026"),
            "logo_path": str(ASSETS_DIR / "default_logo.png")
            if (ASSETS_DIR / "default_logo.png").exists()
            else None,
        },
        "gemini_api_key": os.getenv("GEMINI_API_KEY", ""),
        "generated_pdf_path": None,
        "generated_docx_path": None,
        "generated_xlsx_path": None,
    }
    for key, default_val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = default_val


def clear_session_and_restart():
    """Clear temporary files and reset all state for a new project."""
    temp_dir = st.session_state.get("session_temp_dir")
    if temp_dir and temp_dir.exists():
        try:
            shutil.rmtree(temp_dir)
        except Exception:
            pass
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    init_session_state()
    st.rerun()


# ---------------------------------------------------------------------------
# Workflow Header
# ---------------------------------------------------------------------------

def render_workflow_header(current_step: str):
    """Render the workflow progress indicator using standard Streamlit."""
    steps = [
        ("upload",      "Upload Files"),
        ("review",      "Review & Arrange"),
        ("dashboard",   "Analytics"),
        ("settings",    "Report Settings"),
        ("pdf_preview", "Export & Download"),
    ]
    step_order = [s[0] for s in steps]
    curr_idx = step_order.index(current_step) if current_step in step_order else -1

    # Simple text-based progress display
    if curr_idx >= 0:
        progress_text = " → ".join([
            f"✓ {label}" if i < curr_idx else f"◉ {label}" if i == curr_idx else f"○ {label}"
            for i, (_, label) in enumerate(steps)
        ])
        st.info(progress_text)


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------

def render_sidebar():
    """Render application sidebar with navigation and project status."""
    with st.sidebar:
        st.title("📰 Event Newsletter Generator")
        st.markdown("Automated Event Classification & Multi-Format Generator")
        st.divider()

        step = st.session_state.current_step
        has_events = len(st.session_state.events) > 0
        has_output = st.session_state.generated_pdf_path is not None

        st.subheader("🧭 Workflow Navigation")
        
        nav_items = [
            ("upload",      "📂 Upload Files"),
            ("review",      "🗂️ Review & Arrange"),
            ("dashboard",   "📊 Analytics"),
            ("settings",    "⚙️ Report Settings"),
            ("pdf_preview", "📥 Export & Download"),
        ]
        disabled_map = {
            "upload": False,
            "review": not has_events,
            "dashboard": not has_events,
            "settings": not has_events,
            "pdf_preview": not has_output,
        }

        for step_id, label in nav_items:
            if st.button(
                label,
                use_container_width=True,
                disabled=disabled_map[step_id],
                key=f"nav_{step_id}",
            ):
                st.session_state.current_step = step_id
                st.rerun()

        st.divider()
        
        # NEW: Categories Management (always accessible)
        st.subheader("⚙️ Settings & Configuration")
        if st.button(
            "🗂️ Manage Categories",
            use_container_width=True,
            key="nav_categories",
        ):
            st.session_state.current_step = "categories"
            st.rerun()

        st.divider()

        # Active project summary
        if has_events:
            st.subheader("📌 Active Project")
            st.metric("Total Events", len(st.session_state.events))
            
            km = st.session_state.keyword_manager
            counts = {c: 0 for c in km.get_categories()}
            for e in st.session_state.events:
                c = e.get("category", "Other")
                counts[c] = counts.get(c, 0) + 1
            
            for cat, cnt in sorted(counts.items()):
                if cnt > 0:
                    st.write(f"• **{cat}**: {cnt}")
            
            nr = sum(1 for e in st.session_state.events if e.get("needs_review"))
            if nr > 0:
                st.warning(f"⚠️ {nr} event(s) need review")
            
            st.divider()

        # Engine diagnostic status
        with st.expander("🛠️ Engine Diagnostics"):
            ocr_ok = OCRProcessor.is_available()
            if ocr_ok:
                st.success("✓ Tesseract OCR: Active")
            else:
                st.info("ℹ️ Tesseract OCR: Not found — graceful fallback active")

            # API key: use env var if set, never expose it
            env_key = os.getenv("GEMINI_API_KEY", "")
            if env_key and env_key not in ("your_gemini_api_key_here", ""):
                st.success("✓ Gemini AI: Configured via environment variable")
            else:
                st.caption("• Gemini AI Fallback: Not configured (optional)")
                custom_key = st.text_input(
                    "Gemini API Key (Optional)",
                    value=st.session_state.gemini_api_key,
                    type="password",
                    key="gemini_key_input",
                    help="Optional AI fallback for ambiguous events only. Never stored permanently.",
                )
                if custom_key != st.session_state.gemini_api_key:
                    st.session_state.gemini_api_key = custom_key
                    st.success("API key updated for this session.")

        st.divider()
        if st.button("🆕 Start New Project", use_container_width=True, key="sidebar_new_project"):
            clear_session_and_restart()


# ---------------------------------------------------------------------------
# Main Application Router
# ---------------------------------------------------------------------------

def main():
    init_session_state()
    render_sidebar()

    current_step = st.session_state.current_step
    render_workflow_header(current_step)

    # ── CATEGORIES MANAGEMENT ─────────────────────────────────
    if current_step == "categories":
        render_categories_management_page(st.session_state.keyword_manager)

    # ── UPLOAD ───────────────────────────────────────────────────────
    elif current_step == "upload":

        def on_analyze(files: list):
            if not files:
                st.warning("No files to analyze.")
                return
            st.session_state.files_to_process = files
            st.session_state.current_step = "processing"
            st.rerun()

        def on_load_samples():
            sample_dir = ASSETS_DIR / "sample_docs"
            upload_dir = st.session_state.session_temp_dir / "uploads"
            upload_dir.mkdir(parents=True, exist_ok=True)
            sample_files = (
                list(sample_dir.glob("*.pdf"))
                + list(sample_dir.glob("*.docx"))
                + list(sample_dir.glob("*.png"))
                + list(sample_dir.glob("*.jpg"))
            )
            st.session_state.uploaded_file_records = []
            for sf in sample_files:
                dest = upload_dir / sf.name
                shutil.copy2(sf, dest)
                size_b = sf.stat().st_size
                st.session_state.uploaded_file_records.append({
                    "name": sf.name,
                    "original_name": sf.name,
                    "type": sf.suffix.upper().lstrip("."),
                    "size_bytes": size_b,
                    "size_human": f"{size_b / 1024:.1f} KB",
                    "path": dest,
                    "status": "Ready",
                })
            st.success(f"✓ Loaded {len(sample_files)} academic sample files. Click 'Analyze All Documents' to continue.")
            st.rerun()

        render_upload_page(
            session_temp_dir=st.session_state.session_temp_dir,
            on_analyze_callback=on_analyze,
            on_load_samples_callback=on_load_samples,
        )

    # ── PROCESSING ───────────────────────────────────────────────────
    elif current_step == "processing":
        files_to_process = st.session_state.get("files_to_process", [])
        events = execute_processing_pipeline(
            file_paths=files_to_process,
            session_temp_dir=st.session_state.session_temp_dir,
            km=st.session_state.keyword_manager,
            gemini_key=st.session_state.gemini_api_key,
        )
        st.session_state.events = events
        st.session_state.current_step = "review"
        st.rerun()

    # ── REVIEW ───────────────────────────────────────────────────────
    elif current_step == "review":
        render_review_page(
            events=st.session_state.events,
            km=st.session_state.keyword_manager,
            session_temp_dir=st.session_state.session_temp_dir,
        )
        st.markdown("<br/>", unsafe_allow_html=True)
        nav_col1, _, nav_col3 = st.columns([1.5, 2, 2.5])
        with nav_col1:
            if st.button("← Back to Upload", use_container_width=True):
                st.session_state.current_step = "upload"
                st.rerun()
        with nav_col3:
            if st.button(
                "Proceed to Dashboard & Analytics →",
                use_container_width=True,
            ):
                st.session_state.current_step = "dashboard"
                st.rerun()

    # ── DASHBOARD ────────────────────────────────────────────────────
    elif current_step == "dashboard":
        render_dashboard_page(
            events=st.session_state.events,
            km=st.session_state.keyword_manager,
            on_proceed_to_pdf_callback=lambda: (
                st.session_state.__setitem__("current_step", "settings") or st.rerun()
            ),
            on_back_to_review_callback=lambda: (
                st.session_state.__setitem__("current_step", "review") or st.rerun()
            ),
        )

    # ── SETTINGS ─────────────────────────────────────────────────────
    elif current_step == "settings":

        def on_generate_pdf(report_settings: dict):
            temp_dir = st.session_state.session_temp_dir
            color_map = st.session_state.keyword_manager.colors
            fp_cfg = st.session_state.get("first_page_config", {})
            merged_settings = dict(report_settings)
            for k in ("institution_name", "department_name", "report_title", "volume_issue", "reporting_period", "logo_path"):
                if fp_cfg.get(k):
                    merged_settings[k] = fp_cfg[k]

            # ── Generate PDF
            pdf_out = temp_dir / "Event_Newsletter.pdf"
            with st.spinner("Generating PDF newsletter..."):
                pdf_gen = PDFNewsletterGenerator(pdf_out)
                pdf_gen.generate_pdf(
                    events=st.session_state.events,
                    categories=st.session_state.keyword_manager.get_categories(),
                    report_settings=merged_settings,
                    temp_dir=temp_dir,
                    color_map=color_map,
                )

            # ── Generate DOCX
            docx_out = temp_dir / "Event_Newsletter.docx"
            with st.spinner("Generating Word document..."):
                try:
                    docx_gen = DocxNewsletterGenerator(docx_out)
                    docx_gen.generate_docx(
                        events=st.session_state.events,
                        categories=st.session_state.keyword_manager.get_categories(),
                        report_settings=merged_settings,
                        color_map=color_map,
                    )
                except Exception as e:
                    st.warning(f"Word document generation had an issue: {e}")
                    docx_out = None

            # ── Generate Excel
            xlsx_out = temp_dir / "Event_Newsletter.xlsx"
            with st.spinner("Generating Excel report..."):
                try:
                    xl_gen = ExcelReportGenerator(xlsx_out)
                    xl_gen.generate_excel(
                        events=st.session_state.events,
                        categories=st.session_state.keyword_manager.get_categories(),
                        report_settings=merged_settings,
                        color_map=color_map,
                    )
                except Exception as e:
                    st.warning(f"Excel report generation had an issue: {e}")
                    xlsx_out = None

            st.session_state.generated_pdf_path = pdf_out
            st.session_state.generated_docx_path = docx_out if docx_out and docx_out.exists() else None
            st.session_state.generated_xlsx_path = xlsx_out if xlsx_out and xlsx_out.exists() else None
            st.session_state.current_step = "pdf_preview"
            st.rerun()

        render_settings_page(
            events=st.session_state.events,
            session_temp_dir=st.session_state.session_temp_dir,
            on_generate_pdf_callback=on_generate_pdf,
            on_back_to_dashboard_callback=lambda: (
                st.session_state.__setitem__("current_step", "dashboard") or st.rerun()
            ),
        )

    # ── EXPORT / PREVIEW ─────────────────────────────────────────────
    elif current_step == "pdf_preview":
        render_pdf_preview_page(
            pdf_path=st.session_state.generated_pdf_path,
            report_title=st.session_state.report_settings.get("report_title", "Event_Newsletter"),
            on_back_to_review_callback=lambda: (
                st.session_state.__setitem__("current_step", "review") or st.rerun()
            ),
            on_regenerate_callback=lambda: (
                st.session_state.__setitem__("current_step", "settings") or st.rerun()
            ),
            on_start_new_project_callback=clear_session_and_restart,
            docx_path=st.session_state.get("generated_docx_path"),
            xlsx_path=st.session_state.get("generated_xlsx_path"),
        )


if __name__ == "__main__":
    main()
