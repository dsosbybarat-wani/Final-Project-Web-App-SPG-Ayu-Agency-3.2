
# ====================================================
# ADMIN: MASTER WARKOP DAN STATUS KUNJUNGAN
# ====================================================
# Source: pages/admin/locations.py
def _lkk_build_corrected_workbook(path, corrections):
    """Salinan Excel master dengan koreksi; sheet, kolom, dan format lain dipertahankan."""
    from io import BytesIO
    from openpyxl import load_workbook

    wb = load_workbook(path)
    ws = wb["Data LKK Rapih"] if "Data LKK Rapih" in wb.sheetnames else wb.worksheets[0]
    headers = {str(c.value or "").strip().casefold(): c.column for c in ws[1]}

    def column(*exact, contains=()):
        for h in exact:
            if h in headers:
                return headers[h]
        return next((i for h, i in headers.items()
                     if "alamat" not in h and any(x in h for x in contains)), None)

    c_city = column("kota", contains=("kota",))
    c_district = column("kecamatan", contains=("kecamatan", "wilayah", "sektor"))
    c_name = column("nama warkop / lkk", "nama lkk (rapih)", "nama lkk", contains=("warkop", "lkk", "nama"))
    c_lat = column("latitude", contains=("latitude",))
    c_lon = column("longitude", contains=("longitude",))
    if not all((c_city, c_district, c_name, c_lat, c_lon)):
        raise RuntimeError("Kolom Kota/Kecamatan/Nama/Latitude/Longitude tidak dikenali")

    rows_by_key = {}
    for r in range(2, ws.max_row + 1):
        key = _lkk_master_key(ws.cell(r, c_city).value, ws.cell(r, c_district).value, ws.cell(r, c_name).value)
        rows_by_key.setdefault(key, []).append(r)

    final = {}  # koreksi berurutan; yang terakhir menang
    for item in corrections:
        if item.get("old_latitude") is None or item.get("old_longitude") is None:
            continue
        for r in rows_by_key.get(str(item["lkk_id"]), []):
            lat = _normalize_map_coordinate(ws.cell(r, c_lat).value, "latitude")
            lon = _normalize_map_coordinate(ws.cell(r, c_lon).value, "longitude")
            if (abs(lat - float(item["old_latitude"])) < 1e-6
                    and abs(lon - float(item["old_longitude"])) < 1e-6):
                ws.cell(r, c_lat).value = float(item["new_latitude"])
                ws.cell(r, c_lon).value = float(item["new_longitude"])
                final[r] = {"Warkop": ws.cell(r, c_name).value, "Kecamatan": ws.cell(r, c_district).value,
                            "Latitude baru": float(item["new_latitude"]),
                            "Longitude baru": float(item["new_longitude"])}
    out = BytesIO()
    wb.save(out)
    return out.getvalue(), list(final.values())


def _lkk_render_corrected_download():
    if not st.session_state.get("admin_logged_in"):
        return
    with st.expander("⬇️ Unduh Master Terkoreksi", expanded=False):
        st.caption("Membuat salinan Excel master berisi koreksi yang sudah disetujui. File di aplikasi tidak diubah.")
        if st.button("Siapkan file", key="lkk_prepare_master"):
            try:
                corrections = _lkk_validation_request("lkk_coordinate_history", params={
                    "select": "lkk_id,old_latitude,old_longitude,new_latitude,new_longitude",
                    "application_status": "eq.APPLIED", "order": "applied_at.asc", "limit": "1000"})
                st.session_state["lkk_master_file"] = _lkk_build_corrected_workbook(
                    MASTER_LOKASI_FILE, corrections)
            except Exception as exc:
                st.session_state.pop("lkk_master_file", None)
                st.error(f"File belum dapat dibuat: {exc}")
        if "lkk_master_file" in st.session_state:
            data, changed = st.session_state["lkk_master_file"]
            if changed:
                st.write(f"**{len(changed)} Warkop** diperbarui dalam file ini:")
                st.dataframe(pd.DataFrame(changed), hide_index=True)
            else:
                st.info("Tidak ada perubahan: koreksi sudah ada di Excel, atau belum ada yang diterapkan.")
            st.download_button("⬇️ Unduh Excel", data=data, file_name=os.path.basename(MASTER_LOKASI_FILE),
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="lkk_download_master")


def _build_warkop_management_view(df_master, df_status):
    view = df_status.copy()
    coordinates_by_key = {}
    if df_master is not None and not df_master.empty:
        for _, row in df_master.iterrows():
            key = _warkop_status_key(
                row.get("Kota"), row.get("Kecamatan"), row.get("Nama Warkop / LKK")
            )
            coordinates_by_key.setdefault(key, []).append(
                (row.get("Latitude"), row.get("Longitude"))
            )

    used_coordinates = {}
    latitudes, longitudes = [], []
    for _, row in view.iterrows():
        key = _warkop_status_key(
            row.get("Kota"), row.get("Kecamatan"), row.get("Nama Warkop / LKK")
        )
        coordinate_index = used_coordinates.get(key, 0)
        matches = coordinates_by_key.get(key, [])
        latitude, longitude = (
            matches[coordinate_index] if coordinate_index < len(matches) else (None, None)
        )
        used_coordinates[key] = coordinate_index + 1
        latitudes.append(latitude)
        longitudes.append(longitude)

    view["Daerah"] = (
        view["Kota"].fillna("").astype(str).str.strip()
        + " — "
        + view["Kecamatan"].fillna("").astype(str).str.strip()
    )
    view["Latitude"] = latitudes
    view["Longitude"] = longitudes
    columns = [
        "Kota",
        "Kecamatan",
        "Daerah",
        "Nama Warkop / LKK",
        "Alamat Warkop / LKK",
        "Latitude",
        "Longitude",
        "Status Kunjungan",
    ]
    return view[[column for column in columns if column in view.columns]]


def _search_warkop_management_view(df, query):
    query = str(query or "").strip()
    if not query:
        return df.copy()
    matches = df["Nama Warkop / LKK"].astype("string").str.contains(
        query, case=False, regex=False, na=False
    )
    return df.loc[matches].copy()


def render_admin_lkk_followup():
    """Validasi laporan Supervisi dan titik operasional sementara."""
    with st.expander("🆕 Pengajuan LKK/Warkop baru", expanded=True):
        render_admin_lkk_validation()

    with st.expander("📍 Validasi koordinat master (laporan Supervisi)", expanded=False):
        render_admin_lkk_mismatch()

    with st.expander("Titik operasional sementara (Supabase)", expanded=False):
        try:
            temporary = _lkk_validation_request("lkk_operational_points", params={
                "select":"lkk_name,kecamatan,kota,latitude,longitude,validation_status,captured_at",
                "order":"captured_at.desc", "limit":"1000"})
            if temporary:
                st.dataframe(pd.DataFrame(temporary), hide_index=True, width="stretch")
                st.map(pd.DataFrame(temporary).rename(columns={"latitude":"lat","longitude":"lon"})[["lat","lon"]])
                master_lkk = load_master_lokasi_excel()
                anomalies = []
                if master_lkk is not None and not master_lkk.empty:
                    norm = lambda v: " ".join(str(v or "").strip().casefold().split())
                    for pt in temporary:
                        rows = master_lkk.loc[(master_lkk["Nama Warkop / LKK"].map(norm)==norm(pt["lkk_name"])) &
                            (master_lkk["Kecamatan"].map(norm)==norm(pt["kecamatan"]))]
                        if len(rows)==1:
                            m = rows.iloc[0]
                            try:
                                dist = _lkk_distance_m(float(pt["latitude"]),float(pt["longitude"]),float(m["Latitude"]),float(m["Longitude"]))
                                anomalies.append({"LKK":pt["lkk_name"],"Kecamatan":pt["kecamatan"],
                                    "Jarak_Master_m":round(dist,1),"Anomali_100m":dist>100,
                                    "Status":pt["validation_status"]})
                            except (ValueError,TypeError):
                                continue
                if anomalies:
                    st.markdown("**Selisih titik operasional terhadap master (lebih dari 100 m = anomali)**")
                    st.dataframe(pd.DataFrame(anomalies), hide_index=True, width="stretch")
            else:
                st.info("Belum ada titik sementara")
        except Exception as exc:
            st.warning("Titik sementara belum dapat ditampilkan: " + str(exc))

    render_admin_supervisor_action_cleanup()


def render_admin_locations():
    st.markdown("## 📍 Entry & Pengaturan Warkop Wajib / Tidak Wajib Kunjung")
    st.caption("Selaras dengan **Jadwal SPG**: pilih tanggal & jadwal aktif (Team — Kota / Sektor Kecamatan) untuk melihat daftar warkop yang bisa dikunjungi lalu tentukan mana yang **Wajib Kunjung** dan **Opsional**.")

    _lkk_render_corrected_download()

    df_lokasi_excel = load_master_lokasi_excel()
    status_map_current = load_warkop_visit_status_map()
    df_warkop_view = build_warkop_status_dataframe(df_lokasi_excel, status_map_current)

    c_stat1, c_stat2, c_stat3 = st.columns(3)
    jml_wajib = int((df_warkop_view["Status Kunjungan"] == VISIT_STATUS_WAJIB).sum()) if not df_warkop_view.empty else 0
    jml_tidak_wajib = int((df_warkop_view["Status Kunjungan"] == VISIT_STATUS_TIDAK_WAJIB).sum()) if not df_warkop_view.empty else 0
    with c_stat1:
        st.metric("Total Titik Warkop / LKK", len(df_warkop_view))
    with c_stat2:
        st.metric("🔒 Wajib Kunjung", jml_wajib)
    with c_stat3:
        st.metric("🔓 Opsional", jml_tidak_wajib)

    (
        tab_wrk_jadwal,
        tab_wrk_add,
        tab_wrk_manage,
        tab_wrk_audit,
        tab_wrk_excel,
        tab_wrk_validasi,
    ) = st.tabs(
        [
            "🗓️ Pengaturan per Jadwal SPG",
            "➕ Tambah Warkop Baru",
            "✏️ Kelola Warkop Aktif",
            "🗺️ Kontrol Geotag vs Poligon",
            "📥 Download / Upload Excel",
            "📍 Validasi Koordinat",
        ]
    )

    with tab_wrk_validasi:
        render_admin_lkk_followup()

    with tab_wrk_jadwal:
        st.markdown("#### Pilih Tanggal & Jadwal SPG Aktif")
        st.caption("Menampilkan jadwal SPG pada tanggal terpilih beserta daftar warkop pada wilayah/sektor kecamatan jadwal tersebut.")

        default_sched_date = (datetime.utcnow() + timedelta(hours=7)).date()
        selected_sched_date = st.date_input(
            "Tanggal Jadwal SPG",
            value=default_sched_date,
            key="wrk_sched_date",
        )

        sched_slots_today = get_scheduled_slots_for_date(selected_sched_date)
        all_sched_slots = get_scheduled_slots_for_date(None)

        if not sched_slots_today:
            st.warning(
                f"Tidak ada jadwal SPG aktif pada tanggal **{selected_sched_date.strftime('%d %b %Y')}**. "
                "Anda dapat memilih jadwal dari tanggal lain di bawah atau menambahkan jadwal pada menu **Entry & Jadwal SPG**."
            )
            active_slot_pool = all_sched_slots
        else:
            active_slot_pool = sched_slots_today

        if active_slot_pool:
            slot_labels = [
                f"{s['tanggal_str']} — {s['team']} | Wilayah / Sektor: {s['kota']} — {s['kecamatan']}"
                for s in active_slot_pool
            ]
            selected_slot_idx = st.selectbox(
                "Jadwal SPG Aktif",
                options=range(len(slot_labels)),
                format_func=lambda i: slot_labels[i],
                key="wrk_sched_slot_select",
            )
            chosen_slot = active_slot_pool[selected_slot_idx]
            slot_kota = chosen_slot["kota"]
            slot_kec = chosen_slot["kecamatan"]
            slot_team = chosen_slot["team"]
            slot_tgl_str = chosen_slot["tanggal_str"]

            st.info(
                f"📅 **Jadwal Terpilih:** **{slot_tgl_str}** • Team: **{slot_team}** • "
                f"Wilayah / Sektor: **{slot_kota} — {slot_kec}**"
            )

            sub_wrk_df = df_warkop_view[
                (df_warkop_view["Kota"].astype(str).str.strip().str.casefold() == slot_kota.strip().casefold())
                & (df_warkop_view["Kecamatan"].astype(str).str.strip().str.casefold() == slot_kec.strip().casefold())
            ].copy()

            all_wrk_names = sub_wrk_df["Nama Warkop / LKK"].tolist() if not sub_wrk_df.empty else []
            default_wajib_names = [
                r["Nama Warkop / LKK"]
                for _, r in sub_wrk_df.iterrows()
                if r["Status Kunjungan"] == VISIT_STATUS_WAJIB
            ] if not sub_wrk_df.empty else []

            if not all_wrk_names:
                st.warning(
                    f"Belum ada daftar warkop terdaftar untuk wilayah/sektor **{slot_kota} — {slot_kec}**. "
                    "Tambahkan warkop baru pada tab **Tambah Warkop Baru**."
                )
            else:
                with st.form("form_batch_status_warkop"):
                    st.markdown(f"#### List Warkop yang Bisa Dikunjungi ({slot_kota} — {slot_kec})")
                    st.caption(
                        f"Tersedia **{len(all_wrk_names)}** warkop pada sektor **{slot_kec}**. "
                        "Centang satu per satu warkop yang **Wajib Kunjung**; yang tidak dicentang otomatis menjadi **Opsional**."
                    )
                    checked_wajib = []
                    for idx, w in enumerate(all_wrk_names):
                        is_checked = st.checkbox(
                            w,
                            value=(w in default_wajib_names),
                            key=f"chk_wajib_{slot_kota}_{slot_kec}_{slot_tgl_str}_{idx}_{w}",
                        )
                        if is_checked:
                            checked_wajib.append(w)
                    opsional_preview = [w for w in all_wrk_names if w not in checked_wajib]
                    st.caption(
                        f"Ringkasan: **{len(checked_wajib)} Wajib Kunjung** • "
                        f"**{len(opsional_preview)} Opsional** "
                        f"({', '.join(opsional_preview) if opsional_preview else '-'})"
                    )
                    btn_save_batch = st.form_submit_button(
                        "💾 Simpan Status Wajib / Opsional Jadwal Ini",
                        type="primary",
                    )

                    if btn_save_batch:
                        wajib_set = {str(x).strip().casefold() for x in checked_wajib}
                        for _, r in sub_wrk_df.iterrows():
                            k_str = _warkop_status_key(r["Kota"], r["Kecamatan"], r["Nama Warkop / LKK"])
                            if str(r["Nama Warkop / LKK"]).strip().casefold() in wajib_set:
                                status_map_current[k_str] = VISIT_STATUS_WAJIB
                            else:
                                status_map_current[k_str] = VISIT_STATUS_TIDAK_WAJIB
                        if save_warkop_visit_status_map(status_map_current):
                            st.success(
                                f"✅ Status warkop untuk **{slot_team}** ({slot_kota} — {slot_kec}, {slot_tgl_str}) "
                                f"disimpan: **{len(checked_wajib)} Wajib Kunjung** & **{len(opsional_preview)} Opsional**."
                            )
                            st.rerun()
        else:
            st.info("Belum ada data jadwal pada `Jadwal SPG AA.xlsx`.")

    with tab_wrk_add:
        st.markdown("#### Tambah titik warkop / LKK baru")
        st.caption("Tentukan Kota, Kecamatan, Nama Warkop/LKK, Alamat, dan status Wajib Kunjung atau Opsional.")
        with st.form("form_tambah_lokasi_excel"):
            col_kota_input = st.selectbox("Kota / Kabupaten", options=["Surabaya", "Gresik"], key="add_l_kota")
            kec_geo_opts = get_geo_districts(col_kota_input)
            kec_existing_opts = sorted(
                df_warkop_view[df_warkop_view["Kota"].str.casefold() == col_kota_input.casefold()]["Kecamatan"]
                .dropna()
                .unique()
                .tolist()
            )
            kec_combined_opts = sorted(set(kec_geo_opts + kec_existing_opts))
            col_kec_select = st.selectbox(
                "Pilih Kecamatan (atau ketik manual di bawah)",
                options=[""] + kec_combined_opts,
                key="add_l_kec_select",
            )
            col_kec_input = st.text_input(
                "Kecamatan",
                value=col_kec_select,
                placeholder="Contoh: Tegalsari atau Sawahan",
                key="add_l_kec_input",
            )
            col_warkop_input = st.text_input("Nama Warkop / LKK", placeholder="Contoh: Warkop Barokah", key="add_l_warkop")
            col_alamat_input = st.text_input("Alamat Warkop", placeholder="Contoh: Jl. Ngagel Tirto No. 10", key="add_l_alamat")
            col_status_input = st.selectbox(
                "Status Kunjungan",
                options=VISIT_STATUS_OPTIONS,
                index=1,
                key="add_l_status",
                help="Pilih Wajib Kunjung untuk titik prioritas wajib, atau Opsional untuk titik non-wajib.",
            )
            btn_add_excel = st.form_submit_button("💾 Simpan Warkop Baru", type="primary")

            if btn_add_excel:
                kec_clean = col_kec_input.strip()
                wrk_clean = col_warkop_input.strip()
                if kec_clean and wrk_clean:
                    kota_col_name = next((c for c in df_lokasi_excel.columns if "kota" in c.lower()), "Kota")
                    kec_col_name = next((c for c in df_lokasi_excel.columns if "kec" in c.lower() or "wilayah" in c.lower()), "Kecamatan")
                    warkop_col_name = next((c for c in df_lokasi_excel.columns if "warkop" in c.lower() or "lkk" in c.lower() or "nama" in c.lower()), "Nama Warkop / LKK")
                    alamat_col_name = next((c for c in df_lokasi_excel.columns if "alamat" in c.lower() or "address" in c.lower()), "Alamat Warkop / LKK")

                    new_row = {
                        kota_col_name: col_kota_input,
                        kec_col_name: kec_clean,
                        warkop_col_name: wrk_clean,
                        alamat_col_name: col_alamat_input.strip() if col_alamat_input.strip() else "-",
                    }
                    df_lokasi_excel = pd.concat([df_lokasi_excel, pd.DataFrame([new_row])], ignore_index=True)
                    status_map_current[_warkop_status_key(col_kota_input, kec_clean, wrk_clean)] = col_status_input
                    if save_master_lokasi_excel(df_lokasi_excel) and save_warkop_visit_status_map(status_map_current):
                        st.success(f"✅ Warkop '{wrk_clean}' ({col_status_input}) berhasil disimpan!")
                        st.rerun()
                else:
                    st.warning("Mohon isi nama Kecamatan dan Nama Warkop/LKK.")

    with tab_wrk_manage:
        st.markdown("#### Kelola & edit data warkop aktif")
        st.caption(
            "Cari nama Warkop/LKK dengan mengetik beberapa huruf, lalu filter wilayah "
            "atau status. Daerah dan koordinat mengikuti data master."
        )
        if df_warkop_view.empty:
            st.info("Belum ada data warkop aktif.")
        else:
            manage_view = _build_warkop_management_view(
                df_lokasi_excel, df_warkop_view
            )
            col_f_k, col_f_kec, col_f_st, col_f_name = st.columns([1, 1, 1, 1.5])
            with col_f_k:
                f_kota_opts = ["Semua Kota"] + sorted(df_warkop_view["Kota"].unique().tolist())
                f_kota = st.selectbox("Filter Kota", options=f_kota_opts, key="wrk_manage_kota")
            df_after_kota = df_warkop_view if f_kota == "Semua Kota" else df_warkop_view[df_warkop_view["Kota"] == f_kota]
            with col_f_kec:
                f_kec_opts = ["Semua Kecamatan"] + sorted(df_after_kota["Kecamatan"].unique().tolist())
                f_kec = st.selectbox("Filter Kecamatan", options=f_kec_opts, key="wrk_manage_kec")
            with col_f_st:
                f_st = st.selectbox("Filter Status Kunjungan", options=["Semua Status"] + VISIT_STATUS_OPTIONS, key="wrk_manage_status")
            with col_f_name:
                f_name = st.text_input(
                    "Cari Nama Warkop / LKK",
                    placeholder="Ketik beberapa huruf...",
                    key="wrk_manage_name_search",
                )

            filtered_manage_df = (
                manage_view[manage_view["Kota"] == f_kota].copy()
                if f_kota != "Semua Kota"
                else manage_view.copy()
            )
            if f_kec != "Semua Kecamatan":
                filtered_manage_df = filtered_manage_df[filtered_manage_df["Kecamatan"] == f_kec]
            if f_st != "Semua Status":
                filtered_manage_df = filtered_manage_df[filtered_manage_df["Status Kunjungan"] == f_st]
            filtered_manage_df = _search_warkop_management_view(
                filtered_manage_df, f_name
            )

            st.markdown(f"**{len(filtered_manage_df)} titik warkop ditampilkan**")
            if filtered_manage_df.empty:
                st.info("Tidak ada Warkop/LKK yang cocok dengan pencarian dan filter.")
            else:
                edited_wrk_df = st.data_editor(
                    filtered_manage_df,
                    width="stretch",
                    hide_index=True,
                    disabled=["Daerah", "Latitude", "Longitude"],
                    column_config={
                        "Latitude": st.column_config.NumberColumn(
                            "Latitude", format="%.6f"
                        ),
                        "Longitude": st.column_config.NumberColumn(
                            "Longitude", format="%.6f"
                        ),
                        "Status Kunjungan": st.column_config.SelectboxColumn(
                            "Status Kunjungan",
                            options=VISIT_STATUS_OPTIONS,
                            required=True,
                        ),
                    },
                    key="editor_excel_warkop_terstruktur",
                )
                if st.button("💾 Simpan Perubahan Tabel Warkop", type="primary", key="btn_save_wrk_table"):
                    kota_col_name = next((c for c in df_lokasi_excel.columns if "kota" in c.lower()), "Kota")
                    kec_col_name = next((c for c in df_lokasi_excel.columns if "kec" in c.lower() or "wilayah" in c.lower()), "Kecamatan")
                    warkop_col_name = next((c for c in df_lokasi_excel.columns if "warkop" in c.lower() or "lkk" in c.lower() or "nama" in c.lower()), "Nama Warkop / LKK")
                    alamat_col_name = next((c for c in df_lokasi_excel.columns if "alamat" in c.lower() or "address" in c.lower()), "Alamat Warkop / LKK")

                    updated_lokasi = df_lokasi_excel.copy()
                    for _, er in edited_wrk_df.iterrows():
                        k_v = str(er.get("Kota", "")).strip()
                        kc_v = str(er.get("Kecamatan", "")).strip()
                        w_v = str(er.get("Nama Warkop / LKK", "")).strip()
                        a_v = str(er.get("Alamat Warkop / LKK", "-")).strip() or "-"
                        st_v = str(er.get("Status Kunjungan", VISIT_STATUS_WAJIB)).strip()
                        if not w_v:
                            continue
                        status_map_current[_warkop_status_key(k_v, kc_v, w_v)] = st_v
                        m_idx = updated_lokasi[
                            updated_lokasi[kec_col_name].astype(str).str.strip().str.casefold().eq(kc_v.casefold())
                            & updated_lokasi[warkop_col_name].astype(str).str.strip().str.casefold().eq(w_v.casefold())
                        ].index
                        if len(m_idx) > 0:
                            updated_lokasi.at[m_idx[0], kota_col_name] = k_v
                            updated_lokasi.at[m_idx[0], alamat_col_name] = a_v

                    if save_master_lokasi_excel(updated_lokasi) and save_warkop_visit_status_map(status_map_current):
                        st.success("✅ Perubahan data warkop dan status Wajib / Opsional berhasil disimpan!")
                        st.rerun()

    with tab_wrk_audit:
        st.markdown("#### Kontrol Koordinat Warkop/LKK terhadap Poligon Kecamatan")
        st.caption(
            "Memeriksa apakah setiap koordinat berada di dalam poligon kecamatan "
            "yang tercatat. Jika berada di luar, tabel menunjukkan poligon lain "
            "yang mencakup titik tersebut bila ditemukan."
        )
        audit_df = build_warkop_polygon_audit_dataframe(df_lokasi_excel)
        if audit_df.empty:
            st.info("Belum ada data Warkop/LKK untuk diperiksa.")
        else:
            outside_count = int(
                audit_df["Hasil Poligon"].eq("Di luar poligon sektor").sum()
            )
            invalid_count = int(
                audit_df["Hasil Poligon"].eq("Koordinat tidak valid").sum()
            )
            missing_polygon_count = int(
                audit_df["Hasil Poligon"]
                .eq("Poligon kecamatan tidak ditemukan")
                .sum()
            )
            needs_review = audit_df.loc[
                audit_df["Hasil Poligon"].ne("Sesuai poligon")
            ]
            metric_columns = st.columns(3)
            metric_columns[0].metric("Total titik", f"{len(audit_df):,}")
            metric_columns[1].metric(
                "Sesuai poligon",
                f"{len(audit_df) - len(needs_review):,}",
            )
            metric_columns[2].metric(
                "Perlu diperiksa",
                f"{len(needs_review):,}",
            )
            if outside_count or invalid_count or missing_polygon_count:
                st.caption(
                    f"Di luar sektor: {outside_count:,} • Koordinat tidak valid: "
                    f"{invalid_count:,} • Poligon tidak ditemukan: "
                    f"{missing_polygon_count:,}"
                )
            display_choice = st.radio(
                "Tampilkan data",
                options=["Perlu diperiksa", "Semua titik"],
                horizontal=True,
                key="warkop_polygon_audit_filter",
            )
            display_df = (
                audit_df
                if display_choice == "Semua titik"
                else needs_review
            )
            if display_df.empty:
                st.success("Semua koordinat Warkop/LKK sesuai dengan poligon sektornya.")
            else:
                st.dataframe(
                    display_df,
                    width="stretch",
                    hide_index=True,
                    column_config={
                        "Lihat di peta": st.column_config.LinkColumn(
                            "Lihat di peta",
                            display_text="Buka Maps 📍",
                        )
                    },
                )

    with tab_wrk_excel:
        st.markdown("#### Unduh dan unggah daftar warkop & status kunjungan melalui Excel")
        st.caption("Download seluruh data master warkop, termasuk koordinat tervalidasi, beserta kolom `Status Kunjungan`; edit di Excel lalu unggah kembali.")
        df_warkop_export = df_lokasi_excel.copy()
        df_warkop_export["Status Kunjungan"] = [
            get_warkop_visit_status(
                row["Kota"],
                row["Kecamatan"],
                row["Nama Warkop / LKK"],
                status_map_current,
            )
            for _, row in df_warkop_export.iterrows()
        ]
        wrk_export_buf = BytesIO()
        with pd.ExcelWriter(wrk_export_buf, engine="openpyxl") as writer:
            df_warkop_export.to_excel(
                writer,
                index=False,
                sheet_name="Data LKK Rapih",
            )

        st.download_button(
            "⬇️ Download Master Warkop & Status Kunjungan (.xlsx)",
            data=wrk_export_buf.getvalue(),
            file_name="Master WarkopLKK Status.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
            key="download_master_warkop_status_xlsx",
        )

        uploaded_wrk_file = st.file_uploader(
            "Pilih file Excel warkop untuk diunggah",
            type=["xlsx"],
            key="upload_master_warkop_xlsx",
        )
        if uploaded_wrk_file is not None:
            try:
                df_up_wrk = normalize_location_master_columns(
                    pd.read_excel(uploaded_wrk_file)
                )
                st.dataframe(df_up_wrk.head(20), width="stretch", hide_index=True)
                if st.button("Ganti Master Warkop dengan File Excel Ini", type="primary", key="btn_confirm_up_wrk"):
                    c_k = next((c for c in df_up_wrk.columns if "kota" in c.lower()), None) or "Kota"
                    c_kc = next((c for c in df_up_wrk.columns if "kec" in c.lower() or "wilayah" in c.lower()), None) or "Kecamatan"
                    c_w = next((c for c in df_up_wrk.columns if "warkop" in c.lower() or "lkk" in c.lower() or "nama" in c.lower()), None) or "Nama Warkop / LKK"
                    c_a = next((c for c in df_up_wrk.columns if "alamat" in c.lower() or "address" in c.lower()), None) or "Alamat Warkop / LKK"
                    c_s = next((c for c in df_up_wrk.columns if "status" in c.lower() or "wajib" in c.lower()), None)

                    df_to_save_wrk = df_up_wrk.drop(
                        columns=[c_s] if c_s else [],
                        errors="ignore",
                    )
                    new_status_map = {}
                    for _, r in df_up_wrk.iterrows():
                        k_val = str(r.get(c_k, "Surabaya")).strip()
                        kc_val = str(r.get(c_kc, "")).strip()
                        w_val = str(r.get(c_w, "")).strip()
                        if not w_val:
                            continue
                        raw_st = str(r.get(c_s, VISIT_STATUS_WAJIB) if c_s else VISIT_STATUS_WAJIB).strip()
                        st_val = VISIT_STATUS_TIDAK_WAJIB if ("tidak" in raw_st.casefold() or "opsional" in raw_st.casefold()) else VISIT_STATUS_WAJIB
                        new_status_map[_warkop_status_key(k_val, kc_val, w_val)] = st_val

                    if save_master_lokasi_excel(df_to_save_wrk) and save_warkop_visit_status_map(new_status_map):
                        st.success("✅ Master Warkop dan status Wajib / Opsional berhasil diperbarui dari Excel!")
                        st.rerun()
            except Exception as exc:
                st.error(f"Gagal membaca file Excel warkop: {exc}")

    st.markdown("---")
    if st.button("⬅️ Kembali ke Dashboard", key="btn_back_master_lokasi"):
        st.session_state["admin_view"] = "Dashboard"
        st.rerun()
    st.stop()
