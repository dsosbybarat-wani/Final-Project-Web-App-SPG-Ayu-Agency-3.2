

def _backup_restore_preview(source: str, payload: dict, mode: str = "full_replace") -> pd.DataFrame:
    if mode not in RESTORE_MODE_LABELS:
        raise ValueError(f"Mode restore tidak dikenal: {mode}")
    dataset_labels = {
        "rekap_laporan": "Rekap laporan SPG",
        "rekap_supervisi": "Laporan supervisi",
        "jadwal_spg": "Jadwal SPG",
        "master_warkop": "Master Warkop/LKK",
    }
    is_full_snapshot = source in {"Supabase", "Google Sheet (Full)"}
    has_master_snapshot = is_full_snapshot or (
        source == "Google Sheet"
        and isinstance(payload.get("datasets"), dict)
        and isinstance(payload.get("master_data"), dict)
    )

    if is_full_snapshot:
        if source == "Supabase":
            validate_supabase_snapshot(payload)
        elif "snapshot_sha256" in payload:
            validate_supabase_snapshot(payload)
        datasets = payload.get("datasets")
        master_data = payload.get("master_data")
        if not isinstance(datasets, dict) or not isinstance(master_data, dict):
            raise RuntimeError("Struktur data backup tidak lengkap.")
        required_datasets = set(dataset_labels)
        if source == "Supabase":
            required_datasets.discard("master_warkop")  # backup lama belum memuatnya
        required_masters = {
            "nama_spg",
            "nama_team",
            "team_brand",
            "brand_rokok",
            "target_brand",
            "harga_konsumen",
            "plat_kendaraan",
            "jadwal_detail",
        }
        if not required_datasets.issubset(datasets) or not required_masters.issubset(master_data):
            raise RuntimeError("Ada bagian data wajib yang tidak tersedia pada backup.")
    elif source == "Google Sheet":
        datasets = payload
        master_data = {}
        if not isinstance(datasets, dict):
            raise RuntimeError("Data dari Google Sheet tidak valid.")
        if has_master_snapshot:
            datasets = payload["datasets"]
            master_data = payload["master_data"]
    else:
        raise RuntimeError("Sumber backup tidak dikenali.")

    preview_rows = []
    active_datasets = (
        set(dataset_labels)
        if mode in {"full_replace", "merge"}
        else RESTORE_MASTER_DATASETS
        if mode == "master_replace"
        else RESTORE_DATASETS
    )
    dataset_frames = {}
    for dataset_name, label in dataset_labels.items():
        if (source == "Supabase" and "snapshot_sha256" not in payload
                and dataset_name == "master_warkop"
                and len(datasets.get(dataset_name) or []) < 2):
            dataset_frames[dataset_name] = pd.DataFrame()
            preview_rows.append(
                {
                    "Data": label,
                    "Baris/item": 0,
                    "Tindakan": "Tidak ada di backup lama; data lokal dipertahankan",
                }
            )
            continue
        rows = datasets.get(dataset_name)
        if rows is None:
            if is_full_snapshot:
                raise RuntimeError(f"Data `{dataset_name}` tidak ditemukan pada backup.")
            dataframe = pd.DataFrame()
            row_count = 0
        elif isinstance(rows, list):
            try:
                dataframe = sheet_rows_to_df(rows)
            except (TypeError, ValueError) as exc:
                raise RuntimeError(
                    f"Format data `{dataset_name}` pada backup tidak valid."
                ) from exc
            row_count = len(dataframe)
        else:
            raise RuntimeError(f"Format data `{dataset_name}` pada backup tidak valid.")
        dataset_frames[dataset_name] = dataframe
        if source == "Google Sheet" and not rows:
            action = "Dilewati (tidak ada data)"
        elif row_count == 0:
            action = "Akan dikosongkan"
        else:
            action = "Akan diganti"
        if dataset_name in active_datasets and mode == "merge":
            action = "Akan digabung" if row_count else "Tidak ada data baru"
        preview_rows.append(
            {
                "Data": label,
                "Baris/item": row_count,
                "Tindakan": action if dataset_name in active_datasets else "Tidak diubah oleh mode ini",
            }
        )

    if source != "Supabase" and mode in {"full_replace", "master_replace", "merge"}:
        warkop_frame = dataset_frames["master_warkop"]
        latitude_column = next(
            (column for column in warkop_frame.columns if str(column).strip().casefold() == "latitude"),
            None,
        )
        longitude_column = next(
            (column for column in warkop_frame.columns if str(column).strip().casefold() == "longitude"),
            None,
        )
        if latitude_column is not None and longitude_column is not None:
            latitude = pd.to_numeric(warkop_frame[latitude_column], errors="coerce")
            longitude = pd.to_numeric(warkop_frame[longitude_column], errors="coerce")
            geotag_count = int((latitude.notna() & longitude.notna()).sum())
            geotag_action = (
                "Koordinat lengkap"
                if geotag_count == len(warkop_frame)
                else f"Geotag tersedia pada {geotag_count} dari {len(warkop_frame)} titik"
            )
        else:
            geotag_count = 0
            geotag_action = "Kolom koordinat tidak tersedia pada backup"
        preview_rows.append(
            {
                "Data": "Titik Warkop/LKK dengan geotag",
                "Baris/item": geotag_count,
                "Tindakan": geotag_action,
            }
        )

    if has_master_snapshot:
        master_labels = {
            "nama_spg": "Master nama SPG",
            "nama_supervisi": "Master nama Supervisi",
            "nama_team": "Master nama team",
            "team_brand": "Alokasi team & brand",
            "brand_rokok": "Master brand",
            "target_brand": "Target brand",
            "harga_konsumen": "Harga konsumen",
            "fee_master": "Master Fee SPG & Supervisi",
            "management_fee_master": "Master Management Fee",
            "plat_kendaraan": "Plat kendaraan",
            "jadwal_detail": "Detail jadwal",
            "jadwal_audit": "Log perubahan jadwal",
            "akses_user": "Akses user",
            "pengaturan_geotag": "Pengaturan geotag",
            "stok_supervisi": "Stok Supervisi",
            "titik_lkk_aktif": "Titik LKK aktif",
            "master_bumo": "Master BUMO",
            "geojson_index": "Indeks GeoJSON",
            "geojson_files": "File GeoJSON kecamatan",
            "data_event": "Event dan transaksi Event",
        }
        master_labels.update({
            "status_warkop": "Status kunjungan Warkop",
            "stok_supervisi": "Stok Supervisi",
            "titik_lkk_aktif": "Titik LKK aktif",
        })
        active_masters = (
            RESTORE_MASTER_KEYS | RESTORE_DATA_KEYS
            if mode in {"full_replace", "merge"}
            else RESTORE_MASTER_KEYS
            if mode == "master_replace"
            else RESTORE_DATA_KEYS
        )
        for master_name, label in master_labels.items():
            value = master_data.get(master_name)
            count = (
                len(value) if isinstance(value, (dict, list))
                else int(value is not None)
            )
            if master_name not in master_data:
                action = "Dipertahankan (tidak ada di Sheet)"
            elif value is None:
                action = "Dipertahankan (tidak ada di backup)"
            else:
                action = "Akan diganti"
            if master_name in active_masters and mode == "merge":
                action = (
                    "Akan digabung"
                    if value not in (None, {}, [])
                    else "Tidak ada item baru"
                )
            if master_name not in active_masters:
                action = "Tidak diubah oleh mode ini"
            preview_rows.append(
                {"Data": label, "Baris/item": count, "Tindakan": action}
            )
    return pd.DataFrame(preview_rows)


def _restore_google_sheet_data(data_gs: dict, mode: str = "full_replace"):
    if not isinstance(data_gs, dict):
        raise RuntimeError("Data dari Google Sheet tidak valid.")

    # Jika yang masuk ternyata snapshot penuh (datasets + master_data), arahkan ke restore snapshot penuh
    if isinstance(data_gs.get("datasets"), dict) and isinstance(data_gs.get("master_data"), dict):
        local_snapshot = load_supabase_backup_data()
        merged_snapshot = {
            **local_snapshot,
            **data_gs,
            "datasets": {**local_snapshot["datasets"], **data_gs["datasets"]},
            "master_data": {
                **local_snapshot["master_data"],
                **data_gs["master_data"],
            },
        }
        merged_snapshot.pop("snapshot_sha256", None)
        return restore_supabase_backup(merged_snapshot, mode=mode)

    local_snapshot = load_supabase_backup_data()
    merged_snapshot = {
        **local_snapshot,
        "datasets": {**local_snapshot["datasets"], **data_gs},
    }
    merged_snapshot.pop("snapshot_sha256", None)
    return restore_supabase_backup(merged_snapshot, mode=mode)


def render_google_sheet_backup_controls():
    pending_restore_key = "admin_pending_data_restore"
    with st.expander("☁️ Backup & Load Data", expanded=True):
        st.caption(
            "Snapshot Supabase mencakup data aplikasi, termasuk master Warkop/LKK, "
            "status kunjungan, data Event, dan GeoJSON. Google Sheets tetap mengikuti "
            "daftar tab backup yang dikonfigurasi."
        )

        try:
            pending_entries = pending_supabase_entry_count()
        except RuntimeError as exc:
            pending_entries = 0
            st.error(str(exc))
        if pending_entries:
            st.warning(f"Ada {pending_entries} entry yang belum tersinkron ke Supabase.")
            if st.button("🔁 Coba sinkronkan entry tertunda", key="retry_supabase_entries"):
                try:
                    with st.spinner("Menyinkronkan entry tertunda ke Supabase..."):
                        flush_transaction_journal()
                        flush_supabase_entry_queue()
                        remaining_entries = pending_supabase_entry_count()
                    if remaining_entries:
                        st.warning(f"{remaining_entries} entry masih menunggu sinkronisasi.")
                    else:
                        st.success("Semua entry tertunda berhasil disinkronkan.")
                except (OSError, RuntimeError) as exc:
                    st.error(f"Gagal menyinkronkan entry tertunda: {exc}")

        col_backup_gs, col_backup_supabase = st.columns(2)
        with col_backup_gs:
            btn_backup_gs = st.button(
                "⬆️ Backup ke Sheet",
                width="stretch",
                key="backup_google_sheet",
            )
        with col_backup_supabase:
            btn_backup_supabase = st.button(
                "⬆️ Backup ke Supabase",
                width="stretch",
                key="backup_supabase",
            )
        try:
            backup_choices = {
                item["id"]: _format_waktu_wib(
                    pd.Timestamp(item["created_at"]).tz_convert("Asia/Jakarta").tz_localize(None)
                )
                for item in list_supabase_backups()
            }
        except (RuntimeError, KeyError, TypeError, ValueError) as exc:
            backup_choices = {}
            st.caption(f"Daftar backup Supabase belum tersedia: {exc}")
        selected_backup_id = st.selectbox(
            "Versi backup Supabase yang akan dimuat (terbaru paling atas)",
            options=list(backup_choices),
            format_func=lambda value: backup_choices.get(value, str(value)),
            key="supabase_backup_version",
        )
        col_load_gs, col_load_supabase = st.columns(2)
        with col_load_gs:
            btn_load_gs = st.button(
                "⬇️ Load dari Sheet",
                width="stretch",
                key="load_google_sheet",
            )
        with col_load_supabase:
            btn_load_supabase = st.button(
                "⬇️ Load dari Supabase",
                width="stretch",
                key="load_supabase",
            )

        if btn_backup_gs:
            try:
                with st.spinner("Mem-backup data ke Google Sheet..."):
                    snapshot = load_supabase_backup_data()
                    payload = {
                        "action": "backup",
                        "backup_version": snapshot.get("backup_version", 1),
                        "datasets": snapshot["datasets"],
                        "master_data": snapshot["master_data"],
                    }
                    res_json = validate_google_sheet_backup_response(
                        post_google_sheet(payload)
                    )
                    if res_json.get("status") == "success":
                        st.success("✅ " + res_json.get("message", "Backup berhasil!"))
            except GoogleSheetBackupUnverifiedError as e:
                st.warning(str(e))
            except Exception as e:
                st.error(f"Error backup: {e}")

        if btn_backup_supabase:
            try:
                with st.spinner("Mem-backup data ke Supabase..."):
                    _post_full_backup()
                    os.environ[_AUTO_RESTORE_ENV_KEY] = json.dumps({"status": "restored"})
                    st.success("✅ Backup berhasil disimpan ke Supabase.")
            except Exception as e:
                st.error(f"Error backup Supabase: {e}")

        if btn_load_supabase:
            try:
                with st.spinner("Memuat backup terbaru dari Supabase..."):
                    backup = (
                        get_supabase_backup_by_id(selected_backup_id)
                        if selected_backup_id is not None
                        else get_latest_supabase_backup()
                    )
                    snapshot = backup["data"]
                    _backup_restore_preview("Supabase", snapshot)
                    st.session_state[pending_restore_key] = {
                        "source": "Supabase",
                        "payload": snapshot,
                        "created_at": backup.get("created_at", ""),
                        "is_latest": selected_backup_id in (None, next(iter(backup_choices), None)),
                    }
                    st.session_state["admin_restore_mode"] = "full_replace"
                    st.session_state["confirm_data_restore_understood"] = False
            except Exception as e:
                st.error(f"Error load Supabase: {e}")

        if btn_load_gs:
            try:
                with st.spinner("Memuat data dari Google Sheet..."):
                    res_json = post_google_sheet(
                        {"action": "load"}
                    )
                    if res_json.get("status") == "success" or res_json.get("ok") is True:
                        raw_data_gs = res_json.get("data", {})
                        has_full_snapshot = (
                            isinstance(raw_data_gs, dict)
                            and isinstance(raw_data_gs.get("datasets"), dict)
                            and isinstance(raw_data_gs.get("master_data"), dict)
                        )
                        if has_full_snapshot:
                            validate_google_sheet_load_response(raw_data_gs)
                            _backup_restore_preview("Google Sheet (Full)", raw_data_gs)
                            st.session_state[pending_restore_key] = {
                                "source": "Google Sheet (Full)",
                                "payload": raw_data_gs,
                                "created_at": raw_data_gs.get("restored_at", ""),
                            }
                        else:
                            data_gs = (
                                raw_data_gs.get("datasets", raw_data_gs)
                                if isinstance(raw_data_gs, dict)
                                else {}
                            )
                            _backup_restore_preview("Google Sheet", data_gs)
                            st.session_state[pending_restore_key] = {
                                "source": "Google Sheet",
                                "payload": data_gs,
                                "created_at": "",
                            }
                        st.session_state["admin_restore_mode"] = "full_replace"
                        st.session_state["confirm_data_restore_understood"] = False
                    else:
                        st.error("❌ " + res_json.get("message", "Gagal load."))
            except Exception as e:
                st.error(f"Error load: {e}")

        pending_restore = st.session_state.get(pending_restore_key)
        if pending_restore:
            source = pending_restore["source"]
            payload = pending_restore["payload"]
            selected_mode = st.selectbox(
                "Mode pemulihan",
                options=list(RESTORE_MODE_LABELS),
                format_func=lambda value: RESTORE_MODE_LABELS[value],
                key="admin_restore_mode",
            )
            try:
                preview = _backup_restore_preview(source, payload, selected_mode)
            except (RuntimeError, TypeError, ValueError) as exc:
                st.error(f"Pratinjau backup tidak dapat dibuat: {exc}")
                st.session_state.pop(pending_restore_key, None)
            else:
                is_full_backup_source = source in {"Supabase", "Google Sheet (Full)"}
                st.markdown("#### Pratinjau pemulihan")
                if is_full_backup_source:
                    created_at = pending_restore.get("created_at") or "tidak tersedia"
                    st.warning(
                        f"Backup {source} ({created_at}); mode **{RESTORE_MODE_LABELS[selected_mode]}**. "
                        "Pratinjau di bawah menunjukkan data yang akan berubah."
                    )
                else:
                    st.warning(
                        f"Mode **{RESTORE_MODE_LABELS[selected_mode]}**. "
                        "Dataset yang tidak tercantum di snapshot tidak diubah."
                    )
                st.dataframe(preview, hide_index=True, width="stretch")

                warkop_rows = preview.loc[
                    preview["Data"] == "Master Warkop/LKK",
                    "Baris/item"
                ]

                geotag_rows = preview.loc[
                    preview["Data"] == "Titik Warkop/LKK dengan geotag",
                    "Baris/item"
                ]

                warkop_count = (
                    int(warkop_rows.iloc[0])
                    if not warkop_rows.empty
                    else 0
                )

                geotag_count = (
                    int(geotag_rows.iloc[0])
                    if not geotag_rows.empty
                    else 0
                )

                if geotag_count < warkop_count:
                    st.warning(
                        f"Backup ini memiliki geotag untuk {geotag_count} dari "
                        f"{warkop_count} titik Warkop/LKK. Pemulihan dapat mengganti "
                        "master lokasi yang saat ini memiliki koordinat lebih lengkap."
                    )
                st.checkbox(
                    "Saya memahami bahwa pemulihan dapat mengganti data lokal.",
                    key="confirm_data_restore_understood",
                )
                confirm_col, cancel_col = st.columns(2)
                with confirm_col:
                    confirm_restore = st.button(
                        "Pulihkan data",
                        key="confirm_admin_data_restore",
                        type="primary",
                        width="stretch",
                        disabled=not st.session_state.get(
                            "confirm_data_restore_understood", False
                        ),
                    )
                with cancel_col:
                    cancel_restore = st.button(
                        "Batal",
                        key="cancel_admin_data_restore",
                        width="stretch",
                    )

                if cancel_restore:
                    st.session_state.pop(pending_restore_key, None)
                    st.rerun()
                if confirm_restore:
                    try:
                        with st.spinner(f"Memulihkan data dari {source}..."):
                            if is_full_backup_source:
                                restore_summary = restore_supabase_backup(
                                    payload, mode=selected_mode
                                )
                                if source == "Supabase":
                                    captured = payload.get("captured_at") or pending_restore.get("created_at")
                                    if (
                                        selected_mode in {"full_replace", "data_replace", "merge"}
                                        and pending_restore.get("is_latest")
                                    ):
                                        restore_newer_event_backup(pending_restore.get("created_at", ""))
                                    if selected_mode in {"full_replace", "data_replace", "merge"}:
                                        restore_summary["replay"] = replay_supabase_entries_into_local(captured)
                                    os.environ[_AUTO_RESTORE_ENV_KEY] = json.dumps({"status": "restored"})
                            else:
                                restore_summary = _restore_google_sheet_data(
                                    payload, mode=selected_mode
                                )
                    except Exception as e:
                        st.error(f"Gagal memulihkan data: {e}")
                    else:
                        st.session_state.pop(pending_restore_key, None)
                        dataset_summary = ", ".join(
                            f"{name}: {count} baris"
                            for name, count in restore_summary["datasets"].items()
                        ) or f"{restore_summary['files_written']} file"
                        replay = restore_summary.get("replay", {})
                        replay_counts = [
                            sum(replay.get(action, {}).values())
                            for action in ("inserted", "updated", "deleted")
                        ]
                        replay_text = (
                            f" Replay entry: {replay_counts[0]} insert, "
                            f"{replay_counts[1]} update, {replay_counts[2]} delete."
                            if replay
                            else ""
                        )
                        st.success(
                            f"✅ Data berhasil dipulihkan dari {source} "
                            f"dengan mode {RESTORE_MODE_LABELS[selected_mode]}. "
                            f"Hasil: {dataset_summary}; {restore_summary['files_written']} file. "
                            f"Safety snapshot: {restore_summary['safety_snapshot']}."
                            f"{replay_text}"
                        )
                        st.rerun()


def render_admin_data_backup():
    st.markdown("## ☁️ Backup & Unduh Data")
    st.caption("Kelola backup dan ekspor rekap. Pemulihan data menampilkan pratinjau sebelum diterapkan.")
    render_google_sheet_backup_controls()

    st.markdown("### 📥 Unduh Data Utama")
    st.caption(
        "File Excel berisi 2 sheet: **Rekap Laporan SPG** dan "
        "**Rekap Kontak Supervisi**."
    )

    @st.cache_data(show_spinner="Menyiapkan file Excel...")
    def _build_rekap_excel_bytes(laporan_signature: str, supervisi_signature: str) -> bytes:
        df_lap = load_database()
        df_sup = load_supervisi_database()

        if df_lap is None or df_lap.empty:
            df_lap = pd.DataFrame(columns=EXPECTED_COLUMNS)
        if df_sup is None or df_sup.empty:
            df_sup = pd.DataFrame(columns=EXPECTED_SUPERVISI_COLUMNS)

        buffer = BytesIO()
        with pd.ExcelWriter(buffer, engine="xlsxwriter") as writer:
            df_lap.to_excel(writer, sheet_name="Rekap_Laporan_SPG", index=False)
            df_sup.to_excel(writer, sheet_name="Rekap_Kontak_Supervisi", index=False)
        return buffer.getvalue()

    laporan = load_database()
    supervisi = load_supervisi_database()
    laporan_signature = f"{_file_mtime(DB_FILE)}_{len(laporan)}"
    supervisi_signature = (
        f"{_file_mtime(DB_SUPERVISI_KONTAK_FILE)}_{len(supervisi)}"
    )
    st.download_button(
        "⬇️ Download Semua Rekap (Excel, 2 Sheet)",
        data=_build_rekap_excel_bytes(laporan_signature, supervisi_signature),
        file_name="rekap_semua_data.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
        key="download_rekap_all_excel_admin",
    )

    st.markdown("#### 🧹 Pembersihan Antrean Entry Supabase")
    st.caption(
        "Gunakan tombol ini jika antrean entry tertunda (`supabase_entry_sync_queue.json`) sudah ter-cover oleh backup penuh atau berisi data lama yang gagal disinkronkan."
    )

    if st.button("🗑️ Kosongkan Antrean Entry Tertunda", key="btn_clear_supabase_queue"):
        cleared = clear_supabase_entry_queue()
        st.cache_data.clear()
        st.success(f"✅ Antrean entry Supabase berhasil dikosongkan ({cleared:,} entry dibersihkan).")
        st.rerun()
