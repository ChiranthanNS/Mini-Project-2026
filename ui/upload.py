"""
Upload Page UI Module.
Provides a secure, beautiful drag-and-drop file upload experience.
Applies filename sanitisation, file magic-byte validation, and per-session limits.
"""

from pathlib import Path
from typing import Callable, List
import streamlit as st

from config import SUPPORTED_EXTENSIONS, MAX_FILE_SIZE_MB
from modules.security import (
    sanitize_filename,
    validate_file_magic,
    html_escape,
    check_session_upload_limits,
)

# Map extension → (label, colour hex, emoji)
_EXT_META = {
    "PDF":  ("PDF",  "#2563EB", "📄"),
    "DOCX": ("DOCX", "#059669", "📝"),
    "JPG":  ("JPG",  "#7C3AED", "🖼️"),
    "JPEG": ("JPEG", "#7C3AED", "🖼️"),
    "PNG":  ("PNG",  "#7C3AED", "🖼️"),
}

UPLOAD_ZONE_CSS = """
<style>
@keyframes dash {
  to { stroke-dashoffset: -20; }
}
.upload-zone {
  background: linear-gradient(135deg, #F0F7FF 0%, #F8FAFC 100%);
  border: 2.5px dashed #93C5FD;
  border-radius: 16px;
  padding: 36px 24px 28px;
  text-align: center;
  margin-bottom: 1.2rem;
  transition: border-color 0.2s ease, background 0.2s ease;
}
.upload-zone:hover {
  border-color: #3B82F6;
  background: linear-gradient(135deg, #EFF6FF 0%, #F0F7FF 100%);
}
.upload-icon { font-size: 3rem; margin-bottom: 10px; display: block; }
.upload-title {
  font-size: 1.15rem; font-weight: 700; color: #1E293B; margin-bottom: 6px;
}
.upload-hint { font-size: 0.88rem; color: #64748B; }
.file-row {
  display: flex; align-items: center; gap: 12px;
  background: #FFFFFF; border: 1px solid #E2E8F0;
  border-radius: 10px; padding: 10px 14px; margin-bottom: 8px;
  transition: box-shadow 0.15s ease;
}
.file-row:hover { box-shadow: 0 2px 8px rgba(0,0,0,0.07); }
.file-type-badge {
  font-size: 0.72rem; font-weight: 700; padding: 3px 8px;
  border-radius: 6px; white-space: nowrap; letter-spacing: 0.3px;
}
.file-name { font-weight: 600; font-size: 0.93rem; color: #1E293B; flex: 1; }
.file-size { font-size: 0.82rem; color: #64748B; white-space: nowrap; }
.ready-badge {
  background: #DEF7EC; color: #03543F; font-size: 0.78rem;
  font-weight: 700; padding: 3px 9px; border-radius: 6px; white-space: nowrap;
}
.files-summary {
  background: linear-gradient(90deg, #EFF6FF, #F0FDF4);
  border: 1px solid #BFDBFE; border-radius: 10px;
  padding: 10px 18px; margin-bottom: 1rem;
  font-size: 0.9rem; color: #1E3A8A; font-weight: 600;
}
</style>
"""


def _human_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    return f"{size_bytes / (1024 * 1024):.2f} MB"


def render_upload_page(
    session_temp_dir: Path,
    on_analyze_callback: Callable[[List[Path]], None],
    on_load_samples_callback: Callable[[], None],
):
    """Render the File Upload Page with security, validation, and polished UX."""

    st.markdown(UPLOAD_ZONE_CSS, unsafe_allow_html=True)

    st.markdown(
        """
        <div style="text-align:center; margin-bottom:1.6rem;">
          <h1 style="font-size:2rem; color:#1E3A8A; margin-bottom:0.4rem; font-weight:800;">
            Event Document Uploader
          </h1>
          <p style="font-size:1rem; color:#4B5563; max-width:620px; margin:0 auto; line-height:1.6;">
            Upload event documents, reports, brochures, or posters. The system automatically
            extracts text, retrieves photographs, segments events, and classifies them into categories.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if "uploaded_file_records" not in st.session_state:
        st.session_state.uploaded_file_records = []

    upload_dir = session_temp_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    # Upload zone header card
    st.markdown(
        f"""
        <div class="upload-zone">
          <span class="upload-icon">📂</span>
          <div class="upload-title">Drag &amp; Drop Event Documents Here</div>
          <div class="upload-hint">
            Supported: <strong>PDF &nbsp;•&nbsp; DOCX &nbsp;•&nbsp; JPG &nbsp;•&nbsp; JPEG &nbsp;•&nbsp; PNG</strong>
            &nbsp;&nbsp;|&nbsp;&nbsp; Max {MAX_FILE_SIZE_MB} MB per file &nbsp;•&nbsp; Max 50 files &nbsp;•&nbsp; Max 200 MB total
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    uploaded_files = st.file_uploader(
        "Upload event documents",
        type=["pdf", "docx", "jpg", "jpeg", "png"],
        accept_multiple_files=True,
        label_visibility="collapsed",
        key="file_uploader_widget",
    )

    # Process newly uploaded files
    if uploaded_files:
        for uf in uploaded_files:
            raw_bytes = uf.getvalue()
            file_size_bytes = len(raw_bytes)
            ext = Path(uf.name).suffix.lower()

            # Sanitise filename (security: prevent path traversal)
            safe_name = sanitize_filename(uf.name)

            # Skip already registered
            if any(rec["name"] == safe_name for rec in st.session_state.uploaded_file_records):
                continue

            # Per-file size check
            file_size_mb = file_size_bytes / (1024 * 1024)
            if file_size_mb > MAX_FILE_SIZE_MB:
                st.error(f"⚠️ **{html_escape(uf.name)}** exceeds the {MAX_FILE_SIZE_MB} MB limit ({file_size_mb:.1f} MB).")
                continue

            # Extension check
            if ext not in SUPPORTED_EXTENSIONS:
                st.error(f"⚠️ **{html_escape(uf.name)}** has unsupported format `{ext}`.")
                continue

            # Session limits check
            limit_err = check_session_upload_limits(
                st.session_state.uploaded_file_records, file_size_bytes
            )
            if limit_err:
                st.warning(f"⚠️ {limit_err}")
                break

            # Magic-byte validation (security: reject disguised files)
            if not validate_file_magic(raw_bytes, ext):
                st.error(
                    f"⚠️ **{html_escape(uf.name)}** content does not match its `{ext}` extension. "
                    "File rejected for security reasons."
                )
                continue

            # Save to session upload directory
            saved_path = upload_dir / safe_name
            with open(saved_path, "wb") as f:
                f.write(raw_bytes)

            st.session_state.uploaded_file_records.append({
                "name": safe_name,
                "original_name": uf.name,
                "type": ext.upper().lstrip("."),
                "size_bytes": file_size_bytes,
                "size_human": _human_size(file_size_bytes),
                "path": saved_path,
                "status": "Ready",
            })

    records = st.session_state.uploaded_file_records

    if records:
        # Summary badge
        st.markdown(
            f"""
            <div class="files-summary">
              ✅ &nbsp;<strong>{len(records)}</strong> file{"s" if len(records) != 1 else ""} ready for analysis
              &nbsp;•&nbsp; Total: {_human_size(sum(r.get("size_bytes", 0) for r in records))}
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown("#### 📋 Uploaded Documents")

        for idx, rec in enumerate(records):
            ext_key = rec["type"]
            _, badge_color, icon = _EXT_META.get(ext_key, ("FILE", "#6B7280", "📎"))
            safe_display_name = html_escape(rec["name"])

            col_icon, col_info, col_status, col_action = st.columns([0.6, 5, 1.6, 1.3])
            with col_icon:
                st.markdown(
                    f"<div style='font-size:1.9rem;text-align:center;padding-top:4px;'>{icon}</div>",
                    unsafe_allow_html=True,
                )
            with col_info:
                st.markdown(
                    f"""
                    <div class="file-row" style="margin-bottom:0;">
                      <span class="file-type-badge" style="background:{badge_color}22;color:{badge_color};">
                        {ext_key}
                      </span>
                      <span class="file-name">{safe_display_name}</span>
                      <span class="file-size">{rec["size_human"]}</span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with col_status:
                st.markdown(
                    "<div style='padding-top:10px;'>"
                    "<span class='ready-badge'>✓ Ready</span>"
                    "</div>",
                    unsafe_allow_html=True,
                )
            with col_action:
                if st.button("✕ Remove", key=f"remove_{idx}", help=f"Remove {rec['name']}"):
                    try:
                        Path(rec["path"]).unlink(missing_ok=True)
                    except Exception:
                        pass
                    st.session_state.uploaded_file_records.pop(idx)
                    st.rerun()

        st.markdown("<br/>", unsafe_allow_html=True)

        btn_col1, btn_col2, btn_col3 = st.columns([1.5, 1, 2.5])
        with btn_col1:
            if st.button("🗑️ Clear All", use_container_width=True):
                for rec in st.session_state.uploaded_file_records:
                    try:
                        Path(rec["path"]).unlink(missing_ok=True)
                    except Exception:
                        pass
                st.session_state.uploaded_file_records = []
                st.rerun()

        with btn_col3:
            st.button(
                "🚀 Analyze All Documents",
                type="primary",
                use_container_width=True,
                key="analyze_btn",
                on_click=lambda: on_analyze_callback(
                    [rec["path"] for rec in st.session_state.uploaded_file_records]
                ),
                help="Extract events, classify, and prepare for review",
            )
            st.caption("⏱ Analysis typically takes 5–30 seconds depending on file size and count.")

    else:
        # Empty state — guide user
        st.markdown("<br/>", unsafe_allow_html=True)
        with st.container():
            st.markdown(
                """
                <div style="background:#F8FAFC;border:1px solid #E2E8F0;border-radius:12px;
                     padding:28px;text-align:center;max-width:600px;margin:0 auto;">
                  <div style="font-size:2.5rem;margin-bottom:12px;">📁</div>
                  <div style="font-weight:700;font-size:1.05rem;color:#1E293B;margin-bottom:8px;">
                    No documents uploaded yet
                  </div>
                  <div style="font-size:0.9rem;color:#64748B;line-height:1.6;margin-bottom:18px;">
                    Drag and drop files into the upload area above, or use the sample documents
                    below to explore the full workflow immediately.
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.markdown("<br/>", unsafe_allow_html=True)
            demo_col1, demo_col2, demo_col3 = st.columns([1, 2.5, 1])
            with demo_col2:
                st.info(
                    "**Don't have event files handy?**\n\n"
                    "Load pre-bundled academic sample documents (PDF, DOCX, and poster images) "
                    "to explore the complete workflow instantly."
                )
                if st.button(
                    "⚡ Load Academic Sample Documents",
                    use_container_width=True,
                    type="primary",
                ):
                    on_load_samples_callback()
