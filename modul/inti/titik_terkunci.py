

def load_locked_lkk_points() -> dict:
    data = _read_json_safe(LOCKED_LKK_POINT_FILE)
    return data if isinstance(data, dict) else {}


def _valid_lkk_coordinates(latitude, longitude):
    """Validate optional WGS84 coordinates without accepting half a pair."""
    if latitude is None and longitude is None:
        return True
    try:
        lat, lon = float(latitude), float(longitude)
        return math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180
    except (TypeError, ValueError, OverflowError):
        return False


def _locked_lkk_file_guard(path=None):
    # Reuse the cross-process file guard introduced in phase 2.
    return _supabase_queue_guard(path or LOCKED_LKK_POINT_FILE)


def _locked_lkk_entry_signature(entry):
    if not isinstance(entry, dict):
        return None
    return tuple(
        str(entry.get(key, "") or "").strip().casefold()
        for key in ("team", "tanggal", "locked_at", "kota", "kecamatan", "warkop", "lkk_id")
    )


def save_locked_lkk_point(team_name: str, point_info: dict) -> bool:
    key = str(team_name or "").strip().casefold()
    if not key or not isinstance(point_info, dict):
        st.error("Team dan informasi titik LKK wajib diisi.")
        return False
    if not str(point_info.get("warkop") or "").strip():
        st.error("Nama titik LKK tidak boleh kosong.")
        return False
    if not _valid_lkk_coordinates(point_info.get("latitude"), point_info.get("longitude")):
        st.error("Koordinat LKK tidak valid. Periksa latitude dan longitude GPS.")
        return False
    today_str = (datetime.utcnow() + timedelta(hours=7)).strftime("%Y-%m-%d")
    payload = dict(point_info)
    payload["team"] = str(team_name).strip()
    payload["status_kunjungan"] = str(payload.get("status_kunjungan") or VISIT_STATUS_WAJIB).strip()
    payload["tanggal"] = today_str
    payload["locked_at"] = _format_waktu_wib(datetime.utcnow() + timedelta(hours=7))
    try:
        with _locked_lkk_file_guard():
            all_locked = load_locked_lkk_points()
            history = all_locked.get(LOCKED_LKK_HISTORY_KEY)
            if not isinstance(history, list):
                history = []
            history.append({"team": str(team_name).strip(), **payload})
            all_locked[LOCKED_LKK_HISTORY_KEY] = history
            all_locked[key] = payload
            write_json_atomic(LOCKED_LKK_POINT_FILE, all_locked)
        return True
    except Exception as exc:
        st.error(f"Gagal menyimpan titik LKK aktif: {exc}")
        return False


def clear_locked_lkk_point(team_name: str) -> bool:
    """Clear one team's lock without overwriting changes from other sessions."""
    key = str(team_name or "").strip().casefold()
    if not key:
        return False
    try:
        with _locked_lkk_file_guard():
            all_locked = load_locked_lkk_points()
            if key in all_locked:
                all_locked.pop(key)
                write_json_atomic(LOCKED_LKK_POINT_FILE, all_locked)
        return True
    except Exception as exc:
        st.error(f"Gagal membuka kunci titik LKK: {exc}")
        return False


def delete_locked_lkk_history_entry(history_index, expected_entry) -> dict:
    """Delete one supervisor lock history row and its matching active lock."""
    with _locked_lkk_file_guard():
        all_locked = load_locked_lkk_points()
        history = all_locked.get(LOCKED_LKK_HISTORY_KEY)
        if not isinstance(history, list):
            raise RuntimeError("Riwayat lock titik LKK sudah berubah; muat ulang halaman.")
        if not isinstance(expected_entry, dict):
            raise RuntimeError("Data riwayat lock tidak valid.")
        if not isinstance(history_index, int) or not 0 <= history_index < len(history):
            raise RuntimeError("Riwayat lock titik LKK sudah berubah; muat ulang halaman.")
        selected = history[history_index]
        if not isinstance(selected, dict):
            raise RuntimeError("Data riwayat lock tidak valid.")
        if _locked_lkk_entry_signature(selected) != _locked_lkk_entry_signature(expected_entry):
            raise RuntimeError("Riwayat lock titik LKK berubah; muat ulang sebelum menghapus.")

        removed = history.pop(history_index)
        team_key = str(removed.get("team") or "").strip().casefold()
        active = all_locked.get(team_key)
        if _locked_lkk_entry_signature(active) == _locked_lkk_entry_signature(removed):
            all_locked.pop(team_key, None)
        all_locked[LOCKED_LKK_HISTORY_KEY] = history
        write_json_atomic(LOCKED_LKK_POINT_FILE, all_locked)
        return removed


def remove_locked_lkk_points_by_id(lkk_id: str) -> int:
    point_id = str(lkk_id or "").strip()
    if not point_id:
        return 0
    with _locked_lkk_file_guard():
        all_locked = load_locked_lkk_points()
        history = all_locked.get(LOCKED_LKK_HISTORY_KEY)
        removed = 0
        if isinstance(history, list):
            filtered = [
                item for item in history
                if not isinstance(item, dict) or str(item.get("lkk_id") or "") != point_id
            ]
            removed += len(history) - len(filtered)
            if removed:
                all_locked[LOCKED_LKK_HISTORY_KEY] = filtered
        for key, value in list(all_locked.items()):
            if key == LOCKED_LKK_HISTORY_KEY:
                continue
            if isinstance(value, dict) and str(value.get("lkk_id") or "") == point_id:
                all_locked.pop(key)
                removed += 1
        if removed:
            write_json_atomic(LOCKED_LKK_POINT_FILE, all_locked)
        return removed


def get_active_locked_lkk_point_today(team_name: str, fallback_kota: str = "") -> dict | None:
    """Mengambil titik LKK yang sudah di-save / di-lock oleh Supervisi untuk team hari ini (WIB)."""
    today_str = (datetime.utcnow() + timedelta(hours=7)).strftime("%Y-%m-%d")
    all_locked = load_locked_lkk_points()
    key = str(team_name or "").strip().casefold()
    entry = all_locked.get(key)
    if not isinstance(entry, dict):
        return None
    if str(entry.get("tanggal", "")).strip() != today_str:
        return None
    warkop = str(entry.get("warkop", "") or "").strip()
    if not warkop:
        return None
    kota = str(entry.get("kota", fallback_kota) or fallback_kota).strip()
    if fallback_kota and kota and kota.casefold() != str(fallback_kota).strip().casefold():
        return None
    kec = str(entry.get("kecamatan", "") or "").strip()
    status_kunjungan = str(entry.get("status_kunjungan") or "").strip()
    if status_kunjungan not in VISIT_STATUS_OPTIONS:
        status_kunjungan = get_warkop_visit_status(kota, kec, warkop)
    return {
        "kota": kota,
        "kecamatan": kec,
        "warkop": warkop,
        "alamat": str(entry.get("alamat", "-") or "-").strip() or "-",
        "status_kunjungan": status_kunjungan,
        "nama_supervisi": str(entry.get("nama_supervisi", "") or "").strip(),
        "latitude": entry.get("latitude"),
        "longitude": entry.get("longitude"),
        "akurasi_meter": entry.get("akurasi_meter"),
        "locked_at": str(entry.get("locked_at", "") or "").strip(),
    }


@st.fragment(run_every="5s")
def _watch_for_spg_lkk_lock(team_name: str, fallback_kota: str = "") -> None:
    if get_active_locked_lkk_point_today(team_name, fallback_kota):
        st.rerun()
    st.caption("Menunggu titik LKK Supervisi — halaman diperiksa otomatis setiap 5 detik.")


def get_saved_contact_warkops_on_date(
    team_name: str,
    target_date_str: str,
    df_sup: pd.DataFrame | None = None,
) -> set[tuple[str, str]]:
    """Mengambil himpunan (kecamatan_casefold, warkop_casefold) yang sudah disimpan datanya lewat Save Jumlah Kontak Konsumen pada tanggal tertentu."""
    if df_sup is None:
        df_sup = load_supervisi_database()
    if df_sup is None or df_sup.empty:
        return set()

    mask = (
        df_sup["Promotor"].astype(str).str.strip().str.casefold()
        == str(team_name or "").strip().casefold()
    ) & (
        df_sup["Waktu"].astype(str).str.startswith(str(target_date_str or "").strip())
    )
    saved_pairs = set()
    for _, row in df_sup[mask].iterrows():
        w_val = str(row.get("Warkop_LKK", "") or "").strip().casefold()
        kc_val = str(row.get("Kecamatan", "") or "").strip().casefold()
        if w_val:
            saved_pairs.add((kc_val, w_val))
    return saved_pairs

def get_visit_count_warkop_in_week(
    target_date: date,
    df_sup: pd.DataFrame | None = None,
) -> dict[tuple[str, str, str], int]:
    """Hitung jumlah kunjungan (baris kontak tersimpan) per (kota, kecamatan, warkop)
    dalam minggu yang sama dengan target_date, lintas semua team/supervisi.

    Definisi minggu mengikuti _custom_week_ending (Minggu–Sabtu).
    """
    if df_sup is None:
        df_sup = load_supervisi_database()
    if df_sup is None or df_sup.empty:
        return {}

    week_end = _custom_week_ending(target_date)
    if week_end is None:
        return {}
    week_start = week_end - timedelta(days=6)

    df = df_sup.copy()
    df["_dt"] = _parse_waktu_series(df["Waktu"])
    df["_tgl"] = df["_dt"].dt.date
    df = df[df["_tgl"].between(week_start, week_end)]

    counts: dict[tuple[str, str, str], int] = {}
    for _, row in df.iterrows():
        kota = str(row.get("Kota_Kab", "") or "").strip().casefold()
        kec = str(row.get("Kecamatan", "") or "").strip().casefold()
        wrk = str(row.get("Warkop_LKK", "") or "").strip().casefold()
        if not wrk:
            continue
        key = (kota, kec, wrk)
        counts[key] = counts.get(key, 0) + 1
    return counts
