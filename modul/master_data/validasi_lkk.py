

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


def _lkk_prepare_master_changes_for_report_deletion(report, report_history=()):
    delete_new_lkk = (
        report.get("issue_type") == "NEW_LKK"
        and report.get("status") == "APPROVED"
    )
    applied_history = [
        row for row in report_history
        if row.get("application_status") == "APPLIED"
    ]
    if not delete_new_lkk and not applied_history:
        return {}, {}

    normalize = lambda value: " ".join(str(value or "").strip().casefold().split())
    master = load_master_lokasi_excel(apply_corrections=False)
    new_contents = {}
    original_contents = {}
    master_changed = False

    if delete_new_lkk:
        mask = (
            master["Kota"].map(normalize).eq(normalize(report.get("kota")))
            & master["Kecamatan"].map(normalize).eq(normalize(report.get("kecamatan")))
            & master["Nama Warkop / LKK"].map(normalize).eq(normalize(report.get("lkk_name")))
        )
        matching = master.index[mask]
        if len(matching) > 1:
            raise RuntimeError("Nama LKK baru ditemukan lebih dari sekali di master; tidak dihapus.")
        if len(matching) == 1:
            master = master.drop(index=matching[0])
            master_changed = True
    elif applied_history:
        required = {"Kota", "Kecamatan", "Nama Warkop / LKK", "Latitude", "Longitude"}
        if master.empty or not required.issubset(master.columns):
            raise RuntimeError(
                "Master Warkop tidak dapat diverifikasi; riwayat koreksi tidak dihapus."
            )
        lkk_id = str(report.get("lkk_id") or applied_history[0].get("lkk_id") or "")
        keys = [
            _lkk_master_key(city, district, name)
            for city, district, name in zip(
                master["Kota"], master["Kecamatan"], master["Nama Warkop / LKK"]
            )
        ]
        matching = master.index[[key == lkk_id for key in keys]]
        if len(matching) != 1:
            raise RuntimeError(
                "Titik koreksi tidak ditemukan secara unik di master; riwayat tidak dihapus."
            )

        import math

        idx = matching[0]
        latitude = _normalize_map_coordinate(master.at[idx, "Latitude"], "latitude")
        longitude = _normalize_map_coordinate(master.at[idx, "Longitude"], "longitude")
        for row in sorted(
            applied_history,
            key=lambda item: str(item.get("applied_at") or ""),
            reverse=True,
        ):
            if row.get("old_latitude") is None or row.get("old_longitude") is None:
                raise RuntimeError(
                    "Koordinat sebelum koreksi tidak tersedia; riwayat tidak dihapus."
                )
            if row.get("new_latitude") is None or row.get("new_longitude") is None:
                raise RuntimeError(
                    "Koordinat hasil koreksi tidak tersedia; riwayat tidak dihapus."
                )
            old_latitude = float(row["old_latitude"])
            old_longitude = float(row["old_longitude"])
            new_latitude = float(row["new_latitude"])
            new_longitude = float(row["new_longitude"])
            if not all(map(math.isfinite, (
                latitude, longitude, old_latitude, old_longitude,
                new_latitude, new_longitude,
            ))):
                raise RuntimeError(
                    "Koordinat master atau riwayat tidak valid; riwayat tidak dihapus."
                )
            if (
                abs(latitude - new_latitude) < 1e-6
                and abs(longitude - new_longitude) < 1e-6
            ):
                latitude, longitude = old_latitude, old_longitude
                master.at[idx, "Latitude"] = latitude
                master.at[idx, "Longitude"] = longitude
                master_changed = True

    if master_changed:
        path = MASTER_LOKASI_FILE
        with open(path, "rb") as source:
            original_contents[path] = source.read()
        updated_master = location_master_for_storage(master)
        buffer = BytesIO()
        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            updated_master.to_excel(writer, index=False, sheet_name="Data LKK Rapih")
        new_contents[path] = buffer.getvalue()

    status_map = load_warkop_visit_status_map()
    status_key = _warkop_status_key(
        report.get("kota"), report.get("kecamatan"), report.get("lkk_name")
    )
    if status_key in status_map:
        path = WARKOP_VISIT_STATUS_FILE
        with open(path, "rb") as source:
            original_contents[path] = source.read()
        status_map.pop(status_key)
        new_contents[path] = json.dumps(
            status_map, ensure_ascii=False, indent=2
        ).encode("utf-8")

    return new_contents, original_contents


def _lkk_delete_report_blocker(report, report_history):
    if report.get("issue_type") == "NEW_LKK" and report.get("status") == "APPROVED":
        related = _lkk_validation_request("lkk_validation_reports", params={
            "select": "id",
            "id": "neq." + str(report["id"]),
            "kota": "eq." + str(report.get("kota") or ""),
            "kecamatan": "eq." + str(report.get("kecamatan") or ""),
            "lkk_name": "eq." + str(report.get("lkk_name") or ""),
            "limit": "1",
        })
        if related:
            return (
                "Ada laporan Supervisi lain untuk titik ini. Hapus laporan terkait "
                "terlebih dahulu sebelum menghapus titik dari master."
            )
    applied = [
        row for row in report_history
        if row.get("application_status") == "APPLIED"
    ]
    for row in applied:
        latest = _lkk_validation_request("lkk_coordinate_history", params={
            "select": "report_id,applied_at",
            "lkk_id": "eq." + str(row.get("lkk_id") or report.get("lkk_id") or ""),
            "application_status": "eq.APPLIED",
            "order": "applied_at.desc",
            "limit": "1",
        })
        if not latest:
            return "Koreksi koordinat terbaru tidak dapat diverifikasi; penghapusan diblokir."
        if latest and str(latest[0].get("report_id") or "") != str(report["id"]):
            return (
                "Ada koreksi koordinat yang lebih baru untuk titik ini. "
                "Hapus koreksi terbaru terlebih dahulu agar urutan koordinat tetap benar."
            )
    return ""


def _lkk_delete_supervisor_report(report, report_history):
    if not st.session_state.get("admin_logged_in"):
        raise PermissionError("Mode Admin diperlukan.")
    report_history = _lkk_validation_request("lkk_coordinate_history", params={
        "select": (
            "id,lkk_id,report_id,old_latitude,old_longitude,"
            "new_latitude,new_longitude,application_status,applied_at"
        ),
        "report_id": "eq." + str(report["id"]),
        "order": "applied_at.desc",
    })
    blocker = _lkk_delete_report_blocker(report, report_history)
    if blocker:
        raise RuntimeError(blocker)

    new_contents, original_contents = _lkk_prepare_master_changes_for_report_deletion(
        report, report_history
    )
    restore_master_coordinates = (
        report.get("issue_type") != "NEW_LKK"
        and MASTER_LOKASI_FILE in new_contents
    )
    if new_contents:
        restore_files_with_rollback(new_contents)
        st.cache_data.clear()

    try:
        result = _lkk_admin_delete_supervisor_action(report["id"])
    except Exception as delete_error:
        try:
            remaining = _lkk_validation_request("lkk_validation_reports", params={
                "select": "id",
                "id": "eq." + str(report["id"]),
            })
        except Exception as verification_error:
            raise RuntimeError(
                "Status hapus belum dapat dipastikan. Perubahan master lokal sudah diterapkan; "
                "jangan ulangi sebelum memeriksa apakah laporan masih ada."
            ) from verification_error
        if remaining:
            if original_contents:
                restore_files_with_rollback(original_contents)
                st.cache_data.clear()
            raise delete_error
        result = {"deleted": True, "confirmed_after_retry": True}

    if not result.get("deleted") and not result.get("already_deleted"):
        if original_contents:
            restore_files_with_rollback(original_contents)
            st.cache_data.clear()
        raise RuntimeError("Supabase tidak mengonfirmasi penghapusan laporan.")
    if report.get("issue_type") == "NEW_LKK":
        try:
            result["deleted_local_locks"] = remove_locked_lkk_points_by_id(
                report.get("lkk_id")
            )
        except Exception as exc:
            result["lock_cleanup_error"] = str(exc)
    if restore_master_coordinates:
        result["restored_master_coordinates"] = True
    st.cache_data.clear()
    _lkk_fetch_corrections.clear()
    return result


def render_admin_supervisor_action_cleanup():
    if not st.session_state.get("admin_logged_in"):
        return

    with st.expander("🧹 Undo / Hapus Tindakan Supervisi", expanded=False):
        st.warning(
            "Penghapusan bersifat permanen: laporan, review Admin, dan riwayat koordinat "
            "terkait di Supabase akan dihapus. Untuk LKK baru yang sudah disetujui, "
            "baris master, status kunjungan, dan lock terkait juga dihapus. "
            "Data transaksi lama tidak ikut dihapus."
        )
        reports_load_failed = False
        try:
            reports = _lkk_validation_request("lkk_validation_reports", params={
                "select": "*",
                "order": "reported_at.desc",
                "limit": "500",
            })
        except Exception as exc:
            st.error(f"Daftar tindakan Supervisi tidak dapat dimuat: {exc}")
            reports = []
            reports_load_failed = True

        if reports:
            by_id = {str(report["id"]): report for report in reports}
            report_id = st.selectbox(
                "Pilih tindakan Supervisi",
                list(by_id),
                key="admin_lkk_delete_report",
                format_func=lambda value: (
                    f"{_lkk_wib(by_id[value].get('reported_at'))} · "
                    f"{by_id[value].get('lkk_name', 'LKK')} · "
                    f"{by_id[value].get('issue_type', 'Laporan')} · "
                    f"{_LKK_REPORT_LABEL.get(by_id[value].get('status'), by_id[value].get('status'))} · "
                    f"{by_id[value].get('supervisor_name', 'Supervisi')}"
                ),
            )
            report = by_id[report_id]
            st.write({
                "Warkop/LKK": report.get("lkk_name"),
                "Jenis": report.get("issue_type"),
                "Status": report.get("status"),
                "Supervisi": report.get("supervisor_name"),
                "Catatan": report.get("supervisor_note"),
            })
            try:
                report_history = _lkk_validation_request("lkk_coordinate_history", params={
                    "select": (
                        "id,lkk_id,report_id,old_latitude,old_longitude,"
                        "new_latitude,new_longitude,application_status,applied_at"
                    ),
                    "report_id": "eq." + str(report_id),
                    "order": "applied_at.desc,id.desc",
                })
                blocker = _lkk_delete_report_blocker(report, report_history)
            except Exception as exc:
                report_history = []
                blocker = f"Riwayat koordinat tidak dapat diverifikasi; penghapusan diblokir: {exc}"
            if report_history:
                st.dataframe(pd.DataFrame([{
                    "Status": row.get("application_status"),
                    "Koordinat sebelum": (
                        f"{row.get('old_latitude')}, {row.get('old_longitude')}"
                    ),
                    "Koordinat sesudah": (
                        f"{row.get('new_latitude')}, {row.get('new_longitude')}"
                    ),
                    "Diterapkan": _lkk_wib(row.get("applied_at")),
                } for row in report_history]), hide_index=True)
            if blocker:
                st.error(blocker)
            confirmed = st.checkbox(
                "Saya memahami bahwa tindakan dan seluruh riwayat terkait akan dihapus permanen.",
                key=f"admin_lkk_delete_confirm_{report_id}",
            )
            if st.button(
                "🗑️ Hapus tindakan Supervisi ini",
                type="primary",
                disabled=not confirmed or bool(blocker),
                key=f"admin_lkk_delete_button_{report_id}",
            ):
                try:
                    delete_result = _lkk_delete_supervisor_report(report, report_history)
                except Exception as exc:
                    st.error(f"Penghapusan gagal: {exc}")
                else:
                    backup_ok = trigger_auto_supabase_backup("Undo/Hapus tindakan Supervisi")
                    if delete_result.get("lock_cleanup_error"):
                        st.warning(
                            "Laporan sudah dihapus, tetapi lock lokal terkait belum dapat "
                            f"dibersihkan: {delete_result['lock_cleanup_error']}"
                        )
                    if not backup_ok:
                        st.warning(
                            "Tindakan sudah dihapus, tetapi snapshot backup Supabase belum "
                            "berhasil diperbarui. Periksa koneksi lalu gunakan Backup ke Supabase."
                        )
                    if backup_ok and not delete_result.get("lock_cleanup_error"):
                        message = "Tindakan Supervisi dan riwayat terkait berhasil dihapus."
                        if delete_result.get("restored_master_coordinates"):
                            message += " Koordinat master dikembalikan ke nilai sebelum koreksi."
                        st.success(message)
                    st.rerun()
        elif not reports_load_failed:
            st.info("Tidak ada laporan Supervisi yang dapat dihapus.")

        st.markdown("#### Hapus titik yang di-lock Supervisi")
        locked_data = load_locked_lkk_points()
        lock_history = locked_data.get(LOCKED_LKK_HISTORY_KEY)
        if not isinstance(lock_history, list) or not lock_history:
            st.info("Tidak ada riwayat titik lock Supervisi.")
            return
        lock_indices = [
            index for index, item in enumerate(lock_history)
            if isinstance(item, dict)
        ]
        if not lock_indices:
            st.warning("Riwayat lock tersedia tetapi formatnya tidak valid.")
            return
        lock_index = st.selectbox(
            "Pilih titik lock",
            lock_indices,
            key="admin_lkk_delete_lock",
            format_func=lambda index: (
                f"{lock_history[index].get('tanggal', '-')} · "
                f"{lock_history[index].get('team', '-')} · "
                f"{lock_history[index].get('warkop', '-')} · "
                f"{lock_history[index].get('kecamatan', '-')}"
            ),
        )
        selected_lock = lock_history[lock_index]
        lock_confirmed = st.checkbox(
            "Saya memahami riwayat lock ini dan lock aktif yang sama akan dihapus.",
            key=f"admin_lkk_delete_lock_confirm_{lock_index}",
        )
        if st.button(
            "🗑️ Hapus titik lock ini",
            disabled=not lock_confirmed,
            key=f"admin_lkk_delete_lock_button_{lock_index}",
        ):
            try:
                delete_locked_lkk_history_entry(lock_index, selected_lock)
            except Exception as exc:
                st.error(f"Gagal menghapus titik lock: {exc}")
            else:
                if trigger_auto_supabase_backup("Hapus lock titik Supervisi"):
                    st.success("Riwayat lock dan lock aktif yang sama berhasil dihapus.")
                else:
                    st.warning(
                        "Lock berhasil dihapus, tetapi snapshot backup Supabase belum "
                        "berhasil diperbarui."
                    )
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
