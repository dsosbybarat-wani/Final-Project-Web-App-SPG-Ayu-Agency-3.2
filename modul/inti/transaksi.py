

def _sync_new_entry_to_supabase(entry_type, data, warning_key):
    try:
        flush_transaction_journal()
        flush_supabase_entry_queue()
        pending_count = pending_supabase_entry_count()
        if pending_count:
            st.session_state[warning_key] = (
                f"{pending_count} entry tersimpan lokal dan masih menunggu sinkronisasi Supabase."
            )
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        st.session_state[warning_key] = (
            f"Data tersimpan lokal, tetapi sinkronisasi Supabase tertunda: {exc}"
        )


def _snapshot_harga_transaksi(data: dict) -> dict:
    """Harga wajib valid dan disimpan saat transaksi baru dibuat."""
    data = dict(data)
    brand = str(data.get("Brand_Rokok") or "").strip()
    harga = get_harga_konsumen_brand(brand)
    if harga <= 0:
        raise ValueError(f"Harga brand {brand!r} belum tersedia/valid di Master Harga. Transaksi dibatalkan.")
    jumlah = int(float(data.get("Jumlah_Bungkus") or 0))
    if jumlah <= 0:
        raise ValueError("Jumlah bungkus harus lebih dari nol.")
    data["Harga_Konsumen"] = harga
    data["Omset_Rp"] = harga * jumlah
    rule = get_brand_target_rule(brand) or {}
    data["Target_Group_Snapshot"] = rule.get("group")
    data["Target_SPG_Snapshot"] = rule.get("target_spg")
    data["Target_Team_Snapshot"] = rule.get("target_team")
    # Snapshot fee hanya bila sumber master tersedia; tidak menebak target.
    fees = load_fee_master()
    data["Fee_SPG_Snapshot"] = fees.get("fee_spg_per_hari")
    data["Fee_Supervisi_Snapshot"] = fees.get("fee_supervisi_per_hari")
    data["Management_Fee_Mode_Snapshot"] = load_management_fee_master().get("mode")
    return data


def _apply_historical_price(frame: pd.DataFrame) -> pd.DataFrame:
    """Snapshot prioritas utama; data lama tanpa snapshot ditandai, bukan diberi harga sekarang."""
    frame = frame.copy()
    harga = pd.to_numeric(frame.get("Harga_Konsumen", pd.Series(index=frame.index, dtype=float)), errors="coerce")
    omset = pd.to_numeric(frame.get("Omset_Rp", pd.Series(index=frame.index, dtype=float)), errors="coerce")
    qty = pd.to_numeric(frame["Jumlah_Bungkus"], errors="coerce").fillna(0)
    frame["Harga_Konsumen"] = harga
    frame["Omset_Rp"] = omset.where(omset.notna(), qty * harga)
    frame["Harga_Historis_Belum_Verifikasi"] = harga.isna() | harga.le(0)
    return frame


def _transaction_journal():
    from ayu_transaction_integrity import TransactionJournal
    return TransactionJournal()


def _materialize_transaction(entry_type, data, path=None):
    target = path or (DB_FILE if entry_type == "spg_sale" else DB_SUPERVISI_KONTAK_FILE)
    columns = EXPECTED_COLUMNS if entry_type == "spg_sale" else EXPECTED_SUPERVISI_COLUMNS
    with _supabase_queue_guard(target):
        existing = pd.read_csv(target, dtype=str, keep_default_na=False) if os.path.exists(target) else pd.DataFrame(columns=columns)
        for column in columns:
            if column not in existing.columns:
                existing[column] = ""
        if str(data["Transaction_ID"]) not in set(existing["Transaction_ID"].astype(str)):
            incoming = pd.DataFrame([data]).reindex(columns=columns)
            existing = pd.concat([existing.reindex(columns=columns), incoming], ignore_index=True)
            write_dataframe_atomic(existing, target)
    st.cache_data.clear()


def recover_transaction_journal():
    journal = _transaction_journal()
    for record_id, entry_type, data in journal.pending_local():
        _materialize_transaction(entry_type, data)
        journal.mark_local(record_id)
    return journal


def flush_transaction_journal():
    journal = recover_transaction_journal()
    count = 0
    for record_id, entry_type, data in journal.pending_remote():
        entry = {"id": record_id, "record_id": record_id,
                 "entry_type": entry_type, "operation": "insert", "data": data}
        _post_supabase_entry(entry)
        journal.mark_remote(record_id)
        count += 1
    return count


def _save_new_transaction(entry_type, data, path=None):
    journal = _transaction_journal()
    record = journal.stage(entry_type, data)
    _materialize_transaction(entry_type, record, path)
    journal.mark_local(record["Transaction_ID"])
    return record


def append_spg_transaction_atomic(data: dict, db_path=None) -> dict:
    if not isinstance(data, dict):
        raise ValueError("Transaksi SPG harus berupa dictionary.")
    return _save_new_transaction("spg_sale", _snapshot_harga_transaksi(data), db_path)

def import_transactions_atomic(incoming, mode, path, columns, dedupe_columns):
    """Read, merge and write while holding the same lock as live appends."""
    if mode not in ("Gabungkan & Hapus Duplikat", "Timpa Seluruh Data Lama"):
        raise ValueError("Mode impor tidak dikenal")
    if not isinstance(incoming, pd.DataFrame):
        raise ValueError("Data impor harus berupa DataFrame")
    # The same cross-process lock serializes import with live SPG appends.
    # Previously committed rows are backed up before replacement.
    with _supabase_queue_guard(path):
        existing = pd.read_csv(path) if os.path.exists(path) else pd.DataFrame(columns=columns)
        incoming = incoming.reindex(columns=columns)
        if mode == "Gabungkan & Hapus Duplikat":
            combined = pd.concat([existing.reindex(columns=columns), incoming], ignore_index=True)
            final = combined.drop_duplicates(subset=dedupe_columns, keep="last")
        else:
            final = incoming.copy()
        if os.path.exists(path):
            import shutil
            import datetime as _dt
            backup_path = (path + ".pre_import_" +
                           _dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f") +
                           "_" + uuid.uuid4().hex[:8] + ".bak")
            shutil.copy2(path, backup_path)
        write_dataframe_atomic(final, path)
    st.cache_data.clear()
    return final


def replace_transactions_atomic(incoming, path, columns, find_positions):
    """Hapus baris lama yang cocok lalu tambahkan baris baru dalam satu operasi terkunci.

    `find_positions(existing_raw, incoming)` dijalankan di dalam lock sehingga hasilnya
    selalu berdasarkan isi file terbaru. Backup CSV dibuat sebelum menulis.
    """
    if not isinstance(incoming, pd.DataFrame):
        raise ValueError("Data pengganti harus berupa DataFrame")
    with _supabase_queue_guard(path):
        if os.path.exists(path):
            existing = pd.read_csv(path)
            existing_raw = pd.read_csv(path, dtype=str, keep_default_na=False)
            if len(existing) != len(existing_raw):
                raise RuntimeError("Isi file berubah saat dibaca; ulangi penyimpanan.")
        else:
            existing = pd.DataFrame(columns=columns)
            existing_raw = pd.DataFrame(columns=columns)
        positions = set(find_positions(existing_raw, incoming))
        keep_mask = [pos not in positions for pos in range(len(existing))]
        kept = existing.reindex(columns=columns)[keep_mask]
        final = pd.concat([kept, incoming.reindex(columns=columns)], ignore_index=True)
        if os.path.exists(path):
            import shutil
            import datetime as _dt
            backup_path = (path + ".pre_import_" +
                           _dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f") +
                           "_" + uuid.uuid4().hex[:8] + ".bak")
            shutil.copy2(path, backup_path)
        write_dataframe_atomic(final, path)
    st.cache_data.clear()
    return len(positions)


def append_supervisi_transaction_atomic(data: dict, db_path=None) -> dict:
    if not isinstance(data, dict):
        raise ValueError("Laporan Supervisi harus berupa dictionary.")
    return _save_new_transaction("supervisor_report", data, db_path)

def _save_spg_consumer_report(data: dict, form_nonce: int) -> None:
    data = _snapshot_harga_transaksi(data)
    data = append_spg_transaction_atomic(data)
    _sync_new_entry_to_supabase("spg_sale", data, "spg_sync_warning")

    st.session_state["draft_konsumen"] = ""
    st.session_state["draft_nohp"] = ""
    st.session_state["draft_ig"] = ""
    st.session_state["draft_bungkus"] = 0
    st.session_state["draft_bumo"] = ""
    st.session_state["draft_brand"] = ""
    st.session_state["draft_gender"] = "L"
    st.session_state["draft_range_umur"] = ""
    st.session_state["spg_form_nonce"] = form_nonce + 1
    st.session_state["spg_last_saved_msg"] = (
        f"✅ Data konsumen '{data['Nama_Konsumen']}' berhasil ditambahkan "
        f"({data['Jumlah_Bungkus']} bks {data['Brand_Rokok']})."
    )
