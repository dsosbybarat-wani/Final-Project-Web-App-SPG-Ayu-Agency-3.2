

def _render_admin_evaluation_category(category: str, title: str):
    st.markdown(f"## 🧪 {title}")
    st.caption("Pilih periode yang sama untuk seluruh laporan pada kategori ini.")

    today = (datetime.utcnow() + timedelta(hours=7)).date()
    st.session_state.setdefault("evaluation_category_start", today - timedelta(days=29))
    st.session_state.setdefault("evaluation_category_end", today)
    col_start, col_end = st.columns(2)
    with col_start:
        start_date = st.date_input(
            "Dari",
            key="evaluation_category_start",
        )
    with col_end:
        end_date = st.date_input(
            "Sampai",
            key="evaluation_category_end",
        )

    if start_date > end_date:
        st.warning("Tanggal mulai harus ≤ tanggal akhir.")
        return

    from pages.admin.evaluation import (
        EVALUATION_TAB_CATEGORIES,
        render_evaluation,
    )
    from pages.admin.evaluation_advanced import (
        EVALUATION_ADVANCED_TAB_CATEGORIES,
        render_evaluation_advanced,
    )

    all_tab_categories = {
        **EVALUATION_TAB_CATEGORIES,
        **EVALUATION_ADVANCED_TAB_CATEGORIES,
    }
    selected_tabs = [
        tab_name
        for tab_name, tab_category in all_tab_categories.items()
        if tab_category == category
    ]
    tab_labels = {
        "Compliance Report": "📋 Compliance Report",
        "Success Rate LKK": "🎯 Success Rate LKK",
        "Jam Efektif SPG": "⏰ Jam Efektif SPG",
        "Data Integrity Report": "🔍 Data Integrity Report",
        "Productivity": "⚡ Productivity",
        "Target per SPG": "🎯 Target per SPG",
        "Target Harian per Team": "📅 Target Harian per Team",
        "Kesesuaian Lokasi SPG": "📍 Kesesuaian Lokasi SPG",
        "Kesesuaian Lokasi Supervisi": "📍 Kesesuaian Lokasi Supervisi",
        "Heatmap": "🗺️ Heatmap",
        "Tren": "📈 Tren",
        "Demografi × Brand": "👥 Demografi × Brand",
        "Brand Performance": "🚬 Brand Performance",
        "Export Excel": "📥 Export Excel",
    }
    tabs = st.tabs([tab_labels[tab_name] for tab_name in selected_tabs])
    tab_containers = dict(zip(selected_tabs, tabs))

    render_evaluation(
        category,
        start_date,
        end_date,
        tab_containers=tab_containers,
    )
    render_evaluation_advanced(
        category,
        start_date,
        end_date,
        tab_containers=tab_containers,
    )


def render_admin_page(admin_view: str):
    evaluation_category = ADMIN_EVALUATION_CATEGORIES.get(admin_view)
    if evaluation_category is not None:
        category, title = evaluation_category
        _render_admin_evaluation_category(category, title)
        return
    if admin_view == "Evaluasi":
        from pages.admin.evaluation import render_evaluation

        render_evaluation()
        return
    if admin_view == "Evaluasi_Lanjutan":
        from pages.admin.evaluation_advanced import render_evaluation_advanced

        render_evaluation_advanced()
        return
    ADMIN_PAGES.get(admin_view, lambda: render_admin_dashboard())()
