"""
Export & Download Page UI Module.
Shows all three generated output formats (PDF, DOCX, Excel) with download buttons,
file sizes, embedded PDF viewer, and inline Start New Project confirmation.
"""

from pathlib import Path
from typing import Callable, Optional
import base64
import streamlit as st


def _human_size(path: Optional[Path]) -> str:
    """Return human-readable file size for a path, or '—' if unavailable."""
    if path and path.exists():
        size = path.stat().st_size
        if size < 1024:
            return f"{size} B"
        if size < 1024 * 1024:
            return f"{size / 1024:.1f} KB"
        return f"{size / (1024 * 1024):.2f} MB"
    return "—"


def render_pdf_preview_page(
    pdf_path: Path,
    report_title: str,
    on_back_to_review_callback: Callable[[], None],
    on_regenerate_callback: Callable[[], None],
    on_start_new_project_callback: Callable[[], None],
    docx_path: Optional[Path] = None,
    xlsx_path: Optional[Path] = None,
):
    """Render the Export & Download Screen with PDF, DOCX, and Excel options."""

    st.markdown(
        """
        <div style="margin-bottom:1.2rem;">
          <h2 style="color:#1E3A8A;font-weight:800;margin-bottom:2px;">
            🎉 Newsletter Generated Successfully!
          </h2>
          <p style="color:#64748B;font-size:0.95rem;">
            Your academic event newsletter is ready. Download in the format that works best for you,
            or preview the PDF inline below.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not pdf_path or not pdf_path.exists():
        st.error("Generated PDF file could not be found. Please go back and regenerate.")
        if st.button("← Back to Settings"):
            on_regenerate_callback()
        return

    clean_title = report_title.replace(" ", "_")
    pdf_bytes = pdf_path.read_bytes()

    # ── Download Buttons Row ─────────────────────────────────────────────
    st.markdown("#### 📥 Download Your Newsletter")

    dl1, dl2, dl3, dl4 = st.columns([2.2, 1.8, 1.8, 1.4])

    with dl1:
        st.download_button(
            label=f"📄 Download PDF  ({_human_size(pdf_path)})",
            data=pdf_bytes,
            file_name=f"{clean_title}.pdf",
            mime="application/pdf",
            type="primary",
            use_container_width=True,
            key="dl_pdf",
        )
        st.caption("Publication-quality PDF with photos")

    with dl2:
        if docx_path and docx_path.exists():
            docx_bytes = docx_path.read_bytes()
            st.download_button(
                label=f"📝 Download Word  ({_human_size(docx_path)})",
                data=docx_bytes,
                file_name=f"{clean_title}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                use_container_width=True,
                key="dl_docx",
            )
            st.caption("Editable Word document (.docx)")
        else:
            st.button("📝 Word (Generating...)", disabled=True, use_container_width=True)

    with dl3:
        if xlsx_path and xlsx_path.exists():
            xlsx_bytes = xlsx_path.read_bytes()
            st.download_button(
                label=f"📊 Download Excel  ({_human_size(xlsx_path)})",
                data=xlsx_bytes,
                file_name=f"{clean_title}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                key="dl_xlsx",
            )
            st.caption("Excel report with per-category sheets")
        else:
            st.button("📊 Excel (Generating...)", disabled=True, use_container_width=True)

    with dl4:
        if st.button("🔄 Regenerate", use_container_width=True):
            on_regenerate_callback()

    st.markdown("<br/>", unsafe_allow_html=True)

    # ── Navigation Row ───────────────────────────────────────────────────
    nav_col1, nav_col2, nav_col3 = st.columns([1.5, 1, 2])
    with nav_col1:
        if st.button("← Back to Review", use_container_width=True):
            on_back_to_review_callback()
    with nav_col3:
        if st.button("🆕 Start New Project", use_container_width=True, key="start_new_btn"):
            st.session_state["_confirm_new_project"] = True
            st.rerun()

    # Inline confirmation (no persistent state flag; cleared on action)
    if st.session_state.get("_confirm_new_project"):
        st.warning(
            "⚠️ **Starting a new project will clear all current session data and uploaded files. This cannot be undone.**"
        )
        conf_col1, conf_col2, _ = st.columns([1, 1, 3])
        with conf_col1:
            if st.button("✓ Yes, Start Fresh", type="primary", use_container_width=True):
                st.session_state["_confirm_new_project"] = False
                on_start_new_project_callback()
        with conf_col2:
            if st.button("Cancel", use_container_width=True):
                st.session_state["_confirm_new_project"] = False
                st.rerun()

    st.divider()

    # ── Embedded PDF Viewer ──────────────────────────────────────────────
    st.markdown("#### 🔍 PDF Preview")
    st.info(
        "💡 **Browser note:** If the PDF doesn't display below (common in Safari and some mobile browsers), "
        "use the **Download PDF** button above to view it.",
        icon="ℹ️",
    )

    base64_pdf = base64.b64encode(pdf_bytes).decode("utf-8")
    pdf_display = f"""
    <div style="border:1px solid #CBD5E1;border-radius:10px;overflow:hidden;
         box-shadow:0 4px 12px rgba(0,0,0,0.08);margin-top:8px;">
        <iframe
            src="data:application/pdf;base64,{base64_pdf}#toolbar=1&view=FitH"
            width="100%"
            height="870px"
            type="application/pdf"
            style="border:none;"
        >
            <p style="padding:20px;color:#6B7280;">
                PDF viewer not supported by your browser.
                Please use the <strong>Download PDF</strong> button above.
            </p>
        </iframe>
    </div>
    """
    st.markdown(pdf_display, unsafe_allow_html=True)
