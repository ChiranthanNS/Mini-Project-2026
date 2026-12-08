"""
Standalone Categories Management Page
Accessible from sidebar at any time, not tied to Review & Arrange step.
"""

import streamlit as st
from pathlib import Path
from modules.keyword_manager import KeywordManager


def render_categories_management_page(km: KeywordManager):
    """
    Render a standalone categories management interface.
    Users can add/delete/modify categories and keywords anytime.
    """
    
    st.title("🗂️ Categories Management")
    st.markdown("Manage event categories and keywords outside of the workflow")
    st.divider()

    # Create two columns for the two main tabs
    tab1, tab2 = st.tabs(["📋 Manage Categories", "🔑 Manage Keywords & Weights"])

    # ============================================================
    # TAB 1: MANAGE CATEGORIES
    # ============================================================
    with tab1:
        st.markdown("## Current Categories")
        
        # Display all current categories
        cats = km.get_categories()
        if cats:
            cat_cols = st.columns([2, 1, 1])
            with cat_cols[0]:
                st.markdown("**Category Name**")
            with cat_cols[1]:
                st.markdown("**Color**")
            with cat_cols[2]:
                st.markdown("**Action**")
            
            st.divider()
            
            for cat in cats:
                col1, col2, col3 = st.columns([2, 1, 1])
                
                with col1:
                    st.markdown(f"### {cat}")
                
                with col2:
                    current_color = km.get_color(cat)
                    new_color = st.color_picker(
                        "Pick color",
                        value=current_color,
                        key=f"color_picker_{cat}",
                        label_visibility="collapsed"
                    )
                    if new_color != current_color:
                        km.colors[cat] = new_color
                        st.success(f"Color updated for {cat}")
                
                with col3:
                    if cat != "Other":
                        if st.button("🗑️ Delete", key=f"delete_cat_{cat}"):
                            km.remove_category(cat)
                            st.success(f"Deleted category: {cat}")
                            st.rerun()
                    else:
                        st.markdown("*Required*")
        
        st.divider()
        
        # Add new category section
        st.markdown("## ➕ Add New Category")
        
        col1, col2, col3 = st.columns([2, 1, 1])
        
        with col1:
            new_cat_name = st.text_input(
                "Category Name",
                placeholder="e.g., Alumni Meet, Research Publication",
                key="new_category_name"
            )
        
        with col2:
            new_cat_color = st.color_picker(
                "Category Color",
                value="#8B5CF6",
                key="new_category_color",
                label_visibility="collapsed"
            )
        
        with col3:
            if st.button("➕ Add Category", use_container_width=True):
                if new_cat_name:
                    if km.add_category(new_cat_name, new_cat_color):
                        st.success(f"✅ Added category: {new_cat_name}")
                        st.rerun()
                    else:
                        st.warning(f"Category '{new_cat_name}' already exists")
                else:
                    st.error("Please enter a category name")

    # ============================================================
    # TAB 2: MANAGE KEYWORDS & WEIGHTS
    # ============================================================
    with tab2:
        cats = km.get_categories()
        
        if not cats:
            st.info("No categories available. Add categories first.")
        else:
            # Select category
            st.markdown("## Select Category")
            selected_cat = st.selectbox(
                "Choose a category to manage keywords:",
                options=cats,
                key="keyword_category_select"
            )
            
            st.divider()
            
            # Display current keywords
            st.markdown(f"## Keywords for `{selected_cat}`")
            
            keywords_dict = km.get_keywords(selected_cat)
            
            if keywords_dict:
                kw_cols = st.columns([2, 1, 0.8])
                with kw_cols[0]:
                    st.markdown("**Keyword/Phrase**")
                with kw_cols[1]:
                    st.markdown("**Weight**")
                with kw_cols[2]:
                    st.markdown("**Action**")
                
                st.divider()
                
                for keyword, weight in sorted(keywords_dict.items()):
                    kw_col1, kw_col2, kw_col3 = st.columns([2, 1, 0.8])
                    
                    with kw_col1:
                        st.markdown(f"`{keyword}`")
                    
                    with kw_col2:
                        new_weight = st.number_input(
                            f"Weight for {keyword}",
                            min_value=1,
                            max_value=10,
                            value=weight,
                            key=f"weight_{selected_cat}_{keyword}",
                            label_visibility="collapsed"
                        )
                        if new_weight != weight:
                            km.set_keyword(selected_cat, keyword, int(new_weight))
                            st.success(f"Weight updated: {keyword} → {new_weight}")
                    
                    with kw_col3:
                        if st.button("🗑️ Remove", key=f"remove_kw_{selected_cat}_{keyword}"):
                            km.remove_keyword(selected_cat, keyword)
                            st.success(f"Removed keyword: {keyword}")
                            st.rerun()
            else:
                st.info(f"No keywords defined for `{selected_cat}` yet.")
            
            st.divider()
            
            # Add new keyword section
            st.markdown(f"## ➕ Add Keyword to `{selected_cat}`")
            
            ak_col1, ak_col2, ak_col3 = st.columns([2, 1, 1])
            
            with ak_col1:
                new_kw_text = st.text_input(
                    "Keyword or Phrase",
                    placeholder="e.g., alumni meet, 24-hour challenge",
                    key=f"new_kw_input_{selected_cat}"
                )
            
            with ak_col2:
                new_kw_weight = st.number_input(
                    "Weight (1-10)",
                    min_value=1,
                    max_value=10,
                    value=5,
                    key=f"new_kw_weight_{selected_cat}",
                    label_visibility="collapsed"
                )
            
            with ak_col3:
                if st.button("➕ Add Keyword", use_container_width=True):
                    if new_kw_text:
                        if km.set_keyword(selected_cat, new_kw_text, int(new_kw_weight)):
                            st.success(f"✅ Added keyword: {new_kw_text} (Weight: {new_kw_weight})")
                            st.rerun()
                        else:
                            st.warning("Keyword already exists")
                    else:
                        st.error("Please enter a keyword or phrase")

    # ============================================================
    # WEIGHT GUIDE
    # ============================================================
    st.divider()
    st.markdown("## 📊 Weight Selection Guide")
    
    guide_col1, guide_col2, guide_col3 = st.columns(3)
    
    with guide_col1:
        st.markdown("### 🔴 High Weight (8-10)")
        st.markdown("""
        Use for:
        - **Primary identifiers**
        - **Exact matches**
        - **Category keywords**
        
        Examples:
        - "workshop"
        - "hackathon"
        - "seminar"
        """)
    
    with guide_col2:
        st.markdown("### 🟡 Medium Weight (5-7)")
        st.markdown("""
        Use for:
        - **Strong indicators**
        - **Common markers**
        - **Context clues**
        
        Examples:
        - "hands-on"
        - "innovation"
        - "competition"
        """)
    
    with guide_col3:
        st.markdown("### 🟢 Low Weight (1-4)")
        st.markdown("""
        Use for:
        - **Secondary indicators**
        - **Generic terms**
        - **Fallback patterns**
        
        Examples:
        - "event"
        - "activity"
        - "session"
        """)

    st.divider()
    
    # ============================================================
    # EXPORT/IMPORT SECTION
    # ============================================================
    st.markdown("## 💾 Backup & Import")
    
    exp_col1, exp_col2 = st.columns(2)
    
    with exp_col1:
        st.markdown("### Export Categories")
        if st.button("📥 Export as JSON", use_container_width=True):
            json_data = km.export_to_json()
            st.download_button(
                label="Download JSON",
                data=json_data,
                file_name="categories_backup.json",
                mime="application/json",
                use_container_width=True
            )
    
    with exp_col2:
        st.markdown("### Import Categories")
        uploaded_file = st.file_uploader(
            "Upload JSON file",
            type=["json"],
            key="import_categories"
        )
        if uploaded_file:
            try:
                json_content = uploaded_file.read().decode("utf-8")
                new_km = KeywordManager.from_json(json_content)
                st.session_state.keyword_manager = new_km
                st.success("✅ Categories imported successfully!")
                st.rerun()
            except Exception as e:
                st.error(f"Error importing: {str(e)}")
    
    st.divider()
    
    # Reset to defaults option
    if st.button("🔄 Reset to Default Categories", use_container_width=True):
        if st.session_state.get("confirm_reset"):
            km.reset_to_defaults()
            st.success("✅ Reset to default categories")
            st.session_state.confirm_reset = False
            st.rerun()
        else:
            st.session_state.confirm_reset = True
            st.warning("⚠️ Click again to confirm reset to defaults")
