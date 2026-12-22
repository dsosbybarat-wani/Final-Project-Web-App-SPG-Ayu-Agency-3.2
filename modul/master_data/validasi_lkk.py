

def render_admin_lkk_mismatch():
    import pydeck as pdk
    if not st.session_state.get("admin_logged_in"):
        return
    try:
        reports = _lkk_validation_request("lkk_validation_reports", params={
            "select": "*,lkk_validation_reviews(*)", "issue_type": "neq.NEW_LKK",
            "order": "reported_at.desc", "limit": "500"})
    except Exception as exc:
        st.warning(str(exc))
        return

    counts = st.columns(4)
    for col, (label, group) in zip(counts, (
            ("Menunggu", ("PENDING",)), ("Dalam proses", ("IN_REVIEW",)),
            ("Perlu bukti", ("NEED_EVIDENCE",)), ("Selesai", ("APPROVED", "REJECTED", "CLOSED")))):
        col.metric(label, sum(r["status"] in group for r in reports))
    if not reports:
        st.info("Belum ada laporan titik tidak sesuai.")
        return

    c1, c2, c3 = st.columns(3)
    f_status = c1.selectbox("Filter status", ["Semua"] + list(_LKK_REPORT_LABEL),
                            format_func=lambda v: _LKK_REPORT_LABEL.get(v, v), key="lkk_f_status")
    f_warkop = c2.selectbox("Filter Warkop", ["Semua"] + sorted({r["lkk_name"] for r in reports}), key="lkk_f_warkop")
    period = c3.date_input("Filter tanggal", value=(), key="lkk_f_period")
    day = lambda r: pd.to_datetime(r["reported_at"], utc=True).tz_convert("Asia/Jakarta").date()
    shown = [r for r in reports
             if f_status in ("Semua", r["status"]) and f_warkop in ("Semua", r["lkk_name"])
             and (len(period) != 2 or period[0] <= day(r) <= period[1])]
    if not shown:
        st.info("Tidak ada laporan yang cocok dengan filter.")
        return
    st.dataframe(pd.DataFrame([{
        "Tanggal": _lkk_wib(r["reported_at"]), "Warkop": r["lkk_name"],
        "Supervisi": r.get("supervisor_name"), "Jarak (m)": r.get("distance_m"),
        "Status": _LKK_REPORT_LABEL.get(r["status"], r["status"])} for r in shown]), hide_index=True)

    by_id = {r["id"]: r for r in shown}
    report = by_id[st.selectbox("Pilih laporan untuk diperiksa", list(by_id), key="lkk_pick",
        format_func=lambda i: f"{by_id[i]['lkk_name']} | {_lkk_wib(by_id[i]['reported_at'])} | {i[:8]}")]
    rid = report["id"]
    history = sorted(report.get("lkk_validation_reviews") or [],
                     key=lambda v: pd.to_datetime(v["reviewed_at"], utc=True))
    st.markdown("#### 🔎 Detail pemeriksaan")
    st.write({
        "Warkop": report["lkk_name"], "Kecamatan": report["kecamatan"],
        "Pelapor": report.get("supervisor_name"), "Team": report.get("team_name"),
        "Jenis masalah": _LKK_ISSUES.get(report.get("issue_type"), report.get("issue_type")),
        "Catatan Supervisi": _lkk_unpack_note(report.get("supervisor_note"))[0],
        "Jarak ke master (m)": report.get("distance_m"),
        "Akurasi GPS (m)": report.get("gps_accuracy_m"),
        "Status laporan": _LKK_REPORT_LABEL.get(report["status"], report["status"]),
        "Status master": _LKK_MASTER_LABEL.get(history[-1]["master_validation_status"]) if history else _LKK_MASTER_LABEL["UNVERIFIED"],
    })

    _, usul_nama, usul_alamat = _lkk_unpack_note(report.get("supervisor_note"))
    if usul_nama:
        st.info(f"**Usulan nama:** {usul_nama}\n\n**Usulan alamat:** {usul_alamat}")

    points = [{"nama": "GPS laporan Supervisi", "lat": report["gps_latitude"],
               "lon": report["gps_longitude"], "color": [30, 110, 255]}]
    if report.get("master_latitude") is not None and report.get("master_longitude") is not None:
        points.append({"nama": "Master Warkop", "lat": report["master_latitude"],
                       "lon": report["master_longitude"], "color": [110, 110, 110]})
    if history and history[-1].get("proposed_latitude") is not None:
        points.append({"nama": "Usulan koordinat baru", "lat": history[-1]["proposed_latitude"],
                       "lon": history[-1]["proposed_longitude"], "color": [20, 160, 70]})
    layers = [pdk.Layer("ScatterplotLayer", points, get_position="[lon, lat]", get_fill_color="color",
                        get_radius=6, radius_min_pixels=5, radius_max_pixels=8, pickable=True)]
    if len(points) > 1 and points[1]["nama"] == "Master Warkop":
        layers.insert(0, pdk.Layer("LineLayer", [{"a": [points[1]["lon"], points[1]["lat"]],
                                                  "b": [points[0]["lon"], points[0]["lat"]]}],
                                   get_source_position="a", get_target_position="b",
                                   get_color=[230, 120, 20], get_width=2))
    distance = float(report.get("distance_m") or 0)
    zoom = 17 if distance < 100 else 16 if distance < 300 else 15 if distance < 700 else 14 if distance < 1500 else 12
    st.pydeck_chart(pdk.Deck(layers=layers, map_style=None, tooltip={"text": "{nama}"},
        initial_view_state=pdk.ViewState(latitude=sum(p["lat"] for p in points) / len(points),
                                         longitude=sum(p["lon"] for p in points) / len(points), zoom=zoom)))
    st.caption("⚪ Master · 🔵 GPS laporan · 🟢 Usulan. Garis menunjukkan jarak lurus, bukan rute.")

    if report["status"] in _LKK_OPEN_STATUS:
        st.markdown("#### ✅ Keputusan validasi")
        decision = st.selectbox("Status laporan", ["IN_REVIEW", "NEED_EVIDENCE", "APPROVED", "REJECTED"],
                                format_func=_LKK_REPORT_LABEL.get, key=f"lkk_dec_{rid}")
        allowed = {"APPROVED": ["INCORRECT"], "REJECTED": ["VERIFIED", "NEEDS_REVIEW"]}.get(decision, ["NEEDS_REVIEW"])
        master_status = st.selectbox("Status master", allowed, format_func=_LKK_MASTER_LABEL.get,
                                     key=f"lkk_master_{rid}_{decision}")
        note = st.text_area("Catatan Admin (wajib)", key=f"lkk_note_{rid}")
        lat = lon = None
        if decision == "APPROVED" and report.get("issue_type") not in _LKK_NON_COORD and st.checkbox("Sertakan usulan koordinat baru", key=f"lkk_prop_{rid}"):
            a, b = st.columns(2)
            lat = a.number_input("Latitude usulan", -90.0, 90.0, float(report["gps_latitude"]), format="%.6f", key=f"lkk_lat_{rid}")
            lon = b.number_input("Longitude usulan", -180.0, 180.0, float(report["gps_longitude"]), format="%.6f", key=f"lkk_lon_{rid}")
        if st.button("💾 Simpan Pemeriksaan", type="primary", key=f"lkk_save_{rid}"):
            if not note.strip():
                st.error("Catatan wajib diisi.")
            else:
                admin = str(st.session_state.get("admin_name") or st.session_state.get("username") or "Admin")
                try:
                    _lkk_review_mismatch_rpc(report, decision, master_status, admin, note.strip(), lat, lon)
                except Exception as exc:
                    st.error(str(exc))
                else:
                    st.rerun()

    _lkk_render_apply_correction(report, history)

    st.markdown("#### 📜 Riwayat validasi")
    if not history:
        st.caption("Belum ada pemeriksaan.")
    else:
        st.dataframe(pd.DataFrame([{
            "Waktu": _lkk_wib(v["reviewed_at"]), "Admin": v.get("admin_name"),
            "Status laporan": _LKK_REPORT_LABEL.get(v.get("new_status"), v.get("new_status")),
            "Status master": _LKK_MASTER_LABEL.get(v.get("master_validation_status")),
            "Catatan": v.get("review_note")} for v in history]), hide_index=True)


def render_admin_lkk_validation():
    """Cek pengajuan LKK baru terhadap titik sekitar, lalu setujui ke master."""
    if not st.session_state.get("admin_logged_in"):
        return
    flash = st.session_state.pop("lkk_new_flash", None)
    if flash:
        st.success(flash)
    try:
        reports = _lkk_validation_request("lkk_validation_reports", params={
            "select": "*", "issue_type": "eq.NEW_LKK",
            "status": "in.(PENDING,IN_REVIEW,NEED_EVIDENCE,APPROVED)",
            "order": "reported_at.desc", "limit": "500"})
    except Exception as exc:
        st.warning(str(exc))
        return
    master = load_master_lokasi_excel()
    keys = {_lkk_master_key(a, b, c) for a, b, c in
            zip(master["Kota"], master["Kecamatan"], master["Nama Warkop / LKK"])}
    key_of = lambda r: _lkk_master_key(r["kota"], r["kecamatan"], r["lkk_name"])
    # APPROVED yang sudah masuk master tidak perlu ditampilkan lagi.
    reports = [r for r in reports if r["status"] != "APPROVED" or key_of(r) not in keys]
    if not reports:
        st.info("Tidak ada pengajuan yang menunggu.")
        return

    by_id = {r["id"]: r for r in reports}
    report = by_id[st.selectbox(
        f"Pilih pengajuan ({len(reports)})", list(by_id), key="lkk_new_pick",
        format_func=lambda i: f"{by_id[i]['lkk_name']} | {by_id[i]['kecamatan']} | {_lkk_wib(by_id[i]['reported_at'])}")]
    rid = report["id"]
    note, _, alamat = _lkk_unpack_note(report.get("supervisor_note"))
    lat, lon = float(report["gps_latitude"]), float(report["gps_longitude"])
    st.write(f"**{report['lkk_name']}** — {alamat or '(alamat tidak tercatat)'}  \n"
             f"{report['kecamatan']}, {report['kota']} · {report.get('supervisor_name')} "
             f"(Team {report.get('team_name')}) · akurasi GPS ±{report.get('gps_accuracy_m') or '?'} m  \n"
             f"{_LKK_REPORT_LABEL.get(report['status'], report['status'])}. {note}")

    radius = st.selectbox("Radius cek titik sekitar (meter)", [100, 250, 500, 1000], index=1,
                          key="lkk_new_radius")
    norm = lambda v: " ".join(str(v or "").casefold().split())
    proposed = norm(report["lkk_name"])
    near, no_coord = [], 0
    for _, row in master.iterrows():
        p_lat = _normalize_map_coordinate(row.get("Latitude"), "latitude")
        p_lon = _normalize_map_coordinate(row.get("Longitude"), "longitude")
        similarity = SequenceMatcher(None, proposed, norm(row["Nama Warkop / LKK"]), autojunk=False).ratio()
        valid = math.isfinite(p_lat) and math.isfinite(p_lon) and (p_lat, p_lon) != (0.0, 0.0)
        distance = _lkk_distance_m(lat, lon, p_lat, p_lon) if valid else None
        similar = similarity >= 0.8 and norm(row["Kota"]) == norm(report["kota"])
        if not valid and norm(row["Kecamatan"]) == norm(report["kecamatan"]):
            no_coord += 1
        if similar or (distance is not None and distance <= radius):
            near.append({"Nama": row["Nama Warkop / LKK"], "Alamat": row.get("Alamat Warkop / LKK"),
                         "Kecamatan": row["Kecamatan"], "Jarak (m)": None if distance is None else round(distance),
                         "Kemiripan nama": f"{similarity:.0%}", "lat": p_lat, "lon": p_lon, "valid": valid})
    near.sort(key=lambda x: float("inf") if x["Jarak (m)"] is None else x["Jarak (m)"])

    points = [{"nama": report["lkk_name"], "status": "BARU", "lat": lat, "lon": lon}]
    points += [{"nama": f"{x['Nama']} ({x['Jarak (m)']} m)", "status": "MASTER", "lat": x["lat"], "lon": x["lon"]}
               for x in near if x["valid"]]
    for other in reports:
        if other["id"] != rid and other["status"] != "APPROVED":
            o_lat, o_lon = float(other["gps_latitude"]), float(other["gps_longitude"])
            if _lkk_distance_m(lat, lon, o_lat, o_lon) <= radius:
                points.append({"nama": other["lkk_name"], "status": "PENGAJUAN LAIN",
                               "lat": o_lat, "lon": o_lon})
    st.caption("🟠 Pengajuan ini · 🔵 Master · 🟣 Pengajuan lain. Ketuk titik untuk melihat nama.")
    _lkk_points_map(points, None, f"lkk_new_map_{rid}_{radius}")
    if near:
        st.dataframe(pd.DataFrame(near).drop(columns=["lat", "lon", "valid"]), hide_index=True, width="stretch")
    else:
        st.info(f"Tidak ada titik master dalam radius {radius} m atau bernama mirip.")
    if no_coord:
        st.caption(f"{no_coord} titik di kecamatan ini belum punya koordinat, jadi tidak ikut dicek jaraknya.")

    exists = key_of(report) in keys
    if exists:
        st.error("Nama ini sudah ada di master pada kecamatan yang sama (double). Tolak pengajuan ini.")
    admin = str(st.session_state.get("admin_name") or st.session_state.get("username") or "Admin")
    decision = "APPROVED"
    reason = "Disetujui setelah cek titik sekitar"
    if report["status"] != "APPROVED":
        options = ["REJECTED", "NEED_EVIDENCE", "IN_REVIEW"]
        if not exists:
            options.insert(0, "APPROVED")
        decision = st.radio("Keputusan", options, format_func=_LKK_REPORT_LABEL.get,
                            horizontal=True, key=f"lkk_new_dec_{rid}")
        reason = st.text_area("Catatan Admin (wajib jika tidak disetujui)", key=f"lkk_new_note_{rid}").strip() \
            or (reason if decision == "APPROVED" else "")
    elif exists:
        return
    approve = decision == "APPROVED"
    sure = not approve or st.checkbox("Sudah saya cek: bukan titik double / kembar", key=f"lkk_new_sure_{rid}")
    label = "✅ Setujui & tambahkan ke master" if approve else "💾 Simpan keputusan"
    if not st.button(label, type="primary", disabled=not sure, key=f"lkk_new_btn_{rid}"):
        return
    if not reason:
        st.error("Catatan wajib diisi.")
        return
    try:
        if report["status"] != "APPROVED":
            _lkk_review_rpc(report, decision, admin, reason)
        if approve:
            _lkk_apply_approved_master({**report, "status": "APPROVED"}, admin)
            status = note.rpartition("Status: ")[2].strip()
            if status in VISIT_STATUS_OPTIONS:
                status_map = load_warkop_visit_status_map()
                status_map[_warkop_status_key(report["kota"], report["kecamatan"], report["lkk_name"])] = status
                save_warkop_visit_status_map(status_map)
    except Exception as exc:
        st.error(str(exc))
        return
    st.session_state["lkk_new_flash"] = (
        f"{report['lkk_name']} ditambahkan ke master." if approve else "Keputusan tersimpan.")
    if not approve or trigger_auto_supabase_backup("Master Warkop"):
        st.rerun()

ADMIN_PAGES = {
    "Master_Akses": lambda: render_admin_access(),
    "Log_Perubahan_Jadwal": lambda: render_schedule_audit(),
    "Hari_Ini": lambda: render_admin_today_schedule(),
    "Leaderboard_SPG": lambda: render_admin_spg_leaderboard(),
    "Pengaturan_Geotag": lambda: render_admin_geotag(),
    "Master_Nama_Team": lambda: render_admin_team_names(),
    "Master_Plat": lambda: render_admin_vehicles(),
    "Master_Team": lambda: render_admin_team_brands(),
    "Master_SPG": lambda: render_admin_spgs(),
    "Master_Brand": lambda: render_admin_brands_targets(),
    "Master_Harga": lambda: render_admin_prices(),
    "Master_Fee": lambda: render_admin_fee_master(),
    "Master_Management_Fee": lambda: render_admin_management_fee_master(),
    "Master_Lokasi": lambda: render_admin_locations(),
    "Master_Jadwal_Excel": lambda: render_admin_schedule(),
    "Cross_Check_Omset_SPG": lambda: render_admin_spg_sales_schedule_crosscheck(),
    "Analitik": lambda: render_admin_analytics(),
    "Peta_Rute": lambda: render_admin_map(),
    "Master_Laporan": lambda: render_admin_records(),
    "Supabase_SQL": lambda: render_admin_sql_editor(),
    "Upload_Penjualan": lambda: render_admin_upload_sales(),
    "Upload_Supervisi": lambda: render_admin_upload_supervisi(),
    "Upload_Data": lambda: render_admin_upload_data(),
    "Data_Backup": lambda: render_admin_data_backup(),
    "Evaluasi_Budget": lambda: _render_admin_budget_evaluation(),
}

ADMIN_EVALUATION_CATEGORIES = {
    "Evaluasi_Personal": ("personal", "Evaluasi Personal"),
    "Evaluasi_Team": ("team", "Evaluasi Team"),
    "Evaluasi_Market": ("market", "Evaluasi Market"),
}
