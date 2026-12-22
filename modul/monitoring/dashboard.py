
# ====================================================
# ADMIN: DASHBOARD DAN KOMPONEN MONITORING
# ====================================================
# Source: pages/admin/dashboard.py
def _open_admin_view(view: str) -> None:
    st.session_state["admin_view"] = view
    st.rerun()


def _set_admin_date_range_preset(preset: str, key_prefix: str) -> None:
    today = (datetime.utcnow() + timedelta(hours=7)).date()
    if preset == "7 Hari":
        start = today - timedelta(days=6)
    elif preset == "Bulan Ini":
        start = today.replace(day=1)
    else:
        start = today
    st.session_state[f"{key_prefix}_start"] = start
    st.session_state[f"{key_prefix}_end"] = today
    st.session_state[f"{key_prefix}_applied_start"] = start
    st.session_state[f"{key_prefix}_applied_end"] = today

    brand_options = st.session_state.get(f"{key_prefix}_brand_options")
    if brand_options is not None:
        selected_brand = st.session_state.get(
            f"{key_prefix}_brand",
            ALL_BRAND_OPTION,
        )
        st.session_state[f"{key_prefix}_applied_brands"] = (
            list(brand_options)
            if selected_brand == ALL_BRAND_OPTION or not selected_brand
            else [selected_brand]
        )
    st.session_state[f"{key_prefix}_invalid_range"] = False


def _select_all_filter_options(state_key, options):
    st.session_state[state_key] = list(options)


ALL_BRAND_OPTION = "All Brand"


def _render_admin_date_range_filter(
    key_prefix: str,
    default_start: date | None = None,
    default_end: date | None = None,
    brand_options: list[str] | None = None,
) -> tuple[date, date, list[str]]:
    today = (datetime.utcnow() + timedelta(hours=7)).date()
    start_key = f"{key_prefix}_start"
    end_key = f"{key_prefix}_end"
    applied_start_key = f"{key_prefix}_applied_start"
    applied_end_key = f"{key_prefix}_applied_end"
    brand_key = f"{key_prefix}_brand"
    applied_brand_key = f"{key_prefix}_applied_brands"
    brand_options_key = f"{key_prefix}_brand_options"

    show_brand_filter = brand_options is not None
    clean_brand_options = list(dict.fromkeys(brand_options or []))
    brand_choices = [ALL_BRAND_OPTION] + clean_brand_options

    if show_brand_filter:
        previous_brand_options = st.session_state.get(brand_options_key)
        current_choice = st.session_state.get(brand_key)
        if previous_brand_options is not None and current_choice not in (
            None,
            ALL_BRAND_OPTION,
        ):
            if current_choice not in clean_brand_options:
                st.session_state[brand_key] = ALL_BRAND_OPTION
        st.session_state[brand_options_key] = clean_brand_options

    st.session_state.setdefault(start_key, default_start or today)
    st.session_state.setdefault(end_key, default_end or today)
    st.session_state.setdefault(applied_start_key, st.session_state[start_key])
    st.session_state.setdefault(applied_end_key, st.session_state[end_key])

    if show_brand_filter:
        st.session_state.setdefault(brand_key, ALL_BRAND_OPTION)
        st.session_state.setdefault(applied_brand_key, list(clean_brand_options))

    date_columns = st.columns(2)
    with date_columns[0]:
        st.date_input("Dari", key=start_key)
    with date_columns[1]:
        st.date_input("Sampai", key=end_key)

    if show_brand_filter:
        brand_columns = st.columns([5, 1])
        with brand_columns[0]:
            st.selectbox(
                "Filter Brand / Merek Rokok",
                options=brand_choices,
                key=brand_key,
            )
        st.caption(
            "Pilih satu brand atau pilih 'All Brand' untuk menampilkan semua brand."
        )

    preset_columns = st.columns(3)
    for column, preset in zip(
        preset_columns, ("Hari Ini", "7 Hari", "Bulan Ini")
    ):
        with column:
            st.button(
                preset,
                key=f"{key_prefix}_preset_{preset}",
                on_click=_set_admin_date_range_preset,
                args=(preset, key_prefix),
                type="secondary",
                width="stretch",
            )

    if st.button(
        "⌕  Tampilkan",
        key=f"{key_prefix}_apply",
        type="primary",
        width="stretch",
    ):
        start = st.session_state[start_key]
        end = st.session_state[end_key]
        if start > end:
            st.session_state[f"{key_prefix}_invalid_range"] = True
        else:
            st.session_state[applied_start_key] = start
            st.session_state[applied_end_key] = end
            if show_brand_filter:
                chosen = st.session_state.get(brand_key, ALL_BRAND_OPTION)
                if chosen == ALL_BRAND_OPTION or not chosen:
                    st.session_state[applied_brand_key] = list(clean_brand_options)
                else:
                    st.session_state[applied_brand_key] = [chosen]
            st.session_state[f"{key_prefix}_invalid_range"] = False

    if st.session_state.get(f"{key_prefix}_invalid_range"):
        st.warning("Tanggal mulai harus sebelum atau sama dengan tanggal akhir.")

    return (
        st.session_state[applied_start_key],
        st.session_state[applied_end_key],
        st.session_state.get(applied_brand_key, []) if show_brand_filter else [],
    )

def _get_brand_filter_options(sales: pd.DataFrame) -> list[str]:
    brands = list(load_master_brands())
    if "Brand_Rokok" in sales.columns:
        brands.extend(sales["Brand_Rokok"].dropna().astype(str).tolist())
    unique_brands = {}
    for brand in brands:
        label = str(brand or "").strip()
        if label and label.casefold() not in {"-", "nan", "none"}:
            unique_brands.setdefault(label.casefold(), label)
    return sorted(unique_brands.values(), key=str.casefold)


def _render_sales_grouped_bar_chart(
    sales: pd.DataFrame,
    category_column: str,
    category_label: str,
    category_order: list[str] | None = None,
    date_category: bool = False,
) -> None:
    import altair as alt

    chart_sales = sales[
        [category_column, "Brand_Rokok", "Jumlah_Bungkus"]
    ].copy()
    if date_category:
        chart_sales["_Chart_Category"] = chart_sales[category_column].map(
            lambda value: value.strftime("%d-%m-%Y")
        )
        category_order = (
            chart_sales[[category_column]]
            .drop_duplicates()
            .sort_values(category_column)[category_column]
            .map(lambda value: value.strftime("%d-%m-%Y"))
            .tolist()
        )
    else:
        chart_sales["_Chart_Category"] = (
            chart_sales[category_column].fillna("").astype(str).str.strip()
        )

    chart_sales["Brand_Rokok"] = (
        chart_sales["Brand_Rokok"].fillna("").astype(str).str.strip()
    )
    missing_brand = chart_sales["Brand_Rokok"].str.casefold().isin(
        {"", "-", "nan", "none"}
    )
    chart_sales.loc[missing_brand, "Brand_Rokok"] = "(Tidak Diisi)"
    chart_sales["Jumlah_Bungkus"] = pd.to_numeric(
        chart_sales["Jumlah_Bungkus"], errors="coerce"
    ).fillna(0)
    chart = (
        chart_sales.groupby(
            ["_Chart_Category", "Brand_Rokok"],
            as_index=False,
            dropna=False,
        )["Jumlah_Bungkus"]
        .sum()
    )
    if category_order is None:
        category_order = sorted(chart["_Chart_Category"].unique())
    brand_order = sorted(chart["Brand_Rokok"].unique(), key=str.casefold)
    sales_chart = (
        alt.Chart(chart)
        .mark_bar()
        .encode(
            x=alt.X(
                "_Chart_Category:N",
                title=category_label,
                sort=category_order,
                axis=alt.Axis(labelAngle=-45),
            ),
            xOffset=alt.XOffset("Brand_Rokok:N", sort=brand_order),
            y=alt.Y("Jumlah_Bungkus:Q", title="Jumlah Bungkus"),
            color=alt.Color("Brand_Rokok:N", title="Merek", sort=brand_order),
            tooltip=[
                alt.Tooltip("_Chart_Category:N", title=category_label),
                alt.Tooltip("Brand_Rokok:N", title="Merek"),
                alt.Tooltip(
                    "Jumlah_Bungkus:Q",
                    title="Jumlah Bungkus",
                    format=",",
                ),
            ],
        )
    )
    st.altair_chart(sales_chart, width="stretch")


def _get_spg_filter_options(
    sales: pd.DataFrame,
    scheduled_days: pd.DataFrame,
) -> list[str]:
    names = []
    for frame in (sales, scheduled_days):
        if "Nama_SPG" in frame.columns:
            names.extend(frame["Nama_SPG"].dropna().astype(str).tolist())
    unique_names = {}
    for name in names:
        label = name.strip()
        if label and label.casefold() not in {"-", "nan", "none"}:
            unique_names.setdefault(label.casefold(), label)
    return sorted(unique_names.values(), key=str.casefold)


def _render_spg_name_filter(
    sales: pd.DataFrame,
    scheduled_days: pd.DataFrame,
) -> set[str] | None:
    options = _get_spg_filter_options(sales, scheduled_days)
    all_spgs_label = "Semua SPG"
    state_key = "admin_spg_leaderboard_selected_spg"
    filter_options = [all_spgs_label, *options]
    if st.session_state.get(state_key) not in filter_options:
        st.session_state[state_key] = all_spgs_label

    selected_name = st.selectbox(
        "Filter SPG",
        options=filter_options,
        key=state_key,
    )
    if selected_name == all_spgs_label:
        return None
    return {" ".join(selected_name.casefold().split())}


def render_admin_dashboard():
    st.markdown("## Dashboard")
    st.caption("Ringkasan penjualan dan aktivitas lapangan. Gunakan navigasi di sidebar untuk pengelolaan data.")

    with st.container(border=True):
        st.markdown("### Filter Tanggal Dashboard")
        st.caption(
            "Rentang tanggal ini mengatur ringkasan, tabel penjualan, dan grafik "
            "di Dashboard Utama."
        )
        today = (datetime.utcnow() + timedelta(hours=7)).date()
        st.session_state.setdefault("admin_sales_start", today)
        st.session_state.setdefault("admin_sales_end", today)
        sales = load_admin_dashboard_sales()
        dashboard_start_date, dashboard_end_date, dashboard_brands = (
            _render_admin_date_range_filter(
                "admin_sales",
                brand_options=_get_brand_filter_options(sales),
            )
        )
        dashboard_brand_keys = {
            normalize_brand_key(brand) for brand in dashboard_brands
        }

        st.markdown("### Grafik Penjualan")
        if sales.empty or "Waktu" not in sales.columns:
            st.info("Belum ada data penjualan pada rentang tanggal ini.")
        else:
            sales = sales[
                sales["Tanggal_Date"].between(
                    dashboard_start_date, dashboard_end_date
                )
            ].copy()
            if dashboard_brand_keys and "_Brand_Rokok_Key" in sales.columns:
                sales = sales[
                    sales["_Brand_Rokok_Key"]
                    .isin(dashboard_brand_keys)
                ]
            if sales.empty:
                st.info(
                    "Belum ada data penjualan untuk rentang tanggal dan brand "
                    "yang dipilih."
                )
            else:
                _render_sales_grouped_bar_chart(
                    sales,
                    category_column="Tanggal_Date",
                    category_label="Tanggal",
                    date_category=True,
                )

    if not st.toggle(
        "Tampilkan ringkasan dan rincian penjualan",
        value=False,
        key="admin_dashboard_show_sales_details",
    ):
        return

    st.markdown("---")
    st.markdown("#### 🌐 Ringkasan Cepat Data Masuk (All User)")

    df_all_users = load_admin_dashboard_sales()
    df_all_supervisi = load_supervisi_database()

    if not df_all_users.empty:
        df_all_users = df_all_users[
            df_all_users["Tanggal_Date"].between(
                dashboard_start_date, dashboard_end_date
            )
        ].copy()
        if dashboard_brand_keys and "_Brand_Rokok_Key" in df_all_users.columns:
            df_all_users = df_all_users[
                df_all_users["_Brand_Rokok_Key"]
                .isin(dashboard_brand_keys)
            ].copy()
        if df_all_users.empty:
            st.info(
                "Tidak ada data penjualan pada rentang tanggal dan brand yang dipilih."
            )
            return
        df_all_users = df_all_users.drop(columns=["_Brand_Rokok_Key"], errors="ignore")

        total_packs_range = int(df_all_users["Jumlah_Bungkus"].sum())
        total_consumers_range = len(df_all_users)
        target_groups = (
            df_all_users.groupby(
                ["Tanggal", "Promotor", "Kota_Kab", "Brand_Rokok"],
                dropna=False,
            )
            .size()
            .reset_index(name="Jumlah_Entry")
        )
        target_groups["Brand_Rokok_Clean"] = target_groups[
            "Brand_Rokok"
        ].apply(clean_brand_target_name)
        target_groups = target_groups.drop_duplicates(
            ["Tanggal", "Promotor", "Kota_Kab", "Brand_Rokok_Clean"]
        )
        target_total_range = int(
            target_groups["Brand_Rokok_Clean"]
            .apply(lambda brand: get_target_for_brand(brand, "target_team", 50))
            .sum()
        )
        achievement_range = (
            int(total_packs_range / target_total_range * 100)
            if target_total_range > 0
            else 0
        )

        range_label = (
            f"{dashboard_start_date.strftime('%d-%m-%Y')} – "
            f"{dashboard_end_date.strftime('%d-%m-%Y')}"
        )
        kpi_col1, kpi_col2, kpi_col3, kpi_col4 = st.columns(4)
        with kpi_col1:
            render_dashboard_card(
                f"""
                <div>
                    <div class="card-value">{total_packs_range:,} bks</div>
                    <div class="card-subtext">{range_label}</div>
                </div>""",
                "Omset Periode Dipilih",
            )
        with kpi_col2:
            render_dashboard_card(
                f"""
                <div>
                    <div class="card-value">{target_total_range:,} bks</div>
                    <div class="card-subtext">{range_label}</div>
                </div>""",
                "Target Team Periode Dipilih",
            )
        with kpi_col3:
            render_dashboard_card(
                f"""
                <div>
                    <div class="card-value-green">{achievement_range}%</div>
                </div>""",
                "Pencapaian Target Periode Dipilih",
            )
        with kpi_col4:
            render_dashboard_card(
                f"""
                <div>
                    <div class="card-value">{total_consumers_range:,}</div>
                    <div class="card-subtext">{range_label}</div>
                </div>""",
                "Konsumen Beli Periode Dipilih",
            )

        all_teams_admin = sorted(df_all_users["Promotor"].dropna().unique().tolist())
        all_spgs_admin = sorted(df_all_users["Nama_SPG"].dropna().unique().tolist())

        st.markdown("---")
        st.markdown("### 🏆 Leaderboard Team SPG (Berdasarkan Target Team)")

        filter_lb_team = st.multiselect(
            "Filter Team SPG (Leaderboard)",
            options=all_teams_admin,
            default=all_teams_admin,
            key="admin_lb_team",
        )

        df_lb_filtered = df_all_users.copy()
        if filter_lb_team:
            df_lb_filtered = df_lb_filtered[df_lb_filtered["Promotor"].isin(filter_lb_team)]
        df_lb_filtered = df_lb_filtered[
            ~df_lb_filtered["Promotor"].map(_is_excluded_evaluation_team)
        ]

        if not df_lb_filtered.empty:
            df_team_leaderboard = (
                df_lb_filtered.groupby(["Tanggal", "Periode_Minggu", "Promotor", "Kota_Kab", "Brand_Rokok"])
                .agg(Total_Omset_Team=("Jumlah_Bungkus", "sum"), Total_Konsumen_Beli=("Nama_Konsumen", "count"))
                .reset_index()
            )
            df_team_leaderboard["Brand_Rokok_Clean"] = df_team_leaderboard["Brand_Rokok"].apply(clean_brand_target_name)
            df_team_leaderboard = (
                df_team_leaderboard.groupby(["Tanggal", "Periode_Minggu", "Promotor", "Kota_Kab", "Brand_Rokok_Clean"])
                .agg(Total_Omset_Team=("Total_Omset_Team", "sum"), Total_Konsumen_Beli=("Total_Konsumen_Beli", "sum"))
                .reset_index()
                .rename(columns={"Brand_Rokok_Clean": "Brand_Rokok"})
            )
            df_team_leaderboard["Target_Team"] = df_team_leaderboard["Brand_Rokok"].apply(
                lambda brand: get_target_for_brand(brand, "target_team", 50)
            )
            df_team_leaderboard["Status_Target_Team"] = df_team_leaderboard.apply(
                lambda r: "Achieved" if r["Total_Omset_Team"] >= r["Target_Team"] else "Not Achieved",
                axis=1
            )

            cols_lb_order = ["Tanggal", "Periode_Minggu", "Promotor", "Kota_Kab", "Brand_Rokok", "Total_Omset_Team", "Total_Konsumen_Beli", "Target_Team", "Status_Target_Team"]
            df_team_leaderboard = df_team_leaderboard[[c for c in cols_lb_order if c in df_team_leaderboard.columns]]

            render_toggleable_dataframe(
                format_sales_table(
                    df_team_leaderboard.style.map(style_status_target, subset=["Status_Target_Team"])
                ),
                state_key="view_tbl_dash_team_leaderboard",
                title="Tabel Leaderboard Team SPG",
                width="stretch",
            )
        else:
            st.info("Tidak ada data untuk filter Leaderboard yang dipilih.")

        st.markdown("---")
        st.markdown("### 🚬 Jumlah Rokok Laku Per SPG dan Per Merk")

        col_rk_team, col_rk_spg = st.columns(2)
        with col_rk_team:
            filter_rk_team = st.multiselect("Filter Team (Rokok Laku)", options=all_teams_admin, default=all_teams_admin, key="admin_rk_team")
        with col_rk_spg:
            filter_rk_spg = st.multiselect("Filter Nama SPG (Rokok Laku)", options=all_spgs_admin, default=all_spgs_admin, key="admin_rk_spg")

        df_rk_filtered = df_all_users.copy()
        if filter_rk_team:
            df_rk_filtered = df_rk_filtered[df_rk_filtered["Promotor"].isin(filter_rk_team)]
        if filter_rk_spg:
            df_rk_filtered = df_rk_filtered[df_rk_filtered["Nama_SPG"].isin(filter_rk_spg)]

        if not df_rk_filtered.empty:
            df_rokok_summary = (
                df_rk_filtered.groupby(["Tanggal", "Periode_Minggu", "Promotor", "Nama_SPG", "Brand_Rokok"])
                .agg(Jumlah_Bungkus=("Jumlah_Bungkus", "sum"))
                .reset_index()
                .pivot_table(index=["Tanggal", "Periode_Minggu", "Promotor", "Nama_SPG"], columns="Brand_Rokok", values="Jumlah_Bungkus", fill_value=0)
                .reset_index()
            )
            numeric_sales_columns = [
                column
                for column in df_rokok_summary.columns
                if pd.api.types.is_numeric_dtype(df_rokok_summary[column])
            ]
            render_toggleable_dataframe(
                format_sales_table(df_rokok_summary, columns=numeric_sales_columns),
                state_key="view_tbl_dash_rokok_laku",
                title="Tabel Jumlah Rokok Laku Per SPG & Per Merk",
                width="stretch",
            )
        else:
            st.info("Tidak ada data untuk filter Rokok Laku yang dipilih.")
