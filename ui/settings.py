"""
Report Settings & Final Validation Page.
Three tabs:
  1. Publication Details — institution, department, title, logo
  2. Custom Keywords    — upload CSV/JSON to override classification engine
  3. Appearance         — primary/secondary colour pickers with preview
"""

from pathlib import Path
from typing import Callable, Dict, List
import streamlit as st
from PIL import Image

from config import DEFAULT_REPORT_SETTINGS
from modules.image_processor import ImageProcessor
from modules.keyword_manager import KeywordManager
from modules.classifier import EventClassifier
from modules.security import html_escape


def render_settings_page(
    events: List[Dict],
    session_temp_dir: Path,
    on_generate_pdf_callback: Callable[[Dict], None],
    on_back_to_dashboard_callback: Callable[[], None],
):
    """Render Report Settings with three tabs and final pre-flight validation."""

    st.markdown(
        """
        <div style="margin-bottom:1.4rem;">
          <h2 style="color:#1E3A8A;font-weight:800;margin-bottom:2px;">
            Report Settings &amp; Final Validation
          </h2>
          <p style="color:#64748B;font-size:0.95rem;">
            Configure publication details, customise the classification engine,
            and set appearance options before generating your newsletter.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if "report_settings" not in st.session_state:
        st.session_state.report_settings = dict(DEFAULT_REPORT_SETTINGS)

    current_settings = st.session_state.report_settings

    # ── Pre-flight Validation ──────────────────────────────────────────────
    total_events = len(events)
    events_no_photos = [e for e in events if not e.get("images")]
    events_no_dates = [e for e in events if not e.get("date")]
    needs_review_count = sum(1 for e in events if e.get("needs_review"))

    vcol1, vcol2, vcol3 = st.columns(3)
    with vcol1:
        st.metric("Events Ready", total_events)
        if events_no_photos:
            st.warning(f"⚠️ {len(events_no_photos)} event(s) missing photographs — placeholders used.")
        else:
            st.success("✓ All events have photographs.")
    with vcol2:
        if events_no_dates:
            st.info(f"ℹ️ {len(events_no_dates)} event(s) have no date specified.")
        else:
            st.success("✓ All events have dates.")
    with vcol3:
        if needs_review_count:
            st.warning(f"⚠️ {needs_review_count} event(s) flagged for review. Consider verifying before generating.")
        else:
            st.success("✓ No events flagged for review.")

    st.divider()

    # ── Three Tabs ──────────────────────────────────────────────────────────
    tab_pub, tab_kw, tab_app = st.tabs([
        "🏛️ Publication Details",
        "🗂️ Custom Keywords & Categories",
        "🎨 Appearance",
    ])

    # ════════════════════════════════════════════
    # TAB 1 — Publication Details
    # ════════════════════════════════════════════
    with tab_pub:
        st.markdown("#### Institutional & Newsletter Metadata")
        st.markdown(
            "<p style='color:#64748B;font-size:0.88rem;'>These fields appear on the cover page "
            "and running headers of the generated newsletter.</p>",
            unsafe_allow_html=True,
        )

        with st.form("report_settings_form"):
            col_inst, col_dept = st.columns(2)
            with col_inst:
                inst_name = st.text_input(
                    "Institution Name *",
                    value=current_settings.get("institution_name", "Vidyavardhaka College of Engineering"),
                )
            with col_dept:
                dept_name = st.text_input(
                    "Department / Program *",
                    value=current_settings.get("department_name", "Department of Computer Science & Engineering"),
                )

            col_title, col_sub = st.columns([1.5, 1])
            with col_title:
                rep_title = st.text_input(
                    "Report Title *",
                    value=current_settings.get("report_title", "Department Event Newsletter"),
                )
            with col_sub:
                subtitle = st.text_input(
                    "Subtitle (optional)",
                    value=current_settings.get("subtitle", "Comprehensive Activity Compendium"),
                )

            col_yr, col_period = st.columns(2)
            with col_yr:
                acad_year = st.text_input(
                    "Academic Year *",
                    value=current_settings.get("academic_year", "2026–2027"),
                )
            with col_period:
                period = st.text_input(
                    "Reporting Period *",
                    value=current_settings.get("reporting_period", "June 2026 – September 2026"),
                )

            st.markdown("**Institution Logo**")
            existing_logo = current_settings.get("logo_path")
            if existing_logo and Path(existing_logo).exists():
                st.image(str(existing_logo), width=110, caption="Current logo")

            logo_file = st.file_uploader(
                "Upload logo (PNG, JPG)",
                type=["png", "jpg", "jpeg"],
                key="logo_uploader",
            )

            st.markdown("<br/>", unsafe_allow_html=True)
            btn_back, _, btn_gen = st.columns([1.2, 1, 2])
            with btn_back:
                back_clicked = st.form_submit_button("← Back to Dashboard", use_container_width=True)
            with btn_gen:
                generate_clicked = st.form_submit_button(
                    "🚀 Generate Newsletter (PDF + DOCX + Excel)",
                    type="primary",
                    use_container_width=True,
                )

            if generate_clicked:
                if not inst_name.strip() or not rep_title.strip():
                    st.error("Institution Name and Report Title are required.")
                else:
                    logo_path_to_save = existing_logo
                    if logo_file:
                        logos_dir = session_temp_dir / "logos"
                        logos_dir.mkdir(parents=True, exist_ok=True)
                        saved_logo = ImageProcessor.save_image_bytes(
                            image_bytes=logo_file.getvalue(),
                            destination_dir=logos_dir,
                            prefix="inst_logo",
                            extension=Path(logo_file.name).suffix.lower(),
                        )
                        logo_path_to_save = str(saved_logo)

                    updated_settings = {
                        "institution_name": inst_name.strip(),
                        "department_name": dept_name.strip(),
                        "report_title": rep_title.strip(),
                        "subtitle": subtitle.strip(),
                        "academic_year": acad_year.strip(),
                        "reporting_period": period.strip(),
                        "logo_path": logo_path_to_save,
                        # Preserve colours from session (set in Appearance tab)
                        "primary_color": current_settings.get("primary_color", "#1E3A8A"),
                        "secondary_color": current_settings.get("secondary_color", "#D97706"),
                    }
                    st.session_state.report_settings = updated_settings
                    on_generate_pdf_callback(updated_settings)

            if back_clicked:
                on_back_to_dashboard_callback()

    # ════════════════════════════════════════════
    # TAB 2 — Custom Keywords & Categories
    # ════════════════════════════════════════════
    with tab_kw:
        st.markdown("#### Upload Custom Classification Configuration")
        st.markdown(
            """
            <div style="background:#EFF6FF;border:1px solid #BFDBFE;border-radius:8px;
                 padding:12px 16px;font-size:0.88rem;color:#1E40AF;margin-bottom:1rem;">
              <strong>How it works:</strong> Upload a CSV or JSON file to define your own categories and
              classification keywords. The classifier will use <em>only your custom keywords</em> after
              applying — giving you 100% control over what events are classified into which category.<br><br>
              After applying, all existing events are automatically reclassified using your new keywords.
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Template download section
        dl_col1, dl_col2 = st.columns(2)
        km: KeywordManager = st.session_state.keyword_manager
        with dl_col1:
            csv_bytes = km.export_to_csv()
            st.download_button(
                label="📥 Download Current Config as CSV Template",
                data=csv_bytes,
                file_name="keyword_config_template.csv",
                mime="text/csv",
                use_container_width=True,
                help="Download the current keyword configuration as a CSV file. Edit and re-upload.",
            )
        with dl_col2:
            json_str = km.export_to_json()
            st.download_button(
                label="📥 Download Current Config as JSON Template",
                data=json_str,
                file_name="keyword_config_template.json",
                mime="application/json",
                use_container_width=True,
                help="Download the current keyword configuration as a JSON file. Edit and re-upload.",
            )

        st.markdown(
            """
            <details style="margin-bottom:1rem;">
              <summary style="cursor:pointer;font-weight:600;color:#1E3A8A;font-size:0.9rem;">
                📋 CSV Format Specification (click to expand)
              </summary>
              <div style="background:#F8FAFC;border-radius:8px;padding:12px;margin-top:8px;font-size:0.85rem;font-family:monospace;">
                <strong>Required columns:</strong> category, keyword, weight<br>
                <strong>weight:</strong> integer 1–10 (higher = stronger signal)<br><br>
                <code>category,keyword,weight</code><br>
                <code>Workshop,hands-on session,5</code><br>
                <code>Workshop,practical training,4</code><br>
                <code>Hackathon,buildathon,5</code><br>
                <code>Custom Category,my keyword,3</code>
              </div>
            </details>
            """,
            unsafe_allow_html=True,
        )

        uploaded_kw_file = st.file_uploader(
            "Upload your keyword configuration file (CSV or JSON)",
            type=["csv", "json"],
            key="kw_upload_widget",
        )

        if uploaded_kw_file is not None:
            raw_bytes = uploaded_kw_file.getvalue()
            file_ext = Path(uploaded_kw_file.name).suffix.lower()

            try:
                if file_ext == ".csv":
                    new_km = KeywordManager.load_from_csv(raw_bytes)
                elif file_ext == ".json":
                    new_km = KeywordManager.load_from_json(raw_bytes.decode("utf-8", errors="replace"))
                else:
                    st.error("Only .csv and .json files are supported.")
                    new_km = None

                if new_km is not None:
                    # Preview the parsed config
                    st.success(
                        f"✓ Parsed successfully: **{len(new_km.get_categories())} categories**, "
                        f"**{sum(len(v) for v in new_km.keywords.values())} total keywords**"
                    )

                    with st.expander("👁️ Preview Parsed Configuration", expanded=False):
                        for cat in new_km.get_categories():
                            kws = new_km.get_keywords(cat)
                            color = new_km.get_color(cat)
                            st.markdown(
                                f"<span style='color:{color};font-weight:700;'>● {html_escape(cat)}</span> "
                                f"— {len(kws)} keywords",
                                unsafe_allow_html=True,
                            )
                            if kws:
                                top_kws = sorted(kws.items(), key=lambda x: -x[1])[:5]
                                st.caption(
                                    "Top keywords: " + ", ".join(
                                        f"`{k}` ({w})" for k, w in top_kws
                                    )
                                )

                    apply_col, _ = st.columns([1.5, 2.5])
                    with apply_col:
                        if st.button(
                            "✅ Apply Custom Configuration & Reclassify All Events",
                            type="primary",
                            use_container_width=True,
                            key="apply_custom_kw",
                        ):
                            st.session_state.keyword_manager = new_km
                            # Reclassify all existing events with the new keywords
                            classifier = EventClassifier(new_km)
                            reclassified = []
                            for ev in st.session_state.events:
                                reclassified.append(classifier.reclassify_with_new_keywords(ev))
                            st.session_state.events = reclassified
                            st.success(
                                f"✅ Custom configuration applied! "
                                f"{len(reclassified)} event(s) reclassified with your custom keywords."
                            )
                            st.rerun()

            except ValueError as exc:
                st.error(f"❌ Configuration file error: {exc}")

        st.divider()

        # Reset to defaults
        reset_col, _ = st.columns([1.5, 2.5])
        with reset_col:
            if st.button("🔄 Reset to Default Keywords", use_container_width=True):
                st.session_state.keyword_manager.reset_to_defaults()
                classifier = EventClassifier(st.session_state.keyword_manager)
                reclassified = [
                    classifier.reclassify_with_new_keywords(ev)
                    for ev in st.session_state.events
                ]
                st.session_state.events = reclassified
                st.success("✓ Reset to default keywords. All events reclassified.")
                st.rerun()

        # Current keywords quick-view
        with st.expander("📖 View Current Active Keywords", expanded=False):
            km_active: KeywordManager = st.session_state.keyword_manager
            for cat in km_active.get_categories():
                kws = km_active.get_keywords(cat)
                if not kws:
                    continue
                color = km_active.get_color(cat)
                st.markdown(
                    f"<span style='color:{color};font-weight:700;'>● {html_escape(cat)}</span> "
                    f"({len(kws)} keywords)",
                    unsafe_allow_html=True,
                )

    # ════════════════════════════════════════════
    # TAB 3 — Appearance
    # ════════════════════════════════════════════
    with tab_app:
        st.markdown("#### Brand Colour Customisation")
        st.markdown(
            "<p style='color:#64748B;font-size:0.88rem;margin-bottom:1rem;'>"
            "These colours are applied to the PDF cover page, section headers, stats table, "
            "and the category distribution pie chart.</p>",
            unsafe_allow_html=True,
        )

        col_primary, col_secondary = st.columns(2)
        with col_primary:
            new_primary = st.color_picker(
                "Primary Brand Colour",
                value=current_settings.get("primary_color", "#1E3A8A"),
                key="primary_color_picker",
                help="Used for cover page title, section headers, and stats table header.",
            )
            st.caption("Used for headers, cover page, and category banners")

        with col_secondary:
            new_secondary = st.color_picker(
                "Accent / Secondary Colour",
                value=current_settings.get("secondary_color", "#D97706"),
                key="secondary_color_picker",
                help="Used for the cover page divider line and decorative accents.",
            )
            st.caption("Used for divider lines and accents")

        # Live preview swatch
        st.markdown(
            f"""
            <div style="margin-top:16px;border-radius:10px;overflow:hidden;
                 border:1px solid #E2E8F0;width:360px;">
              <div style="background:{new_primary};padding:14px 20px;
                   color:#FFFFFF;font-weight:700;font-size:1rem;letter-spacing:0.5px;">
                ● SECTION HEADER PREVIEW
              </div>
              <div style="background:#F8FAFC;padding:12px 20px;font-size:0.88rem;color:#374151;">
                Event details and metadata will appear here in the PDF.
              </div>
              <div style="height:4px;background:linear-gradient(90deg,{new_primary},{new_secondary});"></div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown("<br/>", unsafe_allow_html=True)
        if st.button("💾 Save Colour Settings", type="primary"):
            st.session_state.report_settings["primary_color"] = new_primary
            st.session_state.report_settings["secondary_color"] = new_secondary
            st.success("✓ Colour settings saved. They will apply to the next generated PDF.")
