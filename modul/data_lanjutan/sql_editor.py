
# ====================================================
# ADMIN: EDITOR SQL SUPABASE
# ====================================================
# Source: pages/admin/sql_editor.py

def _normalize_uuid_value(value):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return value

    if isinstance(value, uuid.UUID):
        return str(value)

    if isinstance(value, (bytes, bytearray)) and len(value) == 16:
        return str(uuid.UUID(bytes=bytes(value)))

    obj = None
    if isinstance(value, dict):
        obj = value
    elif isinstance(value, str):
        current = value.strip()
        # Coba decode hingga 2 lapis untuk menangani JSON string yang ter-encode ganda
        for _ in range(2):
            if not isinstance(current, str):
                break
            s = current.strip()
            if s.startswith("{") and s.endswith("}"):
                try:
                    parsed = json.loads(s)
                    current = parsed
                except json.JSONDecodeError:
                    break
            else:
                break
        if isinstance(current, dict):
            obj = current

    if isinstance(obj, dict) and len(obj) == 16 and all(str(i) in obj for i in range(16)):
        try:
            raw_bytes = bytes(int(obj[str(i)]) for i in range(16))
            return str(uuid.UUID(bytes=raw_bytes))
        except (ValueError, TypeError):
            return value

    return value


def _normalize_uuid_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    normalized = df.copy()
    for col in normalized.columns:
        normalized[col] = normalized[col].map(_normalize_uuid_value)
    return normalized


def _build_lkk_date_sql(nama_lkk, tanggal):
    """Susun query pencarian app_entries berdasarkan nama LKK/Warkop dan tanggal."""
    nama = (nama_lkk or "").strip()
    lines = [
        "SELECT id, entry_type, created_at, data",
        "FROM public.app_entries",
        f"WHERE created_at::date = DATE '{tanggal.isoformat()}'",
    ]
    if nama:
        # Escape agar aman di literal SQL; % dan _ diperlakukan sebagai teks biasa.
        pola = (
            nama.replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
            .replace("'", "''")
        )
        lines.append(f" AND data->>'Warkop_LKK' ILIKE '{pola}'")
    lines += ["ORDER BY created_at DESC, id DESC", "LIMIT 100;"]
    return "\n".join(lines)


def _master_lkk_options():
    """Daftar nama LKK/Warkop unik dari master data, untuk quick search."""
    try:
        df = load_master_lokasi_excel()
    except Exception:
        return []
    if "Nama Warkop / LKK" not in df.columns:
        return []
    names = df["Nama Warkop / LKK"].astype(str).str.strip()
    return sorted({n for n in names if n}, key=str.casefold)


def _sync_sql_from_lkk_filter():
    tanggal = st.session_state.get("supabase_sql_filter_date")
    if not tanggal:
        return
    st.session_state["supabase_sql_query"] = _build_lkk_date_sql(
        st.session_state.get("supabase_sql_filter_lkk", ""),
        tanggal,
    )


def render_admin_sql_editor():
    st.markdown("## 🛠️ SQL Editor Supabase")
    st.caption("Jalankan query PostgreSQL langsung ke database Supabase.")
    st.warning(
        "Query dapat mengubah atau menghapus data permanen. Gunakan role database "
        "dengan hak akses minimum yang diperlukan."
    )
    st.info(
        "Untuk backup/restore snapshot lengkap aplikasi, gunakan **Dashboard Utama → "
        "Backup & Load Data**. Editor ini menjalankan SQL dan dapat memuat file `.sql`."
    )

    try:
        get_supabase_database_url()
    except RuntimeError as exc:
        st.error(str(exc))

    st.markdown("#### 🔎 Cari data berdasarkan LKK/Warkop & tanggal")
    col_lkk, col_tgl = st.columns([3, 2])
    with col_lkk:
        st.selectbox(
            "Nama LKK/Warkop (ketik untuk mencari)",
            options=_master_lkk_options(),
            index=None,
            placeholder="Ketik nama LKK/Warkop...",
            key="supabase_sql_filter_lkk",
            help="Daftar diambil dari Master Data LKK/Warkop. Kosongkan untuk semua LKK pada tanggal tersebut.",
            on_change=_sync_sql_from_lkk_filter,
        )
    with col_tgl:
        st.date_input(
            "Tanggal",
            value=datetime.now(WIB_TIMEZONE).date(),
            key="supabase_sql_filter_date",
            format="YYYY-MM-DD",
            on_change=_sync_sql_from_lkk_filter,
        )
    if "supabase_sql_query" not in st.session_state:
        _sync_sql_from_lkk_filter()

    uploaded_sql = st.file_uploader(
        "Unggah skrip SQL untuk dimuat ke editor",
        type=["sql"],
        key="supabase_sql_upload",
    )
    if uploaded_sql and st.button("Muat file SQL ke editor", key="supabase_sql_load_file"):
        try:
            st.session_state["supabase_sql_query"] = uploaded_sql.getvalue().decode("utf-8-sig")
        except UnicodeDecodeError:
            st.error("File SQL harus menggunakan encoding UTF-8.")

    with st.form("supabase_sql_editor_form"):
        query = st.text_area(
            "Query / skrip SQL",
            height=280,
            key="supabase_sql_query",
            placeholder="SELECT * FROM public.nama_tabel LIMIT 100;",
        )
        confirm_execution = st.checkbox(
            "Saya memahami query dapat mengubah atau menghapus data Supabase.",
            key="supabase_sql_confirm",
        )
        execute_clicked = st.form_submit_button("▶️ Jalankan SQL", type="primary")

    if execute_clicked:
        if not confirm_execution:
            st.error("Centang konfirmasi sebelum menjalankan SQL.")
        else:
            st.session_state.pop("supabase_sql_results", None)
            try:
                with st.spinner("Menjalankan SQL di Supabase..."):
                    st.session_state["supabase_sql_results"] = execute_supabase_sql(query)
            except (RuntimeError, ValueError) as exc:
                st.error(str(exc))

    results = st.session_state.get("supabase_sql_results", [])
    for index, result in enumerate(results, start=1):
        st.markdown(f"#### Hasil statement {index}")
        if result["columns"]:
            result_frame = pd.DataFrame(result["rows"], columns=result["columns"])
            result_frame = _normalize_uuid_dataframe(result_frame)  # <-- ditaruh di sini
            st.dataframe(result_frame, width="stretch")
            st.download_button(
                "⬇️ Unduh hasil sebagai CSV",
                data=result_frame.to_csv(index=False).encode("utf-8-sig"),
                file_name=f"supabase-query-{index}.csv",
                mime="text/csv",
                key=f"supabase_sql_download_{index}",
            )
            if result["truncated"]:
                st.warning("Hasil dibatasi hingga 1.000 baris.")
            with st.expander("✏️ Edit & upload hasil ini ke aplikasi (tanpa unduh CSV)"):
                render_import_supabase_frame(
                    result_frame,
                    key_prefix=f"sql_import_{index}",
                    truncated=bool(result["truncated"]),
                    sales_path=DB_FILE,
                    sales_columns=EXPECTED_COLUMNS,
                    supervisi_path=DB_SUPERVISI_KONTAK_FILE,
                    supervisi_columns=EXPECTED_SUPERVISI_COLUMNS,
                    import_atomic=import_transactions_atomic,
                    replace_atomic=replace_transactions_atomic,
                    parse_waktu=_parse_waktu_datetime,
                )
        else:
            st.success(f"Berhasil dijalankan. Baris terdampak: {result['rowcount']}.")

    st.stop()
