

# ====================================================
# ENTRY POINT DAN ALUR UTAMA APLIKASI
# ====================================================
def run_app():
    try:
        _run_app_body()
    finally:
        # Juga berjalan saat st.rerun()/st.stop() setelah admin menyimpan.
        backup_if_files_changed()


def _run_app_body():
    # Terapkan tema dan jalankan pemulihan data saat aplikasi mulai.
    render_global_styles()
    _schedule_entry.recover_schedule_pair()
    restore_status = auto_restore_from_supabase_on_startup()
    try:
        _schedule_entry.freeze_past_schedule_details()
    except (OSError, TypeError, ValueError) as exc:
        st.warning(f"Detail jadwal lampau belum dapat dikunci: {exc}")
    if restore_status.get("status") == "error":
        st.warning(
            "Pemulihan data otomatis dari Supabase gagal. Data yang hanya tersimpan "
            "di penyimpanan sementara Streamlit dapat hilang setelah restart. "
            "Periksa konfigurasi/koneksi Supabase dan jalankan restore dari menu Backup & Restore."
            f"\n\nPenyebab: {restore_status.get('message') or 'tidak diketahui'}"
        )


    # ====================================================
    # INISIALISASI SESSION STATE
    # ====================================================

    if "logged_in" not in st.session_state:
        st.session_state["logged_in"] = False
    if "user_spg" not in st.session_state:
        st.session_state["user_spg"] = ""
    if "plat_mobil" not in st.session_state:
        st.session_state["plat_mobil"] = ""
    if "kota_kab" not in st.session_state:
        st.session_state["kota_kab"] = ""
    if "nama_supervisi_aktif" not in st.session_state:
        st.session_state["nama_supervisi_aktif"] = ""
    if "spg_terjadwal_list" not in st.session_state:
        st.session_state["spg_terjadwal_list"] = []
    if "sektor_terjadwal_login" not in st.session_state:
        st.session_state["sektor_terjadwal_login"] = ""
    if "spg_authenticated_name" not in st.session_state:
        st.session_state["spg_authenticated_name"] = ""
    if "show_titik_lkk_spg" not in st.session_state:
        st.session_state["show_titik_lkk_spg"] = False
    if "login_mode" not in st.session_state:
        st.session_state["login_mode"] = "SPG"
    if "admin_logged_in" not in st.session_state:
        st.session_state["admin_logged_in"] = False
    if "admin_view" not in st.session_state:
        st.session_state["admin_view"] = "Dashboard"
    if "draft_konsumen" not in st.session_state:
        st.session_state["draft_konsumen"] = ""
    if "draft_nohp" not in st.session_state:
        st.session_state["draft_nohp"] = ""
    if "draft_ig" not in st.session_state:
        st.session_state["draft_ig"] = ""
    if "draft_bungkus" not in st.session_state:
        st.session_state["draft_bungkus"] = 0
    if "draft_bumo" not in st.session_state:
        st.session_state["draft_bumo"] = ""
    if "draft_brand" not in st.session_state:
        st.session_state["draft_brand"] = ""
    if "draft_gender" not in st.session_state:
        st.session_state["draft_gender"] = "L"
    if "draft_range_umur" not in st.session_state:
        st.session_state["draft_range_umur"] = ""
    if "spg_form_nonce" not in st.session_state:
        st.session_state["spg_form_nonce"] = 0
    if "sup_kontak_nonce" not in st.session_state:
        st.session_state["sup_kontak_nonce"] = 0

    # ====================================================
    # AKSES TERPISAH HALAMAN ADMIN VIA QUERY PARAM (?page=admin)
    # ====================================================
    _qp_page = str(st.query_params.get("page", "")).strip().lower()
    _admin_portal_requested = (_qp_page == "admin")

    if not _admin_portal_requested:
        with st.sidebar:
            if st.button(
                "🔐 Masuk Panel Admin",
                key="open_admin_portal",
                width="stretch",
            ):
                st.query_params["page"] = "admin"
                st.rerun()

    if not _admin_portal_requested and st.session_state.get("admin_logged_in"):
        st.session_state["admin_logged_in"] = False

    # ====================================================
    # SIDEBAR ADMIN (HANYA TAMPIL SAAT ?page=admin AKTIF)
    # ====================================================
    if _admin_portal_requested and st.session_state["admin_logged_in"]:
        render_admin_sidebar()

    # ====================================================
    # HALAMAN ADMIN
    # ====================================================
    if _admin_portal_requested:
        if st.session_state["admin_logged_in"]:
            render_admin_page(st.session_state.get("admin_view", "Dashboard"))
        else:
            render_admin_login()
        st.stop()

    # ====================================================
    # HALAMAN LOGIN UTAMA (SPG, SUPERVISI & REKAPITULASI PENJUALAN)
    # ====================================================
    if not st.session_state["logged_in"]:
        st.markdown(
            """
            <div class="login-header">
                <div style="font-size: 2.2rem; margin-bottom: 4px;">📝</div>
                <span class="login-kicker">AYU AGENCY</span>
                <h1>APLIKASI LAPORAN &amp; MONITORING SPG</h1>
                <p>Pantau aktivitas lapangan, jadwal tim, dan laporan penjualan dalam satu ruang kerja.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        render_spg_of_the_month_banner()

        st.markdown('<div class="section-title">1️⃣ Pilih Peran Masuk</div>', unsafe_allow_html=True)
        col_btn_mode1, col_btn_mode2, col_btn_mode3 = st.columns(3)
        with col_btn_mode1:
            if st.button(
                "📝 Masuk sebagai SPG",
                width="stretch",
                type="primary" if st.session_state["login_mode"] == "SPG" else "secondary",
            ):
                st.session_state["login_mode"] = "SPG"
                st.session_state["spg_authenticated_name"] = ""
                st.session_state["show_titik_lkk_spg"] = False
                st.rerun()

        with col_btn_mode2:
            if st.button(
                "👀 Masuk sebagai Supervisi",
                width="stretch",
                type="primary" if st.session_state["login_mode"] == "Supervisi" else "secondary",
            ):
                st.session_state["login_mode"] = "Supervisi"
                st.session_state["spg_authenticated_name"] = ""
                st.rerun()

        with col_btn_mode3:
            if st.button(
                "📊 Rekapitulasi Penjualan",
                width="stretch",
                type="primary" if st.session_state["login_mode"] == "Rekapitulasi" else "secondary",
            ):
                st.session_state["login_mode"] = "Rekapitulasi"
                st.session_state["spg_authenticated_name"] = ""
                st.rerun()

        today_wib = (datetime.utcnow() + timedelta(hours=7)).date()
        list_team_login = _scheduled_team_choices(
            get_scheduled_slots_for_date(today_wib)
        )
        akses_cfg_login = load_master_akses()

        if st.session_state["login_mode"] == "Rekapitulasi":
            st.markdown('<div class="section-title">2️⃣ Pilih Tim &amp; Tanggal Rekapitulasi</div>', unsafe_allow_html=True)
            with st.container(border=True):
                today_wib_rek = (datetime.utcnow() + timedelta(hours=7)).date()
                c_rek1, c_rek2 = st.columns([0.65, 0.35])
                with c_rek2:
                    tgl_rekap_input = st.date_input(
                        "📅 Tanggal Laporan",
                        value=today_wib_rek,
                        key="selected_date_rekapitulasi",
                    )
                list_team_rekap = _scheduled_team_choices(
                    get_scheduled_slots_for_date(tgl_rekap_input)
                )
                if not list_team_rekap:
                    st.info(
                        "Tidak ada team yang terjadwal pada tanggal "
                        f"{tgl_rekap_input.strftime('%d-%m-%Y')}."
                    )
                    st.stop()
                if (
                    st.session_state.get("selected_team_rekapitulasi")
                    not in list_team_rekap
                ):
                    st.session_state["selected_team_rekapitulasi"] = (
                        list_team_rekap[0]
                    )
                with c_rek1:
                    pilihan_user_rek = st.selectbox(
                        "👤 Nama Team Operasional",
                        list_team_rekap,
                        key="selected_team_rekapitulasi",
                    )

            apply_team_theme_css(pilihan_user_rek)
            st.markdown("---")
            render_rekapitulasi_penjualan_report(
                team_name=pilihan_user_rek,
                target_date_str=tgl_rekap_input.strftime("%Y-%m-%d"),
                allow_edit_stok=False,
            )

            st.markdown(
                """
                <div class="footer-note">
                    © 2026 Tumarso Monitoring System
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.stop()

        if not list_team_login:
            st.info("Tidak ada team yang terjadwal untuk hari ini.")
            st.stop()

        if st.session_state.get("selected_team_login") not in list_team_login:
            st.session_state["selected_team_login"] = list_team_login[0]

        st.markdown('<div class="section-title">2️⃣ Pilih Tim, Identitas &amp; Verifikasi Jadwal</div>', unsafe_allow_html=True)
        with st.container(border=True):
            pilihan_user = st.selectbox(
                "👤 Nama Team Operasional",
                list_team_login,
                key="selected_team_login",
                on_change=reset_session_on_user_change,
            )

            schedule_ok, schedule_warning_msg, auto_detected_kota, auto_kecamatan_list, matched_schedule_rows = get_schedule_info_for_team(pilihan_user)

            selected_sektor_login = ""
            if schedule_ok and len(auto_kecamatan_list) > 1:
                selected_sektor_login = st.selectbox(
                    "📍 Pilih Sektor / Kecamatan Terjadwal Hari Ini",
                    options=auto_kecamatan_list,
                    key="login_select_sektor_team",
                )
            elif schedule_ok and len(auto_kecamatan_list) == 1:
                selected_sektor_login = auto_kecamatan_list[0]

            personnel_info = (
                get_scheduled_personnel_for_team(pilihan_user, today_wib, selected_kecamatan=selected_sektor_login)
                if schedule_ok
                else {"found": False, "supervisi": [], "spg_1": [], "spg_2": [], "spg_all": [], "vehicles": [], "records": []}
            )

            if schedule_ok and personnel_info.get("records"):
                auto_detected_kota = personnel_info["records"][0].get("kota") or auto_detected_kota

            scheduled_vehicles = personnel_info.get("vehicles", []) if personnel_info.get("found") else []
            if schedule_ok and not scheduled_vehicles:
                scheduled_vehicles = get_scheduled_vehicles(matched_schedule_rows, today_wib)

            spv_names = personnel_info.get("supervisi", [])
            spg1_names = personnel_info.get("spg_1", [])
            spg2_names = personnel_info.get("spg_2", [])
            spg_all_names = personnel_info.get("spg_all", [])

            spg_login_selected = ""
            pin_login_input = ""

            if not schedule_ok:
                st.error("⚠️ **Tidak Ada Jadwal Team Tersebut Untuk Hari Ini**")
            else:
                spv_label = ", ".join(spv_names) if spv_names else "Belum diatur di jadwal"
                spg1_label = ", ".join(spg1_names) if spg1_names else "-"
                spg2_label = ", ".join(spg2_names) if spg2_names else "-"
                sektor_tampil = selected_sektor_login or (", ".join(auto_kecamatan_list) if auto_kecamatan_list else "-")
                st.success(
                    f"✅ **Jadwal Aktif Ditemukan**\n\n"
                    f"- **Wilayah / Sektor:** {auto_detected_kota} — **{sektor_tampil}**\n"
                    f"- **Supervisi:** **{spv_label}**\n"
                    f"- **SPG 1:** **{spg1_label}** | **SPG 2:** **{spg2_label}**"
                )
                if st.session_state["login_mode"] == "Supervisi":
                    if len(scheduled_vehicles) == 1:
                        st.info(f"🚗 Plat Kendaraan Terjadwal: **{scheduled_vehicles[0]}**")
                    elif not scheduled_vehicles:
                        st.warning("Plat kendaraan belum diatur pada jadwal team hari ini.")
                    else:
                        st.error(f"Terdapat lebih dari satu plat kendaraan ({', '.join(scheduled_vehicles)}). Samakan plat pada jadwal.")

                    pin_login_input = st.text_input(
                        f"🔐 PIN Supervisi ({spv_label})",
                        type="password",
                        placeholder="Masukkan PIN Supervisi",
                        key="login_pin_supervisi",
                    )
                else:
                    opsi_spg_login = spg_all_names if spg_all_names else load_master_spgs()
                    if opsi_spg_login:
                        spg_login_selected = st.selectbox(
                            "👩‍💼 Pilih Identitas Nama SPG Anda (Terkunci Selama Sesi)",
                            options=opsi_spg_login,
                            key="login_select_spg_identity",
                        )
                    if akses_cfg_login.get("require_spg_pin", False):
                        pin_login_input = st.text_input(
                            f"🔐 PIN SPG ({spg_login_selected or 'SPG'})",
                            type="password",
                            placeholder="Masukkan PIN SPG",
                            key="login_pin_spg",
                        )

            st.markdown("")
            btn_login = st.button(f"🚀 Lanjut Masuk ({st.session_state['login_mode']})", type="primary", width="stretch")

            if btn_login:
                if not schedule_ok:
                    st.error("❌ Akses ditolak: Tidak Ada Jadwal Team Tersebut Untuk Hari Ini.")
                elif st.session_state["login_mode"] == "Supervisi" and len(scheduled_vehicles) != 1:
                    st.error("❌ Akses Supervisi ditolak: plat kendaraan pada jadwal belum tersedia atau tidak konsisten.")
                elif st.session_state["login_mode"] == "Supervisi" and not verify_user_pin(
                    "Supervisi", spv_names[0] if spv_names else pilihan_user, pin_login_input, akses_cfg_login
                ):
                    st.error("❌ PIN Supervisi salah! Masukkan PIN yang sesuai agar data Supervisi tidak tertukar.")
                elif (
                    st.session_state["login_mode"] == "SPG"
                    and akses_cfg_login.get("require_spg_pin", False)
                    and not verify_user_pin("SPG", spg_login_selected, pin_login_input, akses_cfg_login)
                ):
                    st.error("❌ PIN SPG salah! Masukkan PIN SPG yang sesuai.")
                else:
                    st.session_state["logged_in"] = True
                    st.session_state["user_spg"] = pilihan_user
                    st.session_state["plat_mobil"] = scheduled_vehicles[0] if len(scheduled_vehicles) == 1 else "-"
                    st.session_state["kota_kab"] = auto_detected_kota
                    st.session_state["nama_supervisi_aktif"] = spv_names[0] if spv_names else ""
                    st.session_state["spg_terjadwal_list"] = spg_all_names
                    st.session_state["sektor_terjadwal_login"] = selected_sektor_login
                    st.session_state["spg_authenticated_name"] = spg_login_selected
                    st.session_state["show_titik_lkk_spg"] = False
                    st.rerun()

        st.markdown(
            """
            <div class="footer-note">
                © 2026 Tumarso Monitoring System
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.stop()

    # ====================================================
    # APLIKASI UTAMA SETELAH LOGIN (TEMA DINAMIS PER TEAM)
    # ====================================================
    apply_team_theme_css(st.session_state["user_spg"])

    # ====================================================
    # GPS, GEOFENCING, DAN KONTEKS JADWAL PENGGUNA
    # ====================================================
    daftar_kecamatan = get_geo_districts(st.session_state["kota_kab"]) or ["Kecamatan Default"]
    schedule_ok, _, _, daftar_kecamatan_terjadwal, _ = get_schedule_info_for_team(
        st.session_state["user_spg"]
    )
    from streamlit_js_eval import get_geolocation

    loc = get_geolocation()
    geotag_mode = load_geo_tag_mode()
    coords = loc.get("coords") if isinstance(loc, dict) else None
    gps_available = isinstance(coords, dict)
    city_geofence_result = None
    user_lat = None
    user_lon = None
    akurasi_meter = 0.0

    if gps_available:
        try:
            user_lat = float(coords["latitude"])
            user_lon = float(coords["longitude"])
            akurasi_meter = round(float(coords.get("accuracy", 0)), 1)
            if (
                not math.isfinite(user_lat)
                or not math.isfinite(user_lon)
                or not -90 <= user_lat <= 90
                or not -180 <= user_lon <= 180
            ):
                raise ValueError("GPS coordinates are outside valid ranges")
        except (KeyError, TypeError, ValueError):
            gps_available = False
            user_lat = None
            user_lon = None

    if gps_available:
        from shapely.geometry import Point

        point_user = Point(user_lon, user_lat)
        city_geofence_result = is_point_within_city(
            st.session_state["kota_kab"], point_user
        )

    is_inside_geofence = city_geofence_result is True
    can_submit_sale = can_submit_spg_sale(
        geotag_mode, gps_available, is_inside_geofence
    )

    # --- JADWAL & TITIK KUNJUNGAN TERKUNCI ---
    if not schedule_ok:
        daftar_kecamatan_terjadwal = daftar_kecamatan if daftar_kecamatan else ["Kecamatan Umum"]
    else:
        daftar_kecamatan_terjadwal = sorted(set(daftar_kecamatan_terjadwal))

    df_sup_today_all = load_supervisi_database()
    locked_point_today = get_active_locked_lkk_point_today(
        team_name=st.session_state["user_spg"],
        fallback_kota=st.session_state.get("kota_kab", ""),
    )
    latest_sup_contact = get_latest_supervisi_point_today(
        team_name=st.session_state["user_spg"],
        fallback_kota=st.session_state.get("kota_kab", ""),
        df_sup=df_sup_today_all,
    )

    df_master_excel = load_master_lokasi_excel()
    col_kec_excel = next(
        (c for c in df_master_excel.columns if "kec" in c.lower() or "wilayah" in c.lower()),
        None,
    ) if not df_master_excel.empty else None
    col_warkop_excel = next(
        (c for c in df_master_excel.columns if "warkop" in c.lower() or "lkk" in c.lower() or "nama" in c.lower()),
        None,
    ) if not df_master_excel.empty else None
    col_alamat_excel = next(
        (c for c in df_master_excel.columns if "alamat" in c.lower() or "address" in c.lower()),
        None,
    ) if not df_master_excel.empty else None

    # ====================================================
    # MODE SUPERVISI (2 MENU SAVE: SAVE TITIK LKK & SAVE JUMLAH KONTAK)
    # ====================================================
    if st.session_state["login_mode"] == "Supervisi":
        today_str_sup_hdr = (datetime.utcnow() + timedelta(hours=7)).strftime("%Y-%m-%d")
        saved_contact_pairs_today = get_saved_contact_warkops_on_date(
            team_name=st.session_state["user_spg"],
            target_date_str=today_str_sup_hdr,
            df_sup=df_sup_today_all,
        )
        saved_contact_warkops_names = {w_n for _, w_n in saved_contact_pairs_today}

        week_visit_counts = get_visit_count_warkop_in_week(
            target_date=(datetime.utcnow() + timedelta(hours=7)).date(),
            df_sup=df_sup_today_all,
        )
        kota_cf_sup = str(st.session_state.get("kota_kab", "")).strip().casefold()

        # Jika titik yang sedang di-lock sudah disimpan kontaknya hari ini, lepas lock-nya agar tidak mengunci warkop yang sudah selesai
        if locked_point_today:
            lp_kc = str(locked_point_today.get("kecamatan", "") or "").strip().casefold()
            lp_w = str(locked_point_today.get("warkop", "") or "").strip().casefold()
            if (lp_kc, lp_w) in saved_contact_pairs_today or lp_w in saved_contact_warkops_names:
                clear_locked_lkk_point(st.session_state["user_spg"])
                locked_point_today = None

        col_banner, col_logout = st.columns([0.8, 0.2])
        with col_banner:
            spv_aktif = st.session_state.get("nama_supervisi_aktif", "").strip()
            st.markdown(
                f"""
                <div class="user-banner">
                    <div class="user-banner-title">
                        <span>👤 {st.session_state['user_spg']}</span>
                        <span class="badge-mode">👀 Supervisi</span>
                    </div>
                    <div class="user-banner-sub">
                        🚗 Plat: <b>{st.session_state['plat_mobil']}</b> &nbsp;•&nbsp; 🏙️ Wilayah: <b>{st.session_state['kota_kab']}</b> &nbsp;•&nbsp; 🧑‍💼 SPV: <b>{spv_aktif or '-'}</b>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with col_logout:
            st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)
            if st.button("🚪 Keluar", width="stretch"):
                st.session_state["logged_in"] = False
                st.session_state["spg_authenticated_name"] = ""
                st.rerun()

        if not gps_available:
            st.warning("⚠️ **Info GPS:** Lokasi belum tersedia dari perangkat ini.")
        elif city_geofence_result is None:
            st.warning("⚠️ **Info GPS:** Batas poligon wilayah tidak dapat diverifikasi.")
        elif is_inside_geofence:
            st.success(
                f"📍 **GPS Aktif:** `{user_lat:.6f}`, `{user_lon:.6f}` (±{akurasi_meter}m) — **{st.session_state['kota_kab']}**"
            )
        else:
            st.warning(
                f"⚠️ **Info GPS:** Posisi Anda terdeteksi di luar poligon zona "
                f"{st.session_state['kota_kab']} (Lat: `{user_lat:.6f}`, Lon: `{user_lon:.6f}`)."
            )

        # Pilih atau kunci titik LKK, termasuk verifikasi koordinat dan duplikasi.
        st.markdown('<div class="section-title">📍 Titik Kunjungan Lapangan</div>', unsafe_allow_html=True)
        # Tempat tombol peta; diisi setelah kecamatan tujuan dipilih.
        map_slot = st.container()
        with st.container(border=True):
            col_sync_1, col_sync_2 = st.columns([0.78, 0.22])
            status_map_sup = load_warkop_visit_status_map()
            with col_sync_1:
                if locked_point_today:
                    st_lock = locked_point_today.get("status_kunjungan", VISIT_STATUS_WAJIB)
                    st.success(
                        f"🔒 **Titik LKK Terkunci Hari Ini:** **{locked_point_today['warkop']}** "
                        f"({locked_point_today['kecamatan']}) • **{st_lock}** • SPG sudah diizinkan menginput di titik ini."
                    )
                else:
                    st.warning(
                        "⚠️ **Titik LKK Belum Di-Save / Di-Lock.** Pilih Kecamatan & Warkop/LKK di bawah, "
                        "lalu klik **🔒 Save Titik LKK** agar SPG dapat mulai menginput."
                    )
            with col_sync_2:
                st.markdown("<div style='height: 18px;'></div>", unsafe_allow_html=True)
                if st.button("🔄 Refresh", key="btn_refresh_sup_points", width="stretch"):
                    st.rerun()

            default_kec_idx = 0
            if locked_point_today and locked_point_today.get("kecamatan") in daftar_kecamatan_terjadwal:
                default_kec_idx = daftar_kecamatan_terjadwal.index(locked_point_today["kecamatan"])

            kecamatan_pilihan = st.selectbox(
                f"Kecamatan Tujuan ({st.session_state['kota_kab']})",
                options=daftar_kecamatan_terjadwal,
                index=default_kec_idx,
                help="Kecamatan difilter otomatis sesuai penugasan jadwal hari ini yang dikelola di menu admin.",
            )

            filter_kategori_w = st.radio(
                "Filter Kategori Warkop",
                options=["Semua", VISIT_STATUS_WAJIB, VISIT_STATUS_TIDAK_WAJIB],
                horizontal=True,
                key="sup_filter_kategori_warkop",
            )

            filtered_warkop_list = []
            if not df_master_excel.empty and col_kec_excel and col_warkop_excel:
                mask = (
                    df_master_excel[col_kec_excel].astype(str).map(_normalize_district_key)
                    == _normalize_district_key(kecamatan_pilihan)
                )
                filtered_df_warkop = df_master_excel[mask]
                if filtered_df_warkop.empty:
                    filtered_df_warkop = df_master_excel.copy()
                raw_wrk_names = filtered_df_warkop[col_warkop_excel].dropna().astype(str).str.strip().tolist()
                seen_w = set()
                kc_cf = str(kecamatan_pilihan).strip().casefold()
                for w_item in raw_wrk_names:
                    w_cf = w_item.casefold()
                    if not w_item or w_cf in seen_w:
                        continue
                    seen_w.add(w_cf)
                    # Hilangkan warkop yang sudah disimpan datanya lewat Save Jumlah Kontak Konsumen hari ini
                    if (kc_cf, w_cf) in saved_contact_pairs_today or w_cf in saved_contact_warkops_names:
                        continue
                    # Hilangkan warkop yang sudah mencapai batas kunjungan mingguan
                    if week_visit_counts.get((kota_cf_sup, kc_cf, w_cf), 0) >= MAX_KUNJUNGAN_LKK_PER_MINGGU:
                        continue
                    st_item = get_warkop_visit_status(st.session_state["kota_kab"], kecamatan_pilihan, w_item, status_map_sup)
                    if filter_kategori_w != "Semua" and st_item != filter_kategori_w:
                        continue
                    filtered_warkop_list.append(w_item)

            # Inisialisasi awal: variabel ini dipakai setelah cabang if/else
            # (mis. render_address_box) sehingga harus selalu terdefinisi.
            is_manual_lkk = False
            manual_lkk_nama = ""
            manual_lkk_alamat = ""
            manual_lkk_status = VISIT_STATUS_WAJIB
            similar_lkk_matches = []
            nearby_lkk_matches = []
            exact_lkk_duplicate = None
            manual_lkk_polygon_result = None
            nama_warkop_efektif = ""

            if not filtered_warkop_list:
                st.info(
                    f"ℹ️ Semua warkop pada kategori **{filter_kategori_w}** di **{kecamatan_pilihan}** "
                    "sudah disimpan kontaknya hari ini, sudah mencapai batas "
                    f"{MAX_KUNJUNGAN_LKK_PER_MINGGU}x kunjungan minggu ini, atau belum ada titik tersisa. "
                    "Ubah filter kategori, atau pilih **Tambah LKK baru** di bawah."
                )


            default_w_idx = 0
            if locked_point_today and locked_point_today.get("warkop") in filtered_warkop_list:
                default_w_idx = filtered_warkop_list.index(locked_point_today["warkop"])

            opsi_warkop_dengan_manual = filtered_warkop_list + [MANUAL_LKK_SENTINEL] 
            nama_warkop_manual = st.selectbox(
                f"Warkop / LKK di {kecamatan_pilihan}",
                options=opsi_warkop_dengan_manual,
                index=default_w_idx,
                format_func=lambda w_name: (
                    MANUAL_LKK_SENTINEL
                    if w_name == MANUAL_LKK_SENTINEL
                    else f"[{'WAJIB' if get_warkop_visit_status(st.session_state['kota_kab'], kecamatan_pilihan, w_name, status_map_sup) == VISIT_STATUS_WAJIB else 'OPSI'}] {w_name}"
                ),
                help="Pilih warkop yang ada, atau tambah LKK baru jika belum terdaftar.",
            )


            with map_slot:
                render_lkk_scheduled_map(
                    st.session_state.get("kota_kab", ""), kecamatan_pilihan,
                    df_master_excel, status_map_sup, user_lat if gps_available else None,
                    user_lon if gps_available else None)

            is_manual_lkk = (nama_warkop_manual == MANUAL_LKK_SENTINEL)
            manual_lkk_nama = ""
            manual_lkk_alamat = ""
            manual_lkk_status = VISIT_STATUS_WAJIB
            similar_lkk_matches = []
            nearby_lkk_matches = []
            exact_lkk_duplicate = None
            manual_lkk_polygon_result = None

            if is_manual_lkk:
                st.markdown("##### ➕ Input LKK Baru")
                st.caption(
                    f"LKK baru akan ditambahkan ke Master Warkop pada kecamatan "
                    f"**{kecamatan_pilihan}** ({st.session_state['kota_kab']}). "
                    "Nama/alamat akan dicek dari master; GPS harus berada dalam poligon "
                    "kecamatan. Titik dalam radius "
                    f"{LKK_DUPLICATE_DISTANCE_WARNING_METERS} m dari master meminta konfirmasi."
                )
                manual_lkk_nama = st.text_input(
                    "Nama Warkop / LKK Baru",
                    placeholder="Contoh: Warkop Barokah Jaya",
                    key="sup_manual_lkk_nama", max_chars=80,
                ).strip()
                manual_lkk_alamat = st.text_input(
                    "Alamat Warkop / LKK Baru",
                    placeholder="Contoh: Jl. Ngagel Tirto No. 10",
                    key="sup_manual_lkk_alamat", max_chars=150,
                ).strip()
                manual_lkk_status = st.radio(
                    "Status Kunjungan LKK Baru",
                    options=VISIT_STATUS_OPTIONS,
                    index=0,
                    horizontal=True,
                    key="sup_manual_lkk_status",
                )
                if gps_available:
                    st.caption(
                        "Koordinat GPS saat ini: "
                        f"{user_lat:.6f}, {user_lon:.6f} "
                        f"(akurasi ±{akurasi_meter:.1f} m)."
                    )
                    manual_lkk_polygon_result = is_point_within_kecamatan(
                        str(kecamatan_pilihan),
                        user_lat,
                        user_lon,
                    )
                    if manual_lkk_polygon_result is True:
                        st.success(
                            f"✅ Koordinat berada di dalam poligon {kecamatan_pilihan}."
                        )
                    elif manual_lkk_polygon_result is False:
                        st.error(
                            f"❌ Koordinat GPS berada di luar poligon {kecamatan_pilihan}. "
                            "LKK baru tidak dapat disimpan untuk sektor ini."
                        )
                    else:
                        st.error(
                            f"❌ Poligon {kecamatan_pilihan} tidak tersedia untuk verifikasi. "
                            "LKK baru tidak dapat disimpan."
                        )
                else:
                    st.warning(
                        "Aktifkan izin lokasi/GPS pada browser dan tunggu "
                        "sampai lokasi tersedia sebelum menyimpan LKK baru."
                    )
                if manual_lkk_nama:
                    exact_lkk_duplicate = find_exact_lkk_master_duplicate(
                        df_master_excel,
                        st.session_state["kota_kab"],
                        str(kecamatan_pilihan),
                        manual_lkk_nama,
                        manual_lkk_alamat,
                    )
                    similar_lkk_matches = find_similar_lkk_master_names(
                        df_master_excel,
                        manual_lkk_nama,
                        st.session_state["kota_kab"],
                        str(kecamatan_pilihan),
                    )
                    if gps_available:
                        nearby_lkk_matches = find_nearby_lkk_master_points(
                            df_master_excel,
                            user_lat,
                            user_lon,
                        )
                if exact_lkk_duplicate:
                    st.error(
                        f"❌ **{exact_lkk_duplicate[0]}** dengan alamat yang sama sudah "
                        "terdaftar pada master untuk kecamatan ini. Gunakan titik yang "
                        "sudah terdaftar, jangan tambahkan ulang."
                    )
                if similar_lkk_matches:
                    matched_names = ", ".join(
                        f"**{name}** ({similarity:.0%})"
                        for name, similarity in similar_lkk_matches[:5]
                    )
                    st.warning(
                        f"Nama **{manual_lkk_nama}** sama atau mirip dengan nama di master "
                        f"untuk kecamatan ini: {matched_names}. Simpan hanya jika titik ini "
                        "memang lokasi yang berbeda."
                    )
                if nearby_lkk_matches:
                    nearby_names = "; ".join(
                        f"**{name}** ({distance:.0f} m"
                        + (f", {address}" if address else "")
                        + ")"
                        for name, address, distance in nearby_lkk_matches[:5]
                    )
                    st.warning(
                        "Koordinat GPS berjarak kurang dari "
                        f"{LKK_DUPLICATE_DISTANCE_WARNING_METERS} m dari titik master: "
                        f"{nearby_names}. Pastikan lokasi ini bukan warkop/LKK yang sama "
                        "sebelum melanjutkan."
                    )
                if st.button("📨 Ajukan Penambahan LKK/Warkop Baru", key="btn_ajukan_lkk_baru",
                             width="stretch"):
                    if not manual_lkk_nama or not manual_lkk_alamat:
                        st.error("Nama dan alamat wajib diisi.")
                    elif not gps_available or manual_lkk_polygon_result is not True:
                        st.error("GPS harus aktif dan berada di dalam poligon kecamatan.")
                    elif not akurasi_meter or akurasi_meter > 100:
                        st.error("Akurasi GPS harus 100 m atau lebih baik. Coba di area terbuka.")
                    elif exact_lkk_duplicate:
                        st.error("Titik ini sudah ada di master.")
                    else:
                        try:
                            _lkk_save_pending(
                                st.session_state["kota_kab"], kecamatan_pilihan, manual_lkk_nama,
                                st.session_state["user_spg"],
                                st.session_state.get("nama_supervisi_aktif", ""),
                                user_lat, user_lon, akurasi_meter,
                                alamat=manual_lkk_alamat, status_kunjungan=manual_lkk_status)
                        except Exception as exc:
                            st.error(str(exc))
                        else:
                            st.success("✅ Pengajuan terkirim ke Admin, menunggu pengecekan.")
            else:
                status_warkop_terpilih = get_warkop_visit_status(
                    st.session_state["kota_kab"], kecamatan_pilihan, nama_warkop_manual, status_map_sup
                )
                alamat_warkop_terpilih = "-"
                if not df_master_excel.empty and col_warkop_excel and col_alamat_excel:
                    match_row = df_master_excel[
                        df_master_excel[col_warkop_excel].astype(str).str.strip() == str(nama_warkop_manual).strip()
                    ]
                    if not match_row.empty:
                        alamat_warkop_terpilih = str(match_row.iloc[0][col_alamat_excel])

            if is_manual_lkk:
                status_warkop_terpilih = manual_lkk_status
                alamat_warkop_terpilih = manual_lkk_alamat or "-"
                nama_warkop_efektif = manual_lkk_nama
            else:
                nama_warkop_efektif = nama_warkop_manual

            _sisa_kuota = MAX_KUNJUNGAN_LKK_PER_MINGGU - week_visit_counts.get(
                (
                    kota_cf_sup,
                    str(kecamatan_pilihan).strip().casefold(),
                    str(nama_warkop_efektif).strip().casefold(),
                ),
                0,
            )
            st.caption(
                f"ℹ️ Sisa kuota kunjungan minggu ini untuk titik ini: **{max(_sisa_kuota, 0)}x** "
                f"(batas {MAX_KUNJUNGAN_LKK_PER_MINGGU}x per minggu, lintas semua supervisi)."
            )

            confirmation_state_key = "pending_lkk_duplicate_confirmation"
            similarity_signature = None
            duplicate_warning_present = bool(
                similar_lkk_matches or nearby_lkk_matches
            )
            if duplicate_warning_present:
                similarity_signature = _build_lkk_duplicate_confirmation_signature(
                    st.session_state["kota_kab"],
                    str(kecamatan_pilihan),
                    manual_lkk_nama,
                    manual_lkk_alamat,
                    similar_lkk_matches,
                    nearby_lkk_matches,
                )
            pending_similarity_signature = st.session_state.get(
                confirmation_state_key
            )
            if pending_similarity_signature and (
                pending_similarity_signature != similarity_signature
            ):
                st.session_state.pop(confirmation_state_key, None)
                pending_similarity_signature = None
            confirmation_pending = (
                duplicate_warning_present
                and pending_similarity_signature == similarity_signature
            )

            if confirmation_pending:
                st.warning(
                    "Ada indikasi nama mirip atau koordinat berdekatan dengan titik master. "
                    "Pastikan lokasi ini memang berbeda sebelum melanjutkan."
                )
                confirm_col, cancel_col = st.columns(2)
                with confirm_col:
                    save_requested = st.button(
                        "✅ Ya, tetap tambahkan",
                        type="primary",
                        width="stretch",
                        key="btn_confirm_similar_lkk",
                    )
                with cancel_col:
                    cancel_confirmation = st.button(
                        "Batal",
                        width="stretch",
                        key="btn_cancel_similar_lkk",
                    )
                if cancel_confirmation:
                    st.session_state.pop(confirmation_state_key, None)
                    st.rerun()
            else:
                save_requested = st.button(
                    "🔒 Save Titik LKK (Buka Akses Input SPG)",
                    type="primary",
                    width="stretch",
                    key="btn_save_lock_lkk",
                )

            if save_requested:
                if nama_warkop_manual == MANUAL_LKK_SENTINEL and not manual_lkk_nama:
                    st.error("❌ Nama LKK baru wajib diisi sebelum Save.")
                elif is_manual_lkk and not gps_available:
                    st.error(
                        "❌ Titik LKK baru belum disimpan karena lokasi GPS tidak tersedia. "
                        "Izinkan akses lokasi lalu coba lagi."
                    )
                elif is_manual_lkk and manual_lkk_polygon_result is not True:
                    st.error(
                        "❌ LKK baru hanya dapat disimpan jika koordinat GPS terverifikasi "
                        f"di dalam poligon {kecamatan_pilihan}."
                    )
                elif is_manual_lkk and exact_lkk_duplicate:
                    st.error(
                        "❌ LKK dengan nama dan alamat tersebut sudah terdaftar. "
                        "Pilih titik master yang ada, jangan menambahkannya ulang."
                    )
                elif duplicate_warning_present and not confirmation_pending:
                    st.session_state[confirmation_state_key] = similarity_signature
                    st.rerun()
                else:
                    st.session_state.pop(confirmation_state_key, None)
                    lock_key = (
                        str(st.session_state.get("kota_kab", "")).strip().casefold(),
                        str(kecamatan_pilihan).strip().casefold(),
                        str(nama_warkop_efektif).strip().casefold(),
                    )
                    # Baca ulang CSV tepat sebelum save untuk memperkecil race condition antar-sesi
                    fresh_counts = get_visit_count_warkop_in_week(
                        target_date=(datetime.utcnow() + timedelta(hours=7)).date(),
                    )
                    if fresh_counts.get(lock_key, 0) >= MAX_KUNJUNGAN_LKK_PER_MINGGU:
                        st.error(
                            f"❌ Warkop **{str(nama_warkop_efektif).strip()}** sudah dikunjungi "
                            f"**{MAX_KUNJUNGAN_LKK_PER_MINGGU}x** pada minggu ini. "
                            "Pilih titik LKK lain atau tunggu minggu berikutnya."
                        )
                    else:
                        # LKK manual tidak boleh langsung mengubah master Excel.
                        # Integrasi Supabase PENDING wajib selesai sebelum alur ini diaktifkan.
                        if is_manual_lkk:
                            try:
                                _lkk_pending_id = _lkk_save_pending(
                                    st.session_state["kota_kab"], kecamatan_pilihan,
                                    manual_lkk_nama, st.session_state["user_spg"],
                                    st.session_state.get("nama_supervisi_aktif", ""),
                                    user_lat, user_lon, akurasi_meter,
                                    alamat=manual_lkk_alamat, status_kunjungan=manual_lkk_status)
                            except Exception as _lkk_exc:
                                st.error(str(_lkk_exc))
                                st.stop()
                        saved_lock = save_locked_lkk_point(
                            team_name=st.session_state["user_spg"],
                            point_info={
                                "kota": st.session_state["kota_kab"],
                                "lkk_id": _lkk_pending_id if is_manual_lkk else None,
                                "kecamatan": str(kecamatan_pilihan).strip(),
                                "warkop": str(nama_warkop_efektif).strip(),
                                "alamat": alamat_warkop_terpilih,
                                "status_kunjungan": status_warkop_terpilih,
                                "nama_supervisi": st.session_state.get(
                                    "nama_supervisi_aktif", ""
                                ),
                                "latitude": user_lat if gps_available else None,
                                "longitude": user_lon if gps_available else None,
                                "akurasi_meter": (
                                    akurasi_meter if gps_available else None
                                ),
                            },
                        )
                        if saved_lock:
                            # Verifikasi baca-ulang: pastikan lock benar-benar terbaca,
                            # supaya kegagalan tidak diam-diam (banner kembali "Belum Di-Save").
                            _verify_lock = get_active_locked_lkk_point_today(
                                team_name=st.session_state["user_spg"],
                                fallback_kota=st.session_state.get("kota_kab", ""),
                            )
                            if _verify_lock is None:
                                _lock_file_abs = os.path.abspath(LOCKED_LKK_POINT_FILE)
                                _raw_lock = load_locked_lkk_points()
                                _team_key = str(st.session_state["user_spg"]).strip().casefold()
                                _entry = _raw_lock.get(_team_key)
                                st.error(
                                    "❌ Titik tersimpan ke file tetapi tidak terbaca kembali sebagai lock aktif. "
                                    "Kirim detail ini ke developer:"
                                )
                                st.code(
                                    f"file        : {_lock_file_abs} (ada={os.path.exists(_lock_file_abs)})\n"
                                    f"kunci tim   : {_team_key!r}\n"
                                    f"kunci di file: {[k for k in _raw_lock.keys() if k != LOCKED_LKK_HISTORY_KEY]}\n"
                                    f"entri tim   : {_entry}\n"
                                    f"tanggal WIB : {(datetime.utcnow() + timedelta(hours=7)).strftime('%Y-%m-%d')}\n"
                                    f"kota sesi   : {st.session_state.get('kota_kab', '')!r}",
                                    language="text",
                                )
                                st.stop()
                            if is_manual_lkk:
                                st.success(
                                    f"✅ LKK baru **{manual_lkk_nama}** ({kecamatan_pilihan}) "
                                    f"berhasil disimpan sementara (PENDING) & di-lock untuk SPG. Master tidak berubah."
                                )
                            else:
                                st.success(
                                    f"✅ Titik LKK **{str(nama_warkop_manual).strip()}** "
                                    f"({kecamatan_pilihan} • **{status_warkop_terpilih}**) "
                                    "berhasil di-save & di-lock!"
                                )
                            st.rerun()

            render_address_box(
                kecamatan_pilihan,
                nama_warkop_efektif if not is_manual_lkk or manual_lkk_nama else "(LKK baru — isi nama di atas)",
                status_warkop_terpilih,
                alamat_warkop_terpilih,
                "(Tidak ada warkop tersisa / belum dipilih)",
            )
            # Navigasi memakai koordinat MASTER LKK, bukan GPS perangkat saat ini.
            # Jika titik master ambigu/tidak valid, jangan arahkan ke lokasi perkiraan.
            if is_manual_lkk:
                map_lat = user_lat if gps_available and manual_lkk_nama else None
                map_lon = user_lon if gps_available and manual_lkk_nama else None
                map_name = manual_lkk_nama
            else:
                map_name = str(nama_warkop_efektif or "").strip()
                map_lat = map_lon = None
                if map_name and not df_master_excel.empty:
                    matches = df_master_excel.loc[
                        df_master_excel["Nama Warkop / LKK"].astype(str).str.strip().str.casefold().eq(map_name.casefold())
                        & df_master_excel["Kecamatan"].astype(str).str.strip().str.casefold().eq(str(kecamatan_pilihan).strip().casefold())
                    ]
                    if "Kota" in matches.columns:
                        matches = matches.loc[
                            matches["Kota"].astype(str).str.strip().str.casefold().eq(
                                str(st.session_state.get("kota_kab", "")).strip().casefold()
                            )
                        ]
                    if len(matches) == 1:
                        master_row = matches.iloc[0]
                        map_lat = _normalize_map_coordinate(master_row.get("Latitude"), "latitude")
                        map_lon = _normalize_map_coordinate(master_row.get("Longitude"), "longitude")
            if (map_name and map_lat is not None and map_lon is not None
                    and math.isfinite(map_lat) and math.isfinite(map_lon)
                    and (map_lat != 0 or map_lon != 0)):
                maps_url = (
                    "https://www.google.com/maps/search/?api=1&query="
                    f"{map_lat:.6f},{map_lon:.6f}"
                )
                directions_url = (
                    "https://www.google.com/maps/dir/?api=1&destination="
                    f"{map_lat:.6f},{map_lon:.6f}&travelmode=driving"
                )
                maps_col, directions_col = st.columns(2)
                with maps_col:
                    st.link_button(
                        "📍 Lihat Lokasi",
                        url=maps_url,
                        key="supervisi_buka_master_lkk_google_maps",
                        use_container_width=True,
                    )
                with directions_col:
                    st.link_button(
                        "🧭 Petunjuk Arah",
                        url=directions_url,
                        key="supervisi_petunjuk_arah_master_lkk_google_maps",
                        use_container_width=True,
                    )
            elif map_name:
                st.caption("Koordinat master Warkop/LKK belum tersedia atau ambigu; tautan Maps tidak ditampilkan.")
            if map_name and not is_manual_lkk:
                render_lkk_mismatch_report(
                    st.session_state.get("kota_kab", ""), kecamatan_pilihan, map_name,
                    map_lat, map_lon, user_lat if gps_available else None,
                    user_lon if gps_available else None, akurasi_meter)
        # Simpan jumlah kontak tim setelah kegiatan penjualan di titik LKK.
        st.markdown("---")
        st.markdown(f"### 👀 Dashboard Monitoring & Entry Supervisi: {st.session_state['user_spg']} (Plat Mobil: {st.session_state['plat_mobil']})")

        sup_nonce = st.session_state.get("sup_kontak_nonce", 0)
        with st.form(f"form_entry_kontak_supervisi_{sup_nonce}"):
            st.markdown("#### 📝 Save Jumlah Kontak Konsumen Tim (Setelah SPG Selesai Jualan)")
            if not str(nama_warkop_manual).strip():
                st.warning("Pilih dan save Titik LKK terlebih dahulu sebelum menyimpan jumlah kontak konsumen.")
            jumlah_kontak_input = st.number_input(
                f"Jumlah Kontak Konsumen Tim di {nama_warkop_manual or 'Titik LKK'}",
                min_value=0,
                step=1,
                value=0,
                key=f"input_jumlah_kontak_sup_{sup_nonce}",
                help="Masukkan jumlah total kontak konsumen tim di titik LKK ini setelah SPG selesai jualan (bersifat tim, tidak dipecah per SPG/brand).",
            )
            btn_simpan_kontak = st.form_submit_button("💾 Save Jumlah Kontak Konsumen", type="primary")

            if btn_simpan_kontak:
                if not str(nama_warkop_manual).strip():
                    st.error("❌ Gagal menyimpan kontak: Titik LKK belum dipilih/disimpan.")
                else:
                    df_sup_db = load_supervisi_database()
                    waktu_wib = datetime.utcnow() + timedelta(hours=7)
                    warkop_saved_clean = str(nama_warkop_manual).strip()
                    saved_point = locked_point_today or {}
                    saved_supervisi_name = str(
                        saved_point.get("nama_supervisi") or ""
                    ).strip()
                    if saved_supervisi_name.casefold() in {"", "-", "nan", "none"}:
                        saved_supervisi_name = str(
                            st.session_state.get("nama_supervisi_aktif", "")
                        ).strip()
                    saved_latitude = _normalize_map_coordinate(
                        saved_point.get("latitude"),
                        "latitude",
                    )
                    saved_longitude = _normalize_map_coordinate(
                        saved_point.get("longitude"),
                        "longitude",
                    )
                    if (
                        not math.isfinite(saved_latitude)
                        or not math.isfinite(saved_longitude)
                        or (saved_latitude == 0 and saved_longitude == 0)
                    ):
                        saved_latitude = user_lat if gps_available else None
                        saved_longitude = user_lon if gps_available else None
                    new_sup_row = {
                        "Waktu": _format_waktu_wib(waktu_wib),
                        "Promotor": st.session_state["user_spg"],
                        "Nama_Supervisi": saved_supervisi_name,
                        "Plat_Mobil": st.session_state["plat_mobil"],
                        "Kota_Kab": st.session_state["kota_kab"],
                        "Kecamatan": kecamatan_pilihan,
                        "Warkop_LKK": warkop_saved_clean,
                        "Alamat_Warkop": alamat_warkop_terpilih,
                        "Jumlah_Kontak_Manual": int(jumlah_kontak_input),
                        "Latitude": saved_latitude,
                        "Longitude": saved_longitude,
                    }
                    append_supervisi_transaction_atomic(new_sup_row)
                    _sync_new_entry_to_supabase(
                        "supervisor_report",
                        new_sup_row,
                        "sup_sync_warning",
                    )
                    clear_locked_lkk_point(st.session_state["user_spg"])
                    st.session_state["sup_kontak_nonce"] = sup_nonce + 1
                    st.session_state["sup_last_saved_msg"] = (
                        f"✅ Berhasil menyimpan **{jumlah_kontak_input} kontak tim** untuk titik "
                        f"**{warkop_saved_clean}**! Warkop otomatis dihapus dari daftar pilihan hari ini."
                    )
                    st.rerun()

        if st.session_state.get("sup_last_saved_msg"):
            st.success(st.session_state.pop("sup_last_saved_msg"))
        if st.session_state.get("sup_sync_warning"):
            st.warning(st.session_state.pop("sup_sync_warning"))
        # Tampilkan titik wajib yang belum selesai, lalu hitung ringkasan kinerja tim.
        # --- LIST WARKOP WAJIB KUNJUNG YANG BELUM DIKUNJUNGI DI BAWAH DASHBOARD SUPERVISI ---
        st.markdown("#### 📌 List Warkop Wajib Kunjung yang Belum Dikunjungi Hari Ini")
        df_wrk_all_sup = build_warkop_status_dataframe(df_master_excel, status_map_sup)
        unvisited_wajib_sup_rows = []
        if not df_wrk_all_sup.empty:
            wajib_sup_df = df_wrk_all_sup[
                (df_wrk_all_sup["Status Kunjungan"] == VISIT_STATUS_WAJIB)
                & (
                    df_wrk_all_sup["Kecamatan"].astype(str).str.strip().str.casefold()
                    == str(kecamatan_pilihan).strip().casefold()
                )
            ]
            for _, rw in wajib_sup_df.iterrows():
                nm_w = str(rw.get("Nama Warkop / LKK", "") or "").strip()
                kc_w = str(rw.get("Kecamatan", "") or "").strip()
                if (kc_w.casefold(), nm_w.casefold()) in saved_contact_pairs_today or nm_w.casefold() in saved_contact_warkops_names:
                    continue
                unvisited_wajib_sup_rows.append({
                    "Kota": rw.get("Kota", ""),
                    "Kecamatan": kc_w,
                    "Nama Warkop / LKK": nm_w,
                    "Alamat Warkop / LKK": rw.get("Alamat Warkop / LKK", "-"),
                    "Status Kunjungan": VISIT_STATUS_WAJIB,
                })

        if unvisited_wajib_sup_rows:
            render_toggleable_dataframe(
                pd.DataFrame(unvisited_wajib_sup_rows),
                state_key="view_tbl_sup_unvisited_wajib",
                title="Tabel Warkop Wajib Kunjung Belum Dikunjungi",
                width="stretch",
                hide_index=True,
            )
        else:
            st.success(f"✅ Semua warkop **Wajib Kunjung** di **{kecamatan_pilihan}** hari ini sudah dikunjungi & disimpan kontaknya.")

        st.markdown("---")

        # Muat transaksi dan supervisi untuk ringkasan tim pada hari ini.
        df_all_db = load_database()
        df_sup_db = load_supervisi_database()

        df_current_team_spg = pd.DataFrame()
        if not df_all_db.empty and "Promotor" in df_all_db.columns:
            df_current_team_spg = df_all_db[df_all_db["Promotor"] == st.session_state["user_spg"]].copy()

        df_current_team_sup = pd.DataFrame()
        if not df_sup_db.empty and "Promotor" in df_sup_db.columns:
            df_current_team_sup = df_sup_db[df_sup_db["Promotor"] == st.session_state["user_spg"]].copy()

        today_str_sup = (datetime.utcnow() + timedelta(hours=7)).strftime("%Y-%m-%d")
        harga_konsumen_map = load_harga_konsumen()

        df_team_spg_today = pd.DataFrame()
        if not df_current_team_spg.empty:
            df_current_team_spg["Jumlah_Bungkus"] = pd.to_numeric(
                df_current_team_spg["Jumlah_Bungkus"], errors="coerce"
            ).fillna(0)
            df_current_team_spg = _apply_historical_price(df_current_team_spg)
            df_current_team_spg["Total_Uang_Rp"] = (
                df_current_team_spg["Jumlah_Bungkus"] * df_current_team_spg["Harga_Konsumen"]
            ).astype(int)
            df_team_spg_today = df_current_team_spg[
                df_current_team_spg["Waktu"].astype(str).str.startswith(today_str_sup)
            ].copy()

        df_lkk_active_spg = pd.DataFrame()
        if not df_team_spg_today.empty and str(nama_warkop_manual).strip():
            df_lkk_active_spg = df_team_spg_today[
                df_team_spg_today["Warkop_LKK"].astype(str).str.strip() == str(nama_warkop_manual).strip()
            ]

        kontak_supervisi_team_lkk = 0
        if not df_current_team_sup.empty and str(nama_warkop_manual).strip():
            df_lkk_active_sup = df_current_team_sup[
                (df_current_team_sup["Warkop_LKK"].astype(str).str.strip() == str(nama_warkop_manual).strip())
                & (df_current_team_sup["Waktu"].astype(str).str.startswith(today_str_sup))
            ]
            if not df_lkk_active_sup.empty:
                kontak_supervisi_team_lkk = int(
                    pd.to_numeric(df_lkk_active_sup["Jumlah_Kontak_Manual"], errors="coerce").fillna(0).sum()
                )

        total_bks_2spg_today = int(df_team_spg_today["Jumlah_Bungkus"].sum()) if not df_team_spg_today.empty else 0
        total_uang_2spg_today = int(df_team_spg_today["Total_Uang_Rp"].sum()) if not df_team_spg_today.empty else 0
        spg_2spg_today_list = (
            df_team_spg_today["Nama_SPG"].dropna().astype(str).str.strip().unique().tolist()
            if not df_team_spg_today.empty else []
        )

        st.info(
            f"💵 **Jumlah Uang Terkumpul Hari Ini ({today_str_sup}) — Penjualan 2 SPG:** "
            f"**Rp {total_uang_2spg_today:,}** ({total_bks_2spg_today:,} bungkus • "
            f"SPG: {', '.join(spg_2spg_today_list) if spg_2spg_today_list else 'Belum ada penjualan'})"
        )

        col_mon1, col_mon2, col_mon3, col_mon4 = st.columns(4)
        with col_mon1:
            render_dashboard_card(f'<div class="card-value">{kontak_supervisi_team_lkk}</div>', "Kontak Supervisi Team")
        with col_mon2:
            total_konsumen_beli = len(df_lkk_active_spg)
            render_dashboard_card(f'<div class="card-value">{total_konsumen_beli}</div>', "Konsumen Beli (LKK Ini)")
        with col_mon3:
            render_dashboard_card(
                f'<div class="card-value-green">Rp {total_uang_2spg_today:,}</div>',
                "Uang Terkumpul 2 SPG Hari Ini",
            )
        with col_mon4:
            spg_list_str = ", ".join(spg_2spg_today_list) if spg_2spg_today_list else "Belum ada SPG"
            render_dashboard_card(
                f'<div class="card-value" style="font-size: 1.05rem; padding-top: 6px;">{spg_list_str}</div>',
                "SPG Bertugas Hari Ini",
            )

        st.markdown("---")
        render_rekapitulasi_penjualan_report(
            team_name=st.session_state["user_spg"],
            target_date_str=today_str_sup,
            allow_edit_stok=True,
        )

        st.markdown("---")
        st.markdown(f"#### 📊 Rekapitulasi Combine Per Titik LKK ({st.session_state['user_spg']})")

        df_rekap_sup = pd.DataFrame(columns=["Kecamatan", "Warkop_LKK", "Kontak_Supervisi_Team"])
        if not df_current_team_sup.empty:
            df_current_team_sup["Jumlah_Kontak_Manual"] = pd.to_numeric(df_current_team_sup["Jumlah_Kontak_Manual"], errors="coerce").fillna(0).astype(int)
            df_rekap_sup = (
                df_current_team_sup.groupby(["Kecamatan", "Warkop_LKK"])
                .agg(Kontak_Supervisi_Team=("Jumlah_Kontak_Manual", "sum"))
                .reset_index()
            )

        df_rekap_spg = pd.DataFrame(columns=["Kecamatan", "Warkop_LKK", "Alamat_Warkop", "Jumlah_SPG_Bertugas", "Konsumen_Beli", "Total_Omset_Bungkus", "Total_Uang_Rp"])
        if not df_current_team_spg.empty:
            if "Total_Uang_Rp" not in df_current_team_spg.columns:
                hmap_rekap = load_harga_konsumen()
                df_current_team_spg["Jumlah_Bungkus"] = pd.to_numeric(df_current_team_spg["Jumlah_Bungkus"], errors="coerce").fillna(0)
                df_current_team_spg["Total_Uang_Rp"] = (
                    df_current_team_spg["Jumlah_Bungkus"]
                    * df_current_team_spg["Brand_Rokok"].apply(lambda b: get_harga_konsumen_brand(b, hmap_rekap))
                ).astype(int)
            df_rekap_spg = (
                df_current_team_spg.groupby(["Kecamatan", "Warkop_LKK", "Alamat_Warkop"])
                .agg(
                    Jumlah_SPG_Bertugas=("Nama_SPG", lambda x: ", ".join(x.dropna().unique())),
                    Konsumen_Beli=("Nama_Konsumen", "count"),
                    Total_Omset_Bungkus=("Jumlah_Bungkus", "sum"),
                    Total_Uang_Rp=("Total_Uang_Rp", "sum"),
                )
                .reset_index()
            )

        if not df_rekap_sup.empty:
            if df_rekap_spg.empty:
                df_combine_rekap = df_rekap_sup.copy()
                df_combine_rekap["Jumlah_SPG_Bertugas"] = "-"
                df_combine_rekap["Konsumen_Beli"] = 0
                df_combine_rekap["Total_Omset_Bungkus"] = 0
                df_combine_rekap["Total_Uang_Rp"] = 0
                df_combine_rekap["Alamat_Warkop"] = "-"
            else:
                df_combine_rekap = pd.merge(df_rekap_sup, df_rekap_spg, on=["Kecamatan", "Warkop_LKK"], how="left").fillna({
                    "Kontak_Supervisi_Team": 0,
                    "Konsumen_Beli": 0,
                    "Total_Omset_Bungkus": 0,
                    "Total_Uang_Rp": 0,
                    "Jumlah_SPG_Bertugas": "-",
                    "Alamat_Warkop": "-",
                })

            df_combine_rekap["Kontak_Supervisi_Team"] = df_combine_rekap["Kontak_Supervisi_Team"].astype(int)
            df_combine_rekap["Konsumen_Beli"] = df_combine_rekap["Konsumen_Beli"].astype(int)
            df_combine_rekap["Total_Omset_Bungkus"] = df_combine_rekap["Total_Omset_Bungkus"].astype(int)
            df_combine_rekap["Total_Uang_Rp"] = df_combine_rekap["Total_Uang_Rp"].astype(int)
            df_combine_rekap = df_combine_rekap[
                ["Kecamatan", "Warkop_LKK", "Alamat_Warkop", "Jumlah_SPG_Bertugas", "Kontak_Supervisi_Team", "Konsumen_Beli", "Total_Omset_Bungkus", "Total_Uang_Rp"]
            ].sort_values(by="Total_Omset_Bungkus", ascending=False)
            render_toggleable_dataframe(
                format_sales_table(df_combine_rekap),
                state_key="view_tbl_sup_combine_rekap",
                title="Tabel Rekapitulasi Combine Per Titik LKK",
                width="stretch",
            )
        else:
            st.info("Titik LKK akan tampil di rekap setelah Supervisi menginput jumlah kontak.")

        st.markdown("#### 📑 Log Detail Transaksi Konsumen Beli (SPG) di Warkop Ini")
        if not df_lkk_active_spg.empty:
            render_toggleable_dataframe(
                format_sales_table(df_lkk_active_spg.drop(columns=["Waktu", "Promotor", "Plat_Mobil"], errors="ignore")),
                state_key="view_tbl_sup_log_detail_lkk",
                title="Tabel Log Detail Transaksi Konsumen Beli",
                width="stretch",
            )
        else:
            st.info(f"Belum ada data konsumen beli masuk untuk titik Warkop / LKK '{nama_warkop_manual or '-'}'.")

        st.stop()

    # ====================================================
    # MODE SPG (HEADER DI ATAS SENDIRI, FORM INPUT, TITIK LKK HIDE/UNHIDE DEFAULT HIDE)
    # ====================================================
    today_wib_spg = (datetime.utcnow() + timedelta(hours=7)).date()
    today_str_spg = today_wib_spg.strftime("%Y-%m-%d")
    sektor_aktif_spg = locked_point_today["kecamatan"] if locked_point_today else st.session_state.get("sektor_terjadwal_login", "")
    personnel_spg_today = get_scheduled_personnel_for_team(
        st.session_state["user_spg"],
        today_wib_spg,
        selected_kecamatan=sektor_aktif_spg,
    )
    daftar_spg_terjadwal = personnel_spg_today.get("spg_all", []) or st.session_state.get("spg_terjadwal_list", [])
    spg_locked_session = str(st.session_state.get("spg_authenticated_name") or "").strip()

    if spg_locked_session:
        nama_spg_manual = spg_locked_session
    elif daftar_spg_terjadwal:
        nama_spg_manual = daftar_spg_terjadwal[0]
    else:
        daftar_master_spg = load_master_spgs()
        nama_spg_manual = daftar_master_spg[0] if daftar_master_spg else "SPG"

    if locked_point_today:
        kecamatan_pilihan = locked_point_today["kecamatan"] or "-"
        nama_warkop_manual = locked_point_today["warkop"]
        alamat_warkop_terpilih = locked_point_today["alamat"]
        status_warkop_terpilih = locked_point_today.get("status_kunjungan", VISIT_STATUS_WAJIB)
    else:
        kecamatan_pilihan = "-"
        nama_warkop_manual = ""
        alamat_warkop_terpilih = "-"
        status_warkop_terpilih = "-"

    has_locked_lkk = locked_point_today is not None and str(nama_warkop_manual).strip() != ""

    # --- 1. HEADER TETAP DI ATAS SENDIRI ---
    col_banner, col_logout = st.columns([0.8, 0.2])
    with col_banner:
        spg_sesi_aktif = st.session_state.get("spg_authenticated_name", "").strip()
        spg_list_aktif = st.session_state.get("spg_terjadwal_list", [])
        personel_badge = f" &nbsp;•&nbsp; 👩‍💼 SPG Terkunci: <b>{spg_sesi_aktif or (', '.join(spg_list_aktif) if spg_list_aktif else nama_spg_manual)}</b>"
        st.markdown(
            f"""
            <div class="user-banner">
                <div class="user-banner-title">
                    <span>👤 {st.session_state['user_spg']}</span>
                    <span class="badge-mode">📝 SPG</span>
                </div>
                <div class="user-banner-sub">
                    🚗 Plat: <b>{st.session_state['plat_mobil']}</b> &nbsp;•&nbsp; 🏙️ Wilayah: <b>{st.session_state['kota_kab']}</b>{personel_badge}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col_logout:
        st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)
        if st.button("🚪 Keluar", width="stretch"):
            st.session_state["logged_in"] = False
            st.session_state["spg_authenticated_name"] = ""
            st.session_state["show_titik_lkk_spg"] = False
            st.session_state.pop("spg_pending_consumer_report", None)
            st.rerun()

    if st.session_state.get("spg_sync_warning"):
        st.warning(st.session_state.pop("spg_sync_warning"))

    # --- 2. FORM INPUT KONSUMEN ---
    if not has_locked_lkk:
        _watch_for_spg_lkk_lock(
            team_name=st.session_state["user_spg"],
            fallback_kota=st.session_state.get("kota_kab", ""),
        )
        st.error(
            "🔒 **Form Input SPG Terkunci:** Supervisi belum memilih dan menyimpan (**Save Titik LKK**) titik lokasi LKK hari ini. "
            "Setelah Supervisi menyimpan titik, halaman akan terbuka otomatis. Tombol refresh manual tetap tersedia di bagian **📍 Titik Kunjungan Lapangan**."
        )
    elif can_submit_sale and str(nama_spg_manual).strip() != "":
        if city_geofence_result is False:
            st.warning(
                f"Posisi GPS berada di luar poligon {st.session_state['kota_kab']}. "
                "Laporan tetap dapat dikirim sesuai pengaturan admin."
            )
        elif city_geofence_result is None:
            st.warning(
                "Batas poligon tidak dapat diverifikasi. Laporan tetap dapat dikirim "
                "sesuai pengaturan admin."
            )
        if st.session_state.get("spg_last_saved_msg"):
            st.balloons()
            st.success(st.session_state.pop("spg_last_saved_msg"))

        spg_nonce = st.session_state.get("spg_form_nonce", 0)
        pending_consumer_report = st.session_state.get(
            "spg_pending_consumer_report"
        )
        with st.form(f"form_laporan_spg_{spg_nonce}"):
            st.markdown("### 📝 Form Input Laporan Konsumen")
            st.caption(
                f"Team: **{st.session_state['user_spg']}** • SPG: **{str(nama_spg_manual).strip()}** • "
                f"Titik Terkunci: **{str(nama_warkop_manual).strip()}**"
            )

            all_master_brands = load_master_brands()
            team_brands_map = load_master_team_brands()
            team_names_map = load_master_team_names()
            allowed_brands_for_team = resolve_team_allowed_brands(
                team_name=st.session_state["user_spg"],
                all_brands=all_master_brands,
                team_brands_map=team_brands_map,
                team_names_map=team_names_map,
                prefer_keyword_match=True,
            )
            scheduled_brands = personnel_spg_today.get("brands", [])
            if isinstance(scheduled_brands, list) and scheduled_brands:
                scheduled_brand_keys = {
                    str(brand).strip().casefold()
                    for brand in scheduled_brands
                    if str(brand).strip()
                }
                allowed_brands_for_team = [
                    brand
                    for brand in allowed_brands_for_team
                    if brand.casefold() in scheduled_brand_keys
                ]

            default_brand_idx = (
                allowed_brands_for_team.index(st.session_state["draft_brand"])
                if st.session_state.get("draft_brand") in allowed_brands_for_team
                else (0 if allowed_brands_for_team else None)
            )
            if not allowed_brands_for_team:
                st.warning(
                    "Belum ada brand yang dialokasikan untuk team ini pada jadwal hari ini. "
                    "Minta admin memeriksa alokasi brand team."
                )
            gender_options = ["L", "P"]
            default_gender_idx = (
                gender_options.index(st.session_state["draft_gender"])
                if st.session_state.get("draft_gender") in gender_options
                else 0
            )
            age_options = ["", "18-24", "25-30", "31-35", "36-44", "45+"]
            default_age_idx = (
                age_options.index(st.session_state["draft_range_umur"])
                if st.session_state.get("draft_range_umur") in age_options
                else 0
            )

            col_f1, col_f2 = st.columns([1.3, 0.7])
            with col_f1:
                brand_entry = st.selectbox(
                    "🚬 Brand Rokok",
                    options=allowed_brands_for_team,
                    index=default_brand_idx,
                    key=f"spg_brand_{spg_nonce}",
                    help="Daftar merek rokok disesuaikan dengan alokasi Master Team Admin",
                )
            with col_f2:
                jumlah_bungkus = st.number_input(
                    "📦 Jumlah Bungkus",
                    min_value=0,
                    step=1,
                    value=int(st.session_state.get("draft_bungkus", 0) or 0),
                    key=f"spg_bungkus_{spg_nonce}",
                )

            nama_konsumen = st.text_input(
                "👤 Nama Konsumen",
                value=st.session_state["draft_konsumen"],
                placeholder="Masukkan nama konsumen",
                key=f"spg_konsumen_{spg_nonce}",
            )

            col_g1, col_g2 = st.columns(2)
            with col_g1:
                gender_entry = st.radio(
                    "⚧️ Gender",
                    gender_options,
                    index=default_gender_idx,
                    horizontal=True,
                    key=f"spg_gender_{spg_nonce}",
                )
            with col_g2:
                range_umur_entry = st.selectbox(
                    "🎂 Range Umur",
                    options=age_options,
                    index=default_age_idx,
                    format_func=lambda x: "-- Pilih Range Umur --" if x == "" else x,
                    key=f"spg_umur_{spg_nonce}",
                )

            col_c1, col_c2 = st.columns(2)
            with col_c1:
                nohp_entry = st.text_input(
                    "📱 No HP",
                    value=st.session_state["draft_nohp"],
                    placeholder="081234567890",
                    key=f"spg_nohp_{spg_nonce}",
                )
            with col_c2:
                instagram_input = st.text_input(
                    "📸 Instagram",
                    value=st.session_state["draft_ig"],
                    placeholder="username_ig",
                    key=f"spg_ig_{spg_nonce}",
                )

            master_bumo_list = load_master_bumo()
            opsi_bumo = [""] + master_bumo_list + [BUMO_MANUAL_SENTINEL]

            draft_bumo_val = str(st.session_state.get("draft_bumo", "") or "").strip()
            if draft_bumo_val in opsi_bumo:
                default_bumo_idx = opsi_bumo.index(draft_bumo_val)
                default_bumo_manual = ""
            elif draft_bumo_val:
                default_bumo_idx = opsi_bumo.index(BUMO_MANUAL_SENTINEL)
                default_bumo_manual = draft_bumo_val
            else:
                default_bumo_idx = 0
                default_bumo_manual = ""

            bumo_selected = st.selectbox(
                "🔄 Rokok Asal (BUMO) — Ketik untuk mencari",
                options=opsi_bumo,
                index=default_bumo_idx,
                format_func=lambda x: (
                    "-- Ketik atau pilih rokok asal konsumen --" if x == "" else x
                ),
                key=f"spg_bumo_select_{spg_nonce}",
                help="Klik kotak ini lalu langsung ketik kata kunci merek rokok (misal: Surya, 76, Mild, Vape).",
            )

            # Di dalam st.form widget tidak memicu rerun sebelum submit, sehingga
            # input manual harus selalu tampil (bukan bergantung pada pilihan selectbox).
            rokok_asal_bumo_manual = st.text_input(
                "✍️ Rokok Asal tidak ada di daftar? Ketik manual di sini",
                value=default_bumo_manual,
                placeholder="Contoh: Rokok Lokal / Merek Baru (kosongkan jika memilih dari daftar)",
                key=f"spg_bumo_manual_{spg_nonce}",
            )

            if bumo_selected == BUMO_MANUAL_SENTINEL or (
                not str(bumo_selected or "").strip() and rokok_asal_bumo_manual.strip()
            ):
                rokok_asal_bumo = rokok_asal_bumo_manual.strip()
            else:
                rokok_asal_bumo = str(bumo_selected or "").strip()

            col_btn1, col_btn2 = st.columns(2)
            with col_btn1:
                btn_save_draft = st.form_submit_button(
                    "💾 Simpan Draft",
                    type="secondary",
                    width="stretch",
                    disabled=pending_consumer_report is not None,
                )
            with col_btn2:
                btn_kirim = st.form_submit_button(
                    "🚀 Kirim Laporan",
                    type="primary",
                    width="stretch",
                    disabled=pending_consumer_report is not None,
                )

            if btn_save_draft:
                if not allowed_brands_for_team:
                    st.error("Draft tidak dapat disimpan karena belum ada brand yang dialokasikan.")
                else:
                    st.session_state["draft_brand"] = brand_entry
                    st.session_state["draft_gender"] = gender_entry
                    st.session_state["draft_range_umur"] = range_umur_entry
                    st.session_state["draft_konsumen"] = nama_konsumen
                    st.session_state["draft_nohp"] = nohp_entry
                    st.session_state["draft_ig"] = instagram_input
                    st.session_state["draft_bungkus"] = jumlah_bungkus
                    st.session_state["draft_bumo"] = rokok_asal_bumo
                    st.info("💾 Draft laporan berhasil diamankan ke memori sesi sementara!")

            if btn_kirim:
                if not allowed_brands_for_team:
                    st.error("Laporan tidak dapat dikirim karena belum ada brand yang dialokasikan.")
                elif not nama_konsumen.strip():
                    st.warning("Mohon isi nama konsumen.")
                elif int(jumlah_bungkus) <= 0:
                    st.warning("Jumlah bungkus harus lebih dari 0.")
                else:
                    ig_formatted = f"@{instagram_input.strip().lstrip('@')}" if instagram_input.strip() else "-"
                    waktu_wib = datetime.utcnow() + timedelta(hours=7)
                    data_baru = {
                        "Waktu": _format_waktu_wib(waktu_wib),
                        "Promotor": st.session_state["user_spg"],
                        "Plat_Mobil": st.session_state["plat_mobil"],
                        "Nama_SPG": str(nama_spg_manual).strip(),
                        "Kota_Kab": st.session_state["kota_kab"],
                        "Kecamatan": kecamatan_pilihan,
                        "Warkop_LKK": str(nama_warkop_manual).strip(),
                        "Alamat_Warkop": alamat_warkop_terpilih,
                        "Brand_Rokok": brand_entry,
                        "Nama_Konsumen": nama_konsumen.strip(),
                        "Gender": gender_entry,
                        "Range_Umur": range_umur_entry,
                        "No_HP": nohp_entry.strip(),
                        "Instagram": ig_formatted,
                        "Jumlah_Bungkus": int(jumlah_bungkus),
                        "Rokok_Asal_BUMO": rokok_asal_bumo.strip(),
                        "Latitude": user_lat,
                        "Longitude": user_lon,
                    }
                    df_all = load_database()
                    previous_record = find_consecutive_consumer_duplicate(
                        df_all,
                        data_baru,
                    )
                    if previous_record is not None:
                        st.session_state["spg_pending_consumer_report"] = {
                            "data": data_baru,
                            "previous": {
                                "Waktu": str(previous_record.get("Waktu", "")),
                                "Brand_Rokok": str(
                                    previous_record.get("Brand_Rokok", "")
                                ),
                            },
                        }
                        st.rerun()
                    else:
                        _save_spg_consumer_report(data_baru, spg_nonce)
                        st.rerun()

        pending_consumer_report = st.session_state.get(
            "spg_pending_consumer_report"
        )
        if pending_consumer_report is not None:
            pending_data = pending_consumer_report["data"]
            previous_data = pending_consumer_report["previous"]
            st.warning(
                f"Nama konsumen **{pending_data['Nama_Konsumen']}** sama dengan "
                "entri terakhir team ini di titik yang sama hari ini. "
                "Apakah ini konsumen yang berbeda dan memang ingin ditambahkan?"
            )
            st.caption(
                f"Entri sebelumnya: {previous_data['Waktu']} · "
                f"{previous_data['Brand_Rokok']}"
            )
            confirm_col, cancel_col = st.columns(2)
            with confirm_col:
                confirm_duplicate = st.button(
                    "✅ Ya, ini konsumen berbeda",
                    type="primary",
                    key="confirm_duplicate_consumer",
                    width="stretch",
                )
            with cancel_col:
                cancel_duplicate = st.button(
                    "↩️ Batalkan entri",
                    key="cancel_duplicate_consumer",
                    width="stretch",
                )
            if confirm_duplicate:
                st.session_state.pop("spg_pending_consumer_report", None)
                _save_spg_consumer_report(pending_data, spg_nonce)
                st.rerun()
            if cancel_duplicate:
                st.session_state.pop("spg_pending_consumer_report", None)
                st.info("Entri duplikat dibatalkan dan belum disimpan.")
                st.rerun()
    elif not gps_available:
        st.warning(
            "⚠️ **Form laporan terkunci:** GPS perangkat belum tersedia. "
            "Aktifkan izin lokasi untuk mengirim laporan."
        )
    elif city_geofence_result is None:
        st.warning(
            "⚠️ **Form laporan terkunci:** Batas poligon wilayah tidak dapat diverifikasi. "
            "Hubungi admin untuk memeriksa data poligon."
        )
    elif not is_inside_geofence:
        st.warning(
            f"⚠️ **Form laporan terkunci:** GPS mendeteksi posisi di luar poligon zona "
            f"{st.session_state['kota_kab']} sesuai pengaturan admin."
        )

    # --- 3. BLOK TITIK KUNJUNGAN LAPANGAN (DEFAULT HIDE / UNHIDE) ---
    st.markdown("---")
    col_titik_hdr, col_titik_toggle = st.columns([0.65, 0.35])
    with col_titik_hdr:
        st.markdown('<div class="section-title" style="margin:0;">📍 Titik Kunjungan Lapangan</div>', unsafe_allow_html=True)
    with col_titik_toggle:
        is_titik_shown = bool(st.session_state.get("show_titik_lkk_spg", False))
        toggle_label = "🙈 Hide Titik LKK" if is_titik_shown else "👁️ Unhide Titik LKK"
        if st.button(toggle_label, key="btn_toggle_titik_lkk_spg", width="stretch"):
            st.session_state["show_titik_lkk_spg"] = not is_titik_shown
            st.rerun()

    if st.session_state.get("show_titik_lkk_spg", False):
        with st.container(border=True):
            col_spg_ref1, col_spg_ref2 = st.columns([0.78, 0.22])
            with col_spg_ref1:
                if has_locked_lkk:
                    st.success(
                        f"🔒 **Titik LKK Terkunci oleh Supervisi:** **{nama_warkop_manual}** "
                        f"({kecamatan_pilihan} • **{status_warkop_terpilih}**)"
                    )
                else:
                    st.warning(
                        "⚠️ **Belum ada Titik LKK yang di-save / di-lock Supervisi hari ini.** "
                        "Klik **🔄 Refresh** setelah Supervisi menyimpan Titik LKK."
                    )
            with col_spg_ref2:
                st.markdown("<div style='height: 18px;'></div>", unsafe_allow_html=True)
                if st.button("🔄 Refresh", key="btn_refresh_spg_locked_lkk", width="stretch"):
                    st.rerun()

            render_address_box(
                kecamatan_pilihan,
                nama_warkop_manual,
                status_warkop_terpilih,
                alamat_warkop_terpilih,
                "(Belum di-lock Supervisi)",
            )

    # --- 4. RINGKASAN PERFORMA ---
    st.markdown("---")
    st.markdown(f"### 📈 Ringkasan Performa: {st.session_state['user_spg']} ({nama_spg_manual or 'Semua SPG'})")

    df_all = load_admin_dashboard_sales()
    if not df_all.empty and "Promotor" in df_all.columns:
        df_team_user = df_all[df_all["Promotor"] == st.session_state["user_spg"]].copy()
    else:
        df_team_user = pd.DataFrame(columns=EXPECTED_COLUMNS)

    df_user = df_team_user.copy()
    active_spg_name = str(nama_spg_manual or "").strip()
    if active_spg_name and "Nama_SPG" in df_user.columns:
        df_user = df_user[
            df_user["Nama_SPG"].astype(str).str.strip() == active_spg_name
        ].copy()

    if not df_user.empty or not df_team_user.empty:
        today_dt = datetime.utcnow() + timedelta(hours=7)
        today_str = today_dt.strftime("%d-%m-%Y")
        current_week_label, _ = get_custom_week_info(today_dt)
        current_month_str = today_dt.strftime("%m-%Y")

        df_today_u = df_user[df_user["Tanggal"] == today_str].copy()
        omset_hari_ini_u = int(df_today_u["Jumlah_Bungkus"].sum())
        konsumen_hari_ini_u = len(df_today_u)

        if not df_today_u.empty:
            df_today_u_lb = (
                df_today_u.groupby(["Tanggal", "Periode_Minggu", "Promotor", "Kota_Kab", "Brand_Rokok"])
                .agg(Total_Omset_Team=("Jumlah_Bungkus", "sum"))
                .reset_index()
            )
            df_today_u_lb["Brand_Rokok_Clean"] = df_today_u_lb["Brand_Rokok"].apply(clean_brand_target_name)
            df_today_u_lb = (
                df_today_u_lb.groupby(["Tanggal", "Periode_Minggu", "Promotor", "Kota_Kab", "Brand_Rokok_Clean"])
                .agg(Total_Omset_Team=("Total_Omset_Team", "sum"))
                .reset_index()
                .rename(columns={"Brand_Rokok_Clean": "Brand_Rokok"})
            )
            df_today_u_lb["Target_SPG"] = df_today_u_lb["Brand_Rokok"].apply(
                lambda brand: get_target_for_brand(brand, "target_spg", 25)
            )
            target_hari_ini_u = int(df_today_u_lb["Target_SPG"].sum())
        else:
            target_hari_ini_u = 100

        if target_hari_ini_u <= 0:
            target_hari_ini_u = 100

        persen_pencapaian_u = int((omset_hari_ini_u / target_hari_ini_u) * 100) if target_hari_ini_u > 0 else 0
        status_target_spg_u = (
            "Achieved"
            if omset_hari_ini_u >= target_hari_ini_u
            else "Not Achieved"
        )
        status_target_spg_style_u = style_status_target(status_target_spg_u)

        df_week_u = df_user[df_user["Periode_Minggu"] == current_week_label]
        omset_minggu_ini_u = int(df_week_u["Jumlah_Bungkus"].sum())
        konsumen_minggu_ini_u = len(df_week_u)

        df_user["Bulan_Tahun"] = df_user["Waktu_Dt"].dt.strftime("%m-%Y")
        df_month_u = df_user[df_user["Bulan_Tahun"] == current_month_str]
        omset_bulan_ini_u = int(df_month_u["Jumlah_Bungkus"].sum())
        konsumen_bulan_ini_u = len(df_month_u)

        kpi_u1, kpi_u2, kpi_u3 = st.columns(3)
        with kpi_u1:
            render_dashboard_card(
                f"""
                <div>
                    <div class="card-value">{omset_hari_ini_u:,} bks</div>
                    <div class="card-subtext">dari {target_hari_ini_u} target SPG bks</div>
                    <div style="{status_target_spg_style_u}">{status_target_spg_u}</div>
                </div>""",
                "Omset Hari Ini",
            )
        with kpi_u2:
            bar_w_u = min(persen_pencapaian_u, 100)
            render_dashboard_card(
                f"""
                <div>
                    <div class="card-value-green">{persen_pencapaian_u}%</div>
                    <div class="progress-bar-container">
                        <div class="progress-bar-fill" style="width: {bar_w_u}%;"></div>
                    </div>
                </div>""",
                "Pencapaian Omset Hari Ini",
            )
        with kpi_u3:
            render_dashboard_card(
                f"""
                <div>
                    <div class="card-value">{konsumen_hari_ini_u:,}</div>
                    <div class="card-subtext" style="opacity: 0;">-</div>
                </div>""",
                "Konsumen Beli Hari Ini",
            )

        kpi_u4, kpi_u5, kpi_u6 = st.columns(3)
        with kpi_u4:
            render_dashboard_card(
                f"""
                <div>
                    <div class="card-value">{omset_minggu_ini_u:,} bks</div>
                    <div class="card-subtext">{konsumen_minggu_ini_u:,} Konsumen Minggu Ini</div>
                </div>""",
                "Omset Minggu Ini",
            )
        with kpi_u5:
            render_dashboard_card(
                f"""
                <div>
                    <div class="card-value">{omset_bulan_ini_u:,} bks</div>
                    <div class="card-subtext" style="opacity: 0;">-</div>
                </div>""",
                "Omset Bulan Ini",
            )
        with kpi_u6:
            render_dashboard_card(
                f"""
                <div>
                    <div class="card-value">{konsumen_bulan_ini_u:,}</div>
                    <div class="card-subtext" style="opacity: 0;">-</div>
                </div>""",
                "Konsumen Beli Bulan Ini",
            )

        harga_konsumen_u = load_harga_konsumen()
        df_user = _apply_historical_price(df_user)
        df_user["Total_Uang_Rp"] = (
            df_user["Jumlah_Bungkus"] * df_user["Harga_Konsumen"]
        ).astype(int)

        df_today_u = df_today_u.copy()
        if not df_today_u.empty:
            df_today_u = _apply_historical_price(df_today_u)
            df_today_u["Total_Uang_Rp"] = (
                df_today_u["Jumlah_Bungkus"] * df_today_u["Harga_Konsumen"]
            ).astype(int)

        spg_breakdown_names = []
        for s_name in (
            ([active_spg_name] if active_spg_name else [])
            + (
                df_today_u["Nama_SPG"].dropna().astype(str).str.strip().unique().tolist()
                if not df_today_u.empty and "Nama_SPG" in df_today_u.columns
                else []
            )
        ):
            clean_s = str(s_name or "").strip()
            if clean_s and clean_s.casefold() not in {x.casefold() for x in spg_breakdown_names}:
                spg_breakdown_names.append(clean_s)
        if not spg_breakdown_names:
            spg_breakdown_names = [active_spg_name or "SPG"]

        st.markdown("---")
        st.markdown("### 2️⃣ Breakdown Penjualan Per Nama SPG Hari Ini")
        spg_cols = st.columns(min(2, len(spg_breakdown_names)))
        for idx_s, spg_nm in enumerate(spg_breakdown_names[:2]):
            df_s = (
                df_today_u[
                    df_today_u["Nama_SPG"].astype(str).str.strip().str.casefold()
                    == spg_nm.strip().casefold()
                ]
                if not df_today_u.empty and "Nama_SPG" in df_today_u.columns
                else pd.DataFrame()
            )
            bks_s = int(df_s["Jumlah_Bungkus"].sum()) if not df_s.empty else 0
            uang_s = int(df_s["Total_Uang_Rp"].sum()) if not df_s.empty else 0
            trx_s = int(len(df_s)) if not df_s.empty else 0
            with spg_cols[idx_s % len(spg_cols)]:
                render_dashboard_card(
                    f"""
                    <div>
                        <div class="card-person-name" style="font-size:0.85rem;font-weight:700;">👩‍💼 {spg_nm}</div>
                        <div class="card-value" style="margin-top:6px;">{bks_s:,} bks</div>
                        <div class="card-subtext">Rp {uang_s:,} • {trx_s} transaksi</div>
                    </div>
                    """,
                    f"Penjualan SPG #{idx_s + 1} Hari Ini",
                )

        if not df_today_u.empty:
            df_breakdown_spg_merk = (
                df_today_u.groupby(["Nama_SPG", "Brand_Rokok"])
                .agg(
                    Transaksi=("Nama_Konsumen", "count"),
                    Terjual_Bungkus=("Jumlah_Bungkus", "sum"),
                    Total_Uang_Rp=("Total_Uang_Rp", "sum"),
                )
                .reset_index()
            )
            df_breakdown_spg_merk["Terjual_Bungkus"] = df_breakdown_spg_merk["Terjual_Bungkus"].astype(int)
            df_breakdown_spg_merk["Total_Uang_Rp"] = df_breakdown_spg_merk["Total_Uang_Rp"].astype(int)
            render_toggleable_dataframe(
                format_sales_table(df_breakdown_spg_merk),
                state_key="view_tbl_spg_breakdown_hari_ini",
                title="Tabel Penjualan Per SPG & Merk Hari Ini",
                width="stretch",
                hide_index=True,
            )
        else:
            st.info("Belum ada penjualan SPG tercatat pada hari ini.")

        st.markdown("---")
        st.markdown("### 📑 Riwayat Laporan Anda")
        df_riwayat_hari_ini = df_today_u.drop(
            columns=["Waktu_Dt", "Periode_Minggu", "Tanggal", "Bulan_Tahun", "Harga_Konsumen", "Total_Uang_Rp"],
            errors="ignore",
        )
        if not df_riwayat_hari_ini.empty:
            render_toggleable_dataframe(
                format_sales_table(df_riwayat_hari_ini),
                state_key="view_tbl_spg_riwayat_hari_ini",
                title="Tabel Riwayat Laporan Hari Ini",
                width="stretch",
            )
        else:
            st.info("Belum ada riwayat laporan untuk hari ini.")
    else:
        st.info("Belum ada data laporan untuk akun ini.")

    st.markdown("""
    <div class="footer-note">
        © 2026 Tumarso Monitoring System
    </div>
    """, unsafe_allow_html=True)
