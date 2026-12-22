
# ====================================================
# ADMIN: NAVIGASI SIDEBAR DAN PEMILIHAN HALAMAN
# ====================================================
# Source: pages/admin/sidebar.py
def _render_admin_sidebar_button(label: str, view: str, key: str) -> None:
    if st.button(
        label,
        key=key,
        width="stretch",
        type=(
            "primary"
            if st.session_state.get("admin_view", "Dashboard") == view
            else "secondary"
        ),
    ):
        _open_admin_view(view)


def render_admin_sidebar():
    with st.sidebar:
        st.markdown("### 🔐 Panel Admin & Supervisor")
        st.caption("Pusat kontrol data lapangan dan konfigurasi master.")

        if not st.session_state["admin_logged_in"]:
            with st.form("form_admin_login"):
                pass_input = st.text_input("Kata Sandi Admin", type="password", placeholder="••••••••")
                btn_pass = st.form_submit_button("Masuk Dashboard Admin", width="stretch")

                if btn_pass:
                    if verify_admin_password(pass_input):
                        st.session_state["admin_logged_in"] = True
                        st.session_state["admin_view"] = "Dashboard"
                        st.success("✅ Berhasil masuk sebagai Admin!")
                        st.rerun()
                    else:
                        st.error("❌ Password salah!")
        else:
            st.caption("🟢 Mode Admin aktif")
            view = st.session_state.get("admin_view", "Dashboard")
            nav_groups = [
                (
                    "📊 Monitoring",
                    {"Dashboard", "Hari_Ini", "Leaderboard_SPG", "Analitik", "Peta_Rute"},
                    [
                        ("🏠 Dashboard", "Dashboard", "admin_nav_dashboard"),
                        ("📅 Hari Ini", "Hari_Ini", "admin_nav_today"),
                        ("🏆 Leaderboard SPG", "Leaderboard_SPG", "admin_nav_leaderboard"),
                        ("📈 Market Attractiveness", "Analitik", "admin_nav_analytics"),
                        ("🗺️ Peta Rute & Poligon", "Peta_Rute", "admin_nav_map"),
                    ],
                ),
                (
                    "🧪 Evaluasi",
                    {
                        "Evaluasi_Personal",
                        "Evaluasi_Team",
                        "Evaluasi_Market",
                        "Evaluasi_Budget",
                    },
                    [
                        ("👤 Evaluasi Personal", "Evaluasi_Personal", "admin_nav_evaluation_personal"),
                        ("👥 Evaluasi Team", "Evaluasi_Team", "admin_nav_evaluation_team"),
                        ("📍 Evaluasi Market", "Evaluasi_Market", "admin_nav_evaluation_market"),
                        ("💰 Evaluasi Budget", "Evaluasi_Budget", "admin_nav_evaluation_budget"),
                    ],
                ),
                (
                    "🧾 Operasional",
                    {
                        "Master_Jadwal_Excel",
                        "Master_Laporan",
                        "Upload_Data",
                        "Cross_Check_Omset_SPG",
                        "Log_Perubahan_Jadwal",
                    },
                    [
                        ("📅 Jadwal & Shift", "Master_Jadwal_Excel", "admin_nav_schedule"),
                        ("🕘 Log Perubahan Jadwal", "Log_Perubahan_Jadwal", "admin_nav_schedule_audit"),
                        ("🧾 Laporan Masuk", "Master_Laporan", "admin_nav_records"),
                        ("📤 Upload Data", "Upload_Data", "admin_nav_upload_data"),
                        ("🔎 Cross-check Omset SPG", "Cross_Check_Omset_SPG", "admin_nav_spg_sales_crosscheck"),
                    ],
                ),
                (
                    "⚙️ Master Data",
                    {"Master_Akses", "Pengaturan_Geotag", "Master_Nama_Team", "Master_Team", "Master_SPG", "Master_Brand", "Master_Harga", "Master_Fee", "Master_Management_Fee", "Master_Plat", "Master_Lokasi"},
                    [
                        ("🔑 PIN & Hak Akses", "Master_Akses", "admin_nav_access"),
                        ("📍 Pengaturan Geotag", "Pengaturan_Geotag", "admin_nav_geotag"),
                        ("🏷️ Nama Team", "Master_Nama_Team", "admin_nav_team_names"),
                        ("👥 Team & Alokasi Brand", "Master_Team", "admin_nav_teams"),
                        ("👥 Nama SPG & Supervisi", "Master_SPG", "admin_nav_spgs"),
                        ("🚬 Merek Rokok & Target", "Master_Brand", "admin_nav_brands"),
                        ("💰 Harga Rokok", "Master_Harga", "admin_nav_prices"),
                        ("💸 Fee SPG & Supervisi", "Master_Fee", "admin_nav_fees"),
                        ("💼 Management Fee", "Master_Management_Fee", "admin_nav_management_fee"),
                        ("🚗 Plat Kendaraan", "Master_Plat", "admin_nav_vehicles"),
                        ("📍 Lokasi Warkop", "Master_Lokasi", "admin_nav_locations"),
                    ],
                ),
                (
                    "🧰 Data & Lanjutan",
                    {"Data_Backup", "Supabase_SQL"},
                    [
                        ("☁️ Backup & Unduh Data", "Data_Backup", "admin_nav_data_backup"),
                        ("🛠️ SQL Editor Supabase", "Supabase_SQL", "admin_nav_sql"),
                    ],
                ),
            ]
            for group_label, group_views, items in nav_groups:
                with st.expander(
                    group_label,
                    expanded=view in group_views,
                ):
                    for label, item_view, key in items:
                        _render_admin_sidebar_button(label, item_view, key)

            st.markdown("---")
            if st.button("🔒 Keluar Mode Admin", width="stretch"):
                st.session_state["admin_logged_in"] = False
                st.session_state["admin_view"] = "Dashboard"
                st.session_state["logged_in"] = False
                st.session_state["spg_authenticated_name"] = ""
                st.session_state["show_titik_lkk_spg"] = False
                st.session_state["login_mode"] = "SPG"
                del st.query_params["page"]
                st.rerun()
