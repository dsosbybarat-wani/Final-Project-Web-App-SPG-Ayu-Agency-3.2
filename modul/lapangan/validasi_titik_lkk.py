


# --- Validasi koordinat LKK: requires lkk_review_atomic and history migration SQL ---
def _lkk_validation_request(table, method="GET", payload=None, params=None):
    if table not in {"lkk_operational_points", "lkk_validation_reports", "lkk_validation_reviews", "lkk_coordinate_history"}:
        raise ValueError("Tabel validasi tidak diizinkan")
    url = _get_streamlit_secret("SUPABASE_URL") or os.environ.get("SUPABASE_URL")
    key = _get_streamlit_secret("SUPABASE_VALIDATION_KEY") or os.environ.get("SUPABASE_VALIDATION_KEY")
    if not url or not key:
        raise RuntimeError("SUPABASE_VALIDATION_KEY belum tersedia di server")
    # Jangan pernah tampilkan secret pada error, log, atau antarmuka.
    headers = {"apikey": key, "Authorization": "Bearer " + key,
               "Content-Type": "application/json", "Prefer": "return=representation"}
    try:
        r = requests.request(method, url.rstrip("/") + "/rest/v1/" + table,
                             headers=headers, json=payload, params=params, timeout=20)
        r.raise_for_status()
        return r.json() if r.content else []
    except requests.RequestException:
        raise RuntimeError("Permintaan validasi LKK ke Supabase gagal. Periksa log server dan konfigurasi akses.") from None


def _lkk_admin_delete_supervisor_action(report_id):
    if not st.session_state.get("admin_logged_in"):
        raise PermissionError("Mode Admin diperlukan untuk menghapus tindakan Supervisi.")
    supabase_url, service_key = get_supabase_config()
    try:
        response = requests.post(
            f"{supabase_url}/rest/v1/rpc/lkk_admin_delete_supervisor_action_atomic",
            headers={
                "apikey": service_key,
                "Authorization": f"Bearer {service_key}",
                "Content-Type": "application/json",
            },
            json={"p_report_id": str(report_id)},
            timeout=30,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        raise RuntimeError(
            "Supabase gagal menghapus tindakan Supervisi secara atomik"
            + (f" (HTTP {status})." if status else ".")
        ) from exc
    try:
        result = response.json()
    except ValueError as exc:
        raise RuntimeError("Respons penghapusan Supabase bukan JSON yang valid.") from exc
    if not isinstance(result, dict):
        raise RuntimeError("Format respons penghapusan Supabase tidak valid.")
    return result


def _lkk_supervisor_authorized():
    return bool(st.session_state.get("logged_in") and
                st.session_state.get("login_mode") == "Supervisi" and
                st.session_state.get("nama_supervisi_aktif") and
                st.session_state.get("user_spg"))


def _lkk_save_pending(kota, kecamatan, nama, team, supervisor, latitude, longitude, accuracy,
                      alamat="", status_kunjungan=""):
    if not _lkk_supervisor_authorized():
        raise PermissionError("Sesi Supervisi tidak valid")
    import uuid
    lat, lon = float(latitude), float(longitude)
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Koordinat tidak valid")
    target = _lkk_master_key(kota, kecamatan, nama)
    for old in _lkk_validation_request("lkk_validation_reports", params={
            "select": "lkk_id,lkk_name,kota,kecamatan", "issue_type": "eq.NEW_LKK",
            "status": "in.(PENDING,IN_REVIEW,NEED_EVIDENCE)", "limit": "1000"}):
        if _lkk_master_key(old["kota"], old["kecamatan"], old["lkk_name"]) == target:
            return old["lkk_id"]  # sudah diajukan, pakai pengajuan yang ada
    lkk_id = str(uuid.uuid4())  # identitas permanen untuk LKK baru
    row = {"lkk_id": lkk_id, "lkk_name": str(nama), "kecamatan": str(kecamatan),
           "kota": str(kota), "team_name": str(team), "supervisor_name": str(supervisor),
           "latitude": lat, "longitude": lon,
           "gps_accuracy_m": float(accuracy) if accuracy is not None else None,
           "validation_status": "PENDING"}
    inserted = _lkk_validation_request("lkk_operational_points", "POST", row)
    if not inserted or not inserted[0].get("id"):
        raise RuntimeError("Titik sementara tidak memperoleh ID Supabase")
    report = {"operational_point_id": inserted[0]["id"], "lkk_id": lkk_id,
              "lkk_name": str(nama), "kecamatan": str(kecamatan), "kota": str(kota),
              "team_name": str(team), "supervisor_name": str(supervisor),
              "gps_latitude": lat, "gps_longitude": lon,
              "gps_accuracy_m": row["gps_accuracy_m"],
              "issue_type": "NEW_LKK", "status": "PENDING",
              "supervisor_note": _lkk_pack_note(
                  f"Pengajuan LKK baru. Status: {status_kunjungan}", str(nama), str(alamat))}
    try:
        _lkk_validation_request("lkk_validation_reports", "POST", report)
    except Exception:
        # Catatan operasional tetap ada, tetapi jangan membuka lock sebelum laporan tercatat.
        raise RuntimeError("Titik tersimpan, tetapi laporan validasi gagal. Hubungi Admin; jangan simpan ulang.") from None
    return lkk_id


def _lkk_distance_m(lat1, lon1, lat2, lon2):
    from math import radians, sin, cos, asin, sqrt
    a1, a2 = radians(float(lat1)), radians(float(lat2))
    dlat = a2-a1
    dlon = radians(float(lon2)-float(lon1))
    h = sin(dlat/2)**2 + cos(a1)*cos(a2)*sin(dlon/2)**2
    return 6371000.0*2*asin(min(1.0,sqrt(max(0.0,h))))


def _lkk_review_rpc(report, decision, admin, note):
    if not st.session_state.get("admin_logged_in"):
        raise PermissionError("Admin login diperlukan")
    url = _get_streamlit_secret("SUPABASE_URL") or os.environ.get("SUPABASE_URL")
    key = _get_streamlit_secret("SUPABASE_VALIDATION_KEY") or os.environ.get("SUPABASE_VALIDATION_KEY")
    if not url or not key:
        raise RuntimeError("Konfigurasi validasi tidak tersedia")
    body = {"p_report_id": report["id"], "p_expected_status": report["status"],
            "p_decision": decision, "p_admin_id": admin, "p_admin_name": admin, "p_note": note}
    try:
        response = requests.post(url.rstrip("/") + "/rest/v1/rpc/lkk_review_atomic",
            headers={"apikey": key, "Authorization": "Bearer " + key,
                     "Content-Type": "application/json"}, json=body, timeout=20)
        response.raise_for_status()
        return response.json()
    except requests.RequestException:
        raise RuntimeError("Keputusan belum dapat dikonfirmasi. Periksa status laporan sebelum mengulang.") from None


def _lkk_pending_lookup():
    """Only unambiguous pending locations; duplicate names are excluded."""
    points = _lkk_validation_request("lkk_operational_points", params={
        "select":"lkk_id,lkk_name,kecamatan,kota,latitude,longitude,validation_status,captured_at",
        "validation_status":"eq.PENDING", "limit":"1000", "order":"captured_at.desc"})
    norm = lambda v: " ".join(str(v or "").strip().casefold().split())
    grouped = {}
    for p in points:
        key = (norm(p["lkk_name"]), norm(p["kecamatan"]))
        grouped.setdefault(key, []).append(p)
    return {k: items[0] for k, items in grouped.items() if len(items)==1}


def _lkk_apply_approved_master(report, admin):
    """Apply approved coordinates with a persistent history state and retry safety."""
    if not st.session_state.get("admin_logged_in") or report.get("status") != "APPROVED":
        raise PermissionError("Laporan harus APPROVED dan sesi Admin valid")
    if report.get("issue_type") != "NEW_LKK":
        raise PermissionError("Hanya laporan LKK baru yang boleh diterapkan ke master")
    import math
    from datetime import datetime, timezone
    name, kec, kota = (str(report[x]).strip() for x in ("lkk_name", "kecamatan", "kota"))
    lat, lon = float(report["gps_latitude"]), float(report["gps_longitude"])
    if not math.isfinite(lat) or not math.isfinite(lon) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Koordinat tidak valid")
    if is_point_within_kecamatan(kec, lat, lon) is not True:
        raise RuntimeError("Koordinat belum terverifikasi di dalam poligon kecamatan")
    norm = lambda v: " ".join(str(v or "").strip().casefold().split())
    master = load_master_lokasi_excel()
    required = ["Nama Warkop / LKK", "Kecamatan", "Kota", "Latitude", "Longitude"]
    if master is None or not set(required).issubset(master.columns):
        raise RuntimeError("Struktur master Excel tidak sesuai")
    matching = master.loc[(master[required[0]].map(norm) == norm(name)) &
                          (master[required[1]].map(norm) == norm(kec)) &
                          (master[required[2]].map(norm) == norm(kota))]
    if len(matching) > 1:
        raise RuntimeError("Duplikat master: perubahan dibatalkan")
    existing = _lkk_validation_request("lkk_coordinate_history", params={
        "select":"id,application_status,old_latitude,old_longitude,new_latitude,new_longitude",
        "report_id":"eq." + report["id"], "limit":"2"})
    if len(existing) > 1:
        raise RuntimeError("Riwayat ganda; butuh rekonsiliasi")
    old_lat = old_lon = None
    if len(matching) == 1:
        old_lat = float(matching.iloc[0]["Latitude"])
        old_lon = float(matching.iloc[0]["Longitude"])
    if existing:
        h = existing[0]
        if abs(float(h["new_latitude"])-lat)>1e-8 or abs(float(h["new_longitude"])-lon)>1e-8:
            raise RuntimeError("Riwayat koordinat bertentangan")
        if h["application_status"] == "APPLIED":
            if old_lat is not None and abs(old_lat-lat)<1e-8 and abs(old_lon-lon)<1e-8:
                return "Sudah diterapkan, tidak ada perubahan ulang"
            raise RuntimeError("Riwayat APPLIED tetapi master berbeda; periksa manual")
        if h["old_latitude"] is not None:
            if old_lat is None or abs(float(h["old_latitude"])-old_lat)>1e-8 or abs(float(h["old_longitude"])-old_lon)>1e-8:
                if not (old_lat is not None and abs(old_lat-lat)<1e-8 and abs(old_lon-lon)<1e-8):
                    raise RuntimeError("Master berubah sejak pengajuan; periksa manual")
    else:
        created = _lkk_validation_request("lkk_coordinate_history", "POST", {
            "lkk_id":report["lkk_id"], "report_id":report["id"],
            "old_latitude":old_lat,"old_longitude":old_lon,
            "new_latitude":lat,"new_longitude":lon,"changed_by":admin,
            "change_reason":"APPROVED by Admin; awaiting Excel write",
            "application_status":"PENDING_APPLY"})
        if not created:
            raise RuntimeError("Riwayat gagal dibuat; master tidak diubah")
        h = created[0]
    if old_lat is not None and abs(old_lat-lat)<1e-8 and abs(old_lon-lon)<1e-8:
        ok = True
    elif old_lat is None:
        alamat = _lkk_unpack_note(report.get("supervisor_note"))[2] or "-"
        ok = append_new_lkk_to_master(kota, kec, name, alamat, lat, lon)
    else:
        idx = matching.index[0]
        master.loc[idx,"Latitude"] = lat
        master.loc[idx,"Longitude"] = lon
        ok = bool(save_master_lokasi_excel(master))
    if not ok:
        raise RuntimeError("Gagal menyimpan Excel. Riwayat tetap PENDING_APPLY; boleh dicoba ulang")
    # Read-back verifies durable application before marking APPLIED.
    check = load_master_lokasi_excel()
    found = check.loc[(check[required[0]].map(norm)==norm(name)) &
                      (check[required[1]].map(norm)==norm(kec)) &
                      (check[required[2]].map(norm)==norm(kota))]
    if len(found)!=1 or abs(float(found.iloc[0]["Latitude"])-lat)>1e-8 or abs(float(found.iloc[0]["Longitude"])-lon)>1e-8:
        raise RuntimeError("Verifikasi baca ulang Excel gagal; jangan ulangi sebelum diperiksa")
    _lkk_validation_request("lkk_coordinate_history", "PATCH", {
        "application_status":"APPLIED", "applied_at":datetime.now(timezone.utc).isoformat(),
        "change_reason":"APPROVED and verified in master Excel"}, {"id":"eq."+h["id"]})
    return "Koordinat master berhasil diterapkan dan diverifikasi"


# --- Laporan titik Warkop/LKK yang tidak sesuai (tidak mengubah master maupun skor SPG) ---
_LKK_OPEN_STATUS = ("PENDING", "IN_REVIEW", "NEED_EVIDENCE")
_LKK_ISSUES = {
    "WRONG_POINT": "Titik master salah lokasi",
    "MOVED": "Warkop pindah",
    "PERMANENTLY_CLOSED": "Warkop tutup permanen",
    "WRONG_NAME_ADDRESS": "Nama/alamat tidak sesuai",
    "OTHER": "Lainnya",
}
_LKK_REPORT_LABEL = {
    "PENDING": "🟡 Menunggu", "IN_REVIEW": "🔎 Dalam pemeriksaan",
    "NEED_EVIDENCE": "📎 Perlu bukti", "APPROVED": "✅ Laporan diterima",
    "REJECTED": "❌ Laporan ditolak", "CLOSED": "Selesai",
}
_LKK_MASTER_LABEL = {
    "UNVERIFIED": "⚪ Belum Diverifikasi", "NEEDS_REVIEW": "🟡 Perlu Pemeriksaan",
    "VERIFIED": "🟢 Master Terverifikasi", "INCORRECT": "🔴 Master Salah",
    "CORRECTED": "🔵 Sudah Diperbaiki",
}


def _lkk_master_key(kota, kecamatan, nama):
    """ID tetap untuk LKK master (master Excel belum punya kolom ID)."""
    import uuid
    parts = [" ".join(str(v or "").strip().casefold().split()) for v in (kota, kecamatan, nama)]
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "ayu-lkk|" + "|".join(parts)))


def _lkk_wib(value):
    ts = pd.to_datetime(value, utc=True, errors="coerce")
    return "-" if pd.isna(ts) else ts.tz_convert("Asia/Jakarta").strftime("%d-%m-%Y %H:%M")


def _lkk_latest_review(reports):
    reviews = [v for r in reports for v in (r.get("lkk_validation_reviews") or [])]
    if not reviews:
        return None
    return max(reviews, key=lambda v: pd.to_datetime(v.get("reviewed_at"), utc=True))


def render_lkk_mismatch_report(kota, kecamatan, nama, master_lat, master_lon,
                               user_lat, user_lon, accuracy):
    import math
    if not _lkk_supervisor_authorized():
        return
    lkk_id = _lkk_master_key(kota, kecamatan, nama)
    team = str(st.session_state.get("user_spg", ""))
    supervisor = str(st.session_state.get("nama_supervisi_aktif", ""))
    try:
        existing = _lkk_validation_request("lkk_validation_reports", params={
            "select": "status,lkk_validation_reviews(master_validation_status,reviewed_at)",
            "lkk_id": "eq." + lkk_id, "issue_type": "neq.NEW_LKK"})
    except Exception:
        st.caption("Status validasi belum dapat dimuat. Kegiatan tetap bisa dilanjutkan.")
        return

    active = any(r.get("status") in _LKK_OPEN_STATUS for r in existing)
    latest = _lkk_latest_review(existing)
    master_status = "NEEDS_REVIEW" if active else (
        latest["master_validation_status"] if latest else "UNVERIFIED")
    st.markdown(f"**Status koordinat:** {_LKK_MASTER_LABEL.get(master_status, master_status)}")

    flash = st.session_state.pop("lkk_report_flash", None)
    if flash:
        st.success(flash)

    valid = lambda v: v is not None and math.isfinite(float(v))
    has_master = valid(master_lat) and valid(master_lon) and (float(master_lat), float(master_lon)) != (0.0, 0.0)

    with st.expander("🚩 Laporkan Ketidaksesuaian Titik", expanded=False):
        if active:
            st.warning("Warkop ini sudah memiliki laporan validasi aktif.")
        elif not (valid(user_lat) and valid(user_lon)):
            st.info("GPS belum tersedia. Izinkan akses lokasi, lalu muat ulang halaman.")
        elif not accuracy or accuracy > 100:
            st.warning(f"Akurasi GPS belum memadai ({accuracy or 0:.0f} m, maksimal 100 m). "
                       "Pindah ke area terbuka, lalu muat ulang halaman.")
        else:
            distance = (_lkk_distance_m(user_lat, user_lon, master_lat, master_lon)
                        if has_master else None)
            st.write(f"**Warkop:** {nama}  \n**Kecamatan:** {kecamatan}")
            st.write(f"**GPS lapangan:** {user_lat:.6f}, {user_lon:.6f} (±{accuracy:.0f} m)")
            st.write("**Jarak ke master:** " + (f"{distance:.0f} meter" if has_master else "koordinat master kosong/ambigu"))
            st.caption("Berdirilah di lokasi Warkop saat mengirim. Laporan ini tidak mengubah check-in, master, atau penilaian SPG.")
            # Di luar form agar kolom usulan langsung muncul saat jenis dipilih.
            issue = st.selectbox("Jenis ketidaksesuaian", list(_LKK_ISSUES), index=None,
                                 format_func=_LKK_ISSUES.get, placeholder="Pilih jenis masalah",
                                 key=f"lkk_issue_{lkk_id}")
            revisi = issue == "WRONG_NAME_ADDRESS"
            with st.form(f"lkk_report_form_{lkk_id}"):
                new_name = new_address = ""
                if revisi:
                    _, _, row = _lkk_find_master_row(lkk_id)
                    old_address = str(row["Alamat Warkop / LKK"]) if row is not None else ""
                    new_name = st.text_input("Usulan nama", value=str(nama), max_chars=80,
                                             key=f"lkk_newname_{lkk_id}").strip()
                    new_address = st.text_input("Usulan alamat", value=old_address[:150], max_chars=150,
                                                key=f"lkk_newaddr_{lkk_id}").strip()
                note = st.text_area("Catatan Supervisi (wajib)", max_chars=200 if revisi else 500)
                send = st.form_submit_button("📤 Kirim Laporan", type="primary")
            if send:
                if not issue or not note.strip():
                    st.error("Jenis masalah dan catatan wajib diisi.")
                elif revisi and not (new_name and new_address):
                    st.error("Usulan nama dan alamat wajib diisi.")
                else:
                    try:
                        _lkk_validation_request("lkk_validation_reports", "POST", {
                            "lkk_id": lkk_id, "lkk_name": str(nama), "kecamatan": str(kecamatan),
                            "kota": str(kota), "team_name": team, "supervisor_name": supervisor,
                            "master_latitude": float(master_lat) if has_master else None,
                            "master_longitude": float(master_lon) if has_master else None,
                            "gps_latitude": float(user_lat), "gps_longitude": float(user_lon),
                            "gps_accuracy_m": float(accuracy),
                            "distance_m": round(distance, 1) if has_master else None,
                            "issue_type": issue, "status": "PENDING",
                            "supervisor_note": _lkk_pack_note(note.strip(), new_name, new_address)
                                               if revisi else note.strip()})
                    except Exception:
                        st.error("Laporan belum terkirim. Muat ulang halaman untuk memeriksa apakah sudah ada laporan aktif.")
                    else:
                        st.session_state["lkk_report_flash"] = "Laporan terkirim ke Admin."
                        st.rerun()

    with st.expander("📋 Riwayat Laporan Saya", expanded=False):
        try:
            mine = _lkk_validation_request("lkk_validation_reports", params={
                "select": "reported_at,lkk_name,status,lkk_validation_reviews(review_note,reviewed_at)",
                "team_name": "eq." + team, "supervisor_name": "eq." + supervisor,
                "issue_type": "neq.NEW_LKK", "order": "reported_at.desc", "limit": "30"})
        except Exception:
            st.caption("Riwayat belum dapat dimuat.")
            return
        if not mine:
            st.info("Belum ada laporan.")
            return
        st.dataframe(pd.DataFrame([{
            "Tanggal": _lkk_wib(r.get("reported_at")), "Warkop": r.get("lkk_name"),
            "Status": _LKK_REPORT_LABEL.get(r.get("status"), r.get("status")),
            "Catatan Admin": (_lkk_latest_review([r]) or {}).get("review_note") or "-",
        } for r in mine]), hide_index=True)


def _lkk_review_mismatch_rpc(report, decision, master_status, admin, note, lat, lon):
    if not st.session_state.get("admin_logged_in"):
        raise PermissionError("Admin login diperlukan")
    url = _get_streamlit_secret("SUPABASE_URL") or os.environ.get("SUPABASE_URL")
    key = _get_streamlit_secret("SUPABASE_VALIDATION_KEY") or os.environ.get("SUPABASE_VALIDATION_KEY")
    if not url or not key:
        raise RuntimeError("Konfigurasi validasi tidak tersedia")
    body = {"p_report_id": report["id"], "p_expected_status": report["status"],
            "p_decision": decision, "p_master_status": master_status,
            "p_admin_id": admin, "p_admin_name": admin, "p_note": note,
            "p_latitude": lat, "p_longitude": lon}
    try:
        response = requests.post(url.rstrip("/") + "/rest/v1/rpc/lkk_review_mismatch_atomic",
            headers={"apikey": key, "Authorization": "Bearer " + key,
                     "Content-Type": "application/json"}, json=body, timeout=20)
        response.raise_for_status()
    except requests.RequestException:
        raise RuntimeError("Keputusan belum dapat dikonfirmasi. Periksa status laporan sebelum mengulang.") from None


_LKK_NON_COORD = ("MOVED", "PERMANENTLY_CLOSED", "WRONG_NAME_ADDRESS")
_LKK_NOTE_TAG = "\n[USULAN]"


def _lkk_pack_note(note, name, address):
    return note + _LKK_NOTE_TAG + json.dumps([name, address], ensure_ascii=False)


def _lkk_unpack_note(value):
    note, _, raw = str(value or "").partition(_LKK_NOTE_TAG)
    try:
        name, address = json.loads(raw)
        return note, str(name).strip(), str(address).strip()
    except (ValueError, TypeError):
        return str(value or ""), "", ""


def _lkk_find_master_row(lkk_id):
    """Kembalikan (master, index, baris); baris None jika tidak ada atau ganda."""
    master = load_master_lokasi_excel()
    hits = [i for i, a, b, c in zip(master.index, master["Kota"], master["Kecamatan"],
                                    master["Nama Warkop / LKK"])
            if _lkk_master_key(a, b, c) == str(lkk_id)]
    if len(hits) != 1:
        return master, None, None
    return master, hits[0], master.loc[hits[0]]


def _lkk_render_master_change(report):
    """Admin menghapus atau merevisi titik setelah laporan disetujui."""
    if not st.session_state.get("admin_logged_in"):
        return
    flash = st.session_state.pop("lkk_master_flash", None)
    if flash:
        st.success(flash)
    rid = report["id"]
    rename = report.get("issue_type") == "WRONG_NAME_ADDRESS"
    st.markdown("#### 🛠️ " + ("Perbarui nama/alamat di database" if rename else "Hapus titik dari database"))
    master, idx, row = _lkk_find_master_row(report["lkk_id"])
    if row is None:
        st.info("Titik ini tidak ditemukan di master (sudah dihapus/diubah) atau datanya ganda.")
        return
    kota, kec, old_name = row["Kota"], row["Kecamatan"], row["Nama Warkop / LKK"]
    st.write(f"**Data sekarang:** {old_name} — {row['Alamat Warkop / LKK']} ({kec}, {kota})")

    if rename:
        _, usul_nama, usul_alamat = _lkk_unpack_note(report.get("supervisor_note"))
        new_name = st.text_input("Nama baru", value=usul_nama or old_name, key=f"lkk_ren_{rid}").strip()
        new_address = st.text_input("Alamat baru", value=usul_alamat or row["Alamat Warkop / LKK"],
                                    key=f"lkk_readdr_{rid}").strip()
    sure = st.checkbox("Saya sudah memeriksa dan yakin", key=f"lkk_change_sure_{rid}")
    label = "Simpan nama/alamat baru" if rename else "🗑️ Hapus titik"
    if not st.button(label, type="primary", disabled=not sure, key=f"lkk_change_{rid}"):
        return

    status_map = load_warkop_visit_status_map()
    old_key = _warkop_status_key(kota, kec, old_name)
    if rename:
        if not new_name or not new_address:
            st.error("Nama dan alamat wajib diisi.")
            return
        new_key = _warkop_status_key(kota, kec, new_name)
        others = master.drop(index=idx)
        if any(_warkop_status_key(a, b, c) == new_key for a, b, c in
               zip(others["Kota"], others["Kecamatan"], others["Nama Warkop / LKK"])):
            st.error("Nama tersebut sudah dipakai titik lain di kecamatan ini.")
            return
        master.loc[idx, "Nama Warkop / LKK"] = new_name
        master.loc[idx, "Alamat Warkop / LKK"] = new_address
    else:
        master = master.drop(index=idx)
    if not save_master_lokasi_excel(master):
        return
    if old_key in status_map:
        value = status_map.pop(old_key)
        if rename:
            status_map[new_key] = value
        save_warkop_visit_status_map(status_map)
    st.session_state["lkk_master_flash"] = "Database Warkop sudah diperbarui."
    if trigger_auto_supabase_backup("Master Warkop"):
        st.rerun()
    st.success("Database Warkop sudah diperbarui, tetapi backup belum berhasil.")


def _lkk_render_apply_correction(report, history):
    import math
    rid = report["id"]
    if report.get("issue_type") in _LKK_NON_COORD:
        if report["status"] == "APPROVED":
            _lkk_render_master_change(report)
        return
    if report["status"] == "CLOSED" and history and history[-1].get("master_validation_status") == "CORRECTED":
        st.success("🔵 Koordinat dari laporan ini sudah diterapkan ke master.")
        return
    if report["status"] != "APPROVED":
        return
    st.markdown("#### 🛠️ Terapkan ke master")
    proposed = history[-1] if history else {}
    has_proposal = proposed.get("proposed_latitude") is not None
    lat = float(proposed["proposed_latitude"] if has_proposal else report["gps_latitude"])
    lon = float(proposed["proposed_longitude"] if has_proposal else report["gps_longitude"])

    master = load_master_lokasi_excel()
    keys = [_lkk_master_key(a, b, c) for a, b, c in
            zip(master["Kota"], master["Kecamatan"], master["Nama Warkop / LKK"])]
    found = master[[k == str(report["lkk_id"]) for k in keys]]
    if len(found) != 1:
        st.error("Warkop tidak ditemukan atau ganda di master. Rapikan lewat menu Master Lokasi.")
        return
    old_lat = _normalize_map_coordinate(found.iloc[0]["Latitude"], "latitude")
    old_lon = _normalize_map_coordinate(found.iloc[0]["Longitude"], "longitude")
    if not (math.isfinite(old_lat) and math.isfinite(old_lon)):
        st.error("Koordinat master kosong. Isi dahulu lewat menu Master Lokasi.")
        return

    st.write(f"**Koordinat sekarang:** {old_lat:.6f}, {old_lon:.6f}")
    st.write(f"**Koordinat baru ({'usulan Admin' if has_proposal else 'GPS laporan'}):** {lat:.6f}, {lon:.6f}")
    st.write(f"**Pergeseran:** {_lkk_distance_m(old_lat, old_lon, lat, lon):.0f} meter")
    if is_point_within_kecamatan(report["kecamatan"], lat, lon) is not True:
        st.error("Koordinat baru tidak terverifikasi berada di kecamatan ini. Master tidak diubah.")
        return
    st.warning("Penilaian GPS transaksi lama di Warkop ini akan ikut dihitung dengan koordinat baru.")
    sure = st.checkbox("Saya sudah memeriksa titik baru di peta", key=f"lkk_sure_{rid}")
    if st.button("Terapkan ke master", type="primary", disabled=not sure, key=f"lkk_apply_{rid}"):
        admin = str(st.session_state.get("admin_name") or st.session_state.get("username") or "Admin")
        url = _get_streamlit_secret("SUPABASE_URL") or os.environ.get("SUPABASE_URL")
        key = _get_streamlit_secret("SUPABASE_VALIDATION_KEY") or os.environ.get("SUPABASE_VALIDATION_KEY")
        try:
            response = requests.post(url.rstrip("/") + "/rest/v1/rpc/lkk_apply_correction_atomic",
                headers={"apikey": key, "Authorization": "Bearer " + key, "Content-Type": "application/json"},
                json={"p_report_id": rid, "p_admin_id": admin, "p_admin_name": admin,
                      "p_note": "Koordinat baru diterapkan ke master",
                      "p_old_latitude": old_lat, "p_old_longitude": old_lon}, timeout=20)
            response.raise_for_status()
        except requests.RequestException:
            st.error("Belum dapat dikonfirmasi. Periksa status laporan sebelum mengulang.")
        else:
            _lkk_fetch_corrections.clear()
            st.rerun()
