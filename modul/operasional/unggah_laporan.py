

def render_admin_upload_sales():
    st.markdown("## 📤 Upload Data Penjualan (XLSX & CSV)")
    st.caption("Unggah file rekap penjualan harian format `.xlsx` (sheet `Data_Penjualan`) atau `.csv`.")

    uploaded_file = st.file_uploader(
        "Pilih file penjualan (.xlsx atau .csv)",
        type=["xlsx", "csv"],
        key="admin_upload_sales_file",
    )
    if uploaded_file is None:
        st.info("Silakan pilih file `.xlsx` atau `.csv` untuk memulai pratinjau dan import.")
        if st.button("⬅️ Kembali ke Dashboard", key="btn_back_upload_sales_empty"):
            st.session_state["admin_view"] = "Dashboard"
            st.rerun()
        return

    try:
        df_incoming = parse_uploaded_sales_file(uploaded_file)
        if "Waktu" in df_incoming.columns:
            df_incoming = df_incoming.copy()
            df_incoming["Waktu"] = _normalize_waktu_to_wib(df_incoming["Waktu"])
    except Exception as exc:
        st.error(f"Gagal membaca file: {exc}")
        return

    col1, col2, col3 = st.columns(3)
    col1.metric("Jumlah Baris", f"{len(df_incoming):,}")
    col2.metric("Total Bungkus", f"{int(df_incoming['Jumlah_Bungkus'].sum()):,}")
    col3.metric("Jumlah Brand Unik", f"{df_incoming['Brand_Rokok'].nunique():,}")

    st.dataframe(df_incoming.head(20), width="stretch", hide_index=True)

    import_mode = st.radio(
        "Mode penyimpanan ke database lokal (`rekap_laporan_spg.csv`)",
        options=["Gabungkan & Hapus Duplikat", "Timpa Seluruh Data Lama"],
        index=0,
        key="admin_upload_sales_mode",
    )
    is_overwrite = import_mode == "Timpa Seluruh Data Lama"
    if is_overwrite:
        st.warning("Mode Timpa akan mengganti SELURUH data penjualan lokal dengan isi file. Backup CSV lama dibuat otomatis sebelum penggantian. Transaksi baru yang masuk setelah impor tetap dapat ditambahkan.")
        st.info("Perhatian: riwayat transaksi di Supabase tidak dihapus. Saat startup/replay, transaksi lama dari Supabase mungkin muncul kembali. Gunakan mode ini hanya setelah memastikan strategi sinkronisasi data Anda.")
        confirm_overwrite = st.checkbox(
            "Saya memahami bahwa seluruh data penjualan lokal lama akan diganti.",
            key="admin_upload_sales_confirm_overwrite",
        )
    else:
        confirm_overwrite = True
    sync_supabase = st.checkbox(
        "Antrikan / sinkronkan juga ke Supabase (jika tersedia)",
        value=False,
        key="admin_upload_sales_sync_supa",
        disabled=is_overwrite,
    )

    c_save, c_back = st.columns([1, 1])
    with c_save:
        if st.button("💾 Proses & Simpan Data Penjualan", type="primary", width="stretch", key="btn_save_uploaded_sales"):
            if not confirm_overwrite:
                st.error("Centang konfirmasi Timpa Seluruh Data Lama terlebih dahulu.")
                st.stop()
            if df_incoming.empty:
                st.error("File penjualan tidak berisi transaksi. Impor dibatalkan.")
                st.stop()
            try:
                df_final = import_transactions_atomic(
                df_incoming, import_mode, DB_FILE, EXPECTED_COLUMNS,
                    ["Waktu", "Promotor", "Nama_SPG", "Warkop_LKK", "Brand_Rokok", "Nama_Konsumen", "Jumlah_Bungkus"],
                )
            except (OSError, RuntimeError, ValueError) as exc:
                st.error(f"Impor dibatalkan: {exc}")
                st.stop()

            if sync_supabase and not is_overwrite:
                clean_records = _sanitize_json_payload(
                    df_incoming.astype(object).where(pd.notna(df_incoming), None).to_dict(orient="records")
                )
                for row in clean_records:
                    enqueue_supabase_entry("spg_sale", row)
                try:
                    flush_supabase_entry_queue()
                except Exception as exc:
                    st.warning(
                        f"Data tersimpan lokal & masuk antrean, tetapi sinkronisasi langsung ke Supabase tertunda: {exc}"
                    )

            st.success(f"✅ Berhasil menyimpan {len(df_incoming):,} baris. Total data aktif sekarang: {len(df_final):,} baris.")
    with c_back:
        if st.button("⬅️ Kembali ke Dashboard", width="stretch", key="btn_back_upload_sales"):
            st.session_state["admin_view"] = "Dashboard"
            st.rerun()


def parse_uploaded_supervisi_file(uploaded_file) -> pd.DataFrame:
    file_name = (getattr(uploaded_file, "name", "") or "").lower()
    if file_name.endswith(".xlsx"):
        excel_file = pd.ExcelFile(uploaded_file)
        sheet_name = (
            "Rekap_Kontak_Supervisi"
            if "Rekap_Kontak_Supervisi" in excel_file.sheet_names
            else excel_file.sheet_names[0]
        )
        frame = pd.read_excel(excel_file, sheet_name=sheet_name)
    elif file_name.endswith(".csv"):
        frame = pd.read_csv(uploaded_file)
    else:
        raise ValueError("Format file harus berupa .xlsx atau .csv.")

    frame.columns = [str(column).strip() for column in frame.columns]
    required_columns = [
        "Waktu",
        "Promotor",
        "Kota_Kab",
        "Kecamatan",
        "Warkop_LKK",
        "Jumlah_Kontak_Manual",
    ]
    missing_columns = [
        column for column in required_columns if column not in frame.columns
    ]
    if missing_columns:
        raise ValueError(
            "Kolom wajib tidak ditemukan: " + ", ".join(missing_columns)
        )

    for column in EXPECTED_SUPERVISI_COLUMNS:
        if column not in frame.columns:
            frame[column] = "-"
    frame = frame[EXPECTED_SUPERVISI_COLUMNS].copy()
    frame["Waktu"] = _normalize_waktu_to_wib(frame["Waktu"])
    frame["Jumlah_Kontak_Manual"] = pd.to_numeric(
        frame["Jumlah_Kontak_Manual"], errors="coerce"
    )
    invalid_contacts = (
        frame["Jumlah_Kontak_Manual"].isna()
        | frame["Jumlah_Kontak_Manual"].lt(0)
        | frame["Jumlah_Kontak_Manual"].mod(1).ne(0)
    )
    if invalid_contacts.any():
        rows = (frame.index[invalid_contacts] + 2).tolist()
        row_labels = ", ".join(str(row) for row in rows[:10])
        more = " dan lainnya" if len(rows) > 10 else ""
        raise ValueError(
            "Jumlah_Kontak_Manual harus berupa bilangan bulat ≥ 0 pada baris "
            f"{row_labels}{more}."
        )
    frame["Jumlah_Kontak_Manual"] = frame["Jumlah_Kontak_Manual"].astype(int)
    for column in (
        "Promotor",
        "Plat_Mobil",
        "Kota_Kab",
        "Kecamatan",
        "Warkop_LKK",
        "Alamat_Warkop",
    ):
        frame[column] = frame[column].fillna("-").astype(str).str.strip()

    return frame


def render_admin_upload_supervisi():
    st.markdown("## 📤 Upload Data Laporan Supervisi (XLSX & CSV)")
    st.caption(
        "Unggah data jumlah kontak konsumen Supervisi. File Excel akan memakai "
        "sheet `Rekap_Kontak_Supervisi` jika tersedia, selain itu sheet pertama."
    )

    uploaded_file = st.file_uploader(
        "Pilih file laporan Supervisi (.xlsx atau .csv)",
        type=["xlsx", "csv"],
        key="admin_upload_supervisi_file",
    )
    if uploaded_file is None:
        st.info("Silakan pilih file untuk melihat pratinjau dan mengimpor laporan Supervisi.")
        if st.button(
            "⬅️ Kembali ke Dashboard",
            key="btn_back_upload_supervisi_empty",
        ):
            st.session_state["admin_view"] = "Dashboard"
            st.rerun()
        return

    try:
        incoming = parse_uploaded_supervisi_file(uploaded_file)
    except Exception as exc:
        st.error(f"Gagal membaca file laporan Supervisi: {exc}")
        return

    col1, col2 = st.columns(2)
    col1.metric("Jumlah Baris", f"{len(incoming):,}")
    col2.metric(
        "Total Kontak Konsumen",
        f"{int(incoming['Jumlah_Kontak_Manual'].sum()):,}",
    )
    st.dataframe(incoming.head(20), width="stretch", hide_index=True)

    import_mode = st.radio(
        f"Mode penyimpanan ke database lokal (`{DB_SUPERVISI_KONTAK_FILE}`)",
        options=["Gabungkan & Hapus Duplikat", "Timpa Seluruh Data Lama"],
        index=0,
        key="admin_upload_supervisi_mode",
    )
    is_overwrite = import_mode == "Timpa Seluruh Data Lama"
    if is_overwrite:
        st.warning(
            "Mode Timpa akan mengganti SELURUH data laporan Supervisi lokal dengan isi file. "
            "Backup CSV lama dibuat otomatis sebelum penggantian. Laporan baru yang masuk "
            "setelah impor tetap dapat ditambahkan."
        )
        st.info(
            "Perhatian: riwayat laporan Supervisi di Supabase tidak dihapus. "
            "Saat startup/replay, laporan lama dari Supabase mungkin muncul kembali. "
            "Gunakan mode ini hanya setelah memastikan strategi sinkronisasi data Anda."
        )
        confirm_overwrite = st.checkbox(
            "Saya memahami bahwa seluruh data laporan Supervisi lokal lama akan diganti.",
            key="admin_upload_supervisi_confirm_overwrite",
        )
    else:
        confirm_overwrite = True
    sync_supabase = st.checkbox(
        "Antrikan / sinkronkan juga ke Supabase (jika tersedia)",
        value=False,
        key="admin_upload_supervisi_sync_supa",
        disabled=is_overwrite,
    )

    save_column, back_column = st.columns(2)
    with save_column:
        if st.button(
            "💾 Proses & Simpan Laporan Supervisi",
            type="primary",
            width="stretch",
            key="btn_save_uploaded_supervisi",
        ):
            if not confirm_overwrite:
                st.error("Centang konfirmasi Timpa Seluruh Data Lama terlebih dahulu.")
                st.stop()
            if incoming.empty:
                st.error("File laporan Supervisi tidak berisi data. Impor dibatalkan.")
                st.stop()
            try:
                final = import_transactions_atomic(
                    incoming,
                    import_mode,
                    DB_SUPERVISI_KONTAK_FILE,
                    EXPECTED_SUPERVISI_COLUMNS,
                    [
                        "Waktu",
                        "Promotor",
                        "Kota_Kab",
                        "Kecamatan",
                        "Warkop_LKK",
                        "Jumlah_Kontak_Manual",
                    ],
                )
            except (OSError, RuntimeError, ValueError) as exc:
                st.error(f"Impor dibatalkan: {exc}")
                st.stop()

            if sync_supabase and not is_overwrite:
                clean_records = _sanitize_json_payload(
                    incoming.astype(object)
                    .where(pd.notna(incoming), None)
                    .to_dict(orient="records")
                )
                for row in clean_records:
                    enqueue_supabase_entry("supervisor_report", row)
                try:
                    flush_supabase_entry_queue()
                except Exception as exc:
                    st.warning(
                        "Data tersimpan lokal dan masuk antrean, tetapi sinkronisasi "
                        f"langsung ke Supabase tertunda: {exc}"
                    )

            st.success(
                f"Berhasil mengimpor {len(incoming):,} baris. "
                f"Total laporan Supervisi sekarang: {len(final):,} baris."
            )
    with back_column:
        if st.button(
            "⬅️ Kembali ke Dashboard",
            width="stretch",
            key="btn_back_upload_supervisi",
        ):
            st.session_state["admin_view"] = "Dashboard"
            st.rerun()
