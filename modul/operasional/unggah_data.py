
def render_admin_upload_data():
    st.markdown("## 📤 Upload Data Penjualan & Supervisi")
    rekap_tab, supabase_tab, sales_tab, supervisi_tab = st.tabs(
        [
            "📦 Rekap Lengkap (Excel)",
            "☁️ Upload CSV from Supabase",
            "📊 Penjualan",
            "🧾 Supervisi",
        ]
    )
    import_kwargs = dict(
        sales_path=DB_FILE,
        sales_columns=EXPECTED_COLUMNS,
        supervisi_path=DB_SUPERVISI_KONTAK_FILE,
        supervisi_columns=EXPECTED_SUPERVISI_COLUMNS,
        import_atomic=import_transactions_atomic,
        parse_waktu=_parse_waktu_datetime,
    )
    with rekap_tab:
        render_import_rekap_excel(**import_kwargs)
    with supabase_tab:
        render_import_supabase_csv_with_mode(**import_kwargs)
    with sales_tab:
        render_admin_upload_sales()
    with supervisi_tab:
        render_admin_upload_supervisi()


BUDGET_MONTH_NAMES = (
    "Januari",
    "Februari",
    "Maret",
    "April",
    "Mei",
    "Juni",
    "Juli",
    "Agustus",
    "September",
    "Oktober",
    "November",
    "Desember",
)
BUDGET_REPORT_COLUMNS = [
    "Tahun",
    "Bulan",
    "Nama_Team",
    "Hari_Team_Aktif",
    "SPG_Hari",
    "Fee_SPG",
    "Fee_Supervisi",
    "Management_Fee",
    "Total_Biaya",
    "Omset_Rp",
    "Cost_Ratio",
]
SPG_COST_RATIO_COLUMNS = [
    "Peringkat",
    "Nama_SPG",
    "Hari_SPG_Aktif",
    "Fee_SPG",
    "Omset_Rp",
    "Cost_Ratio",
]
BUDGET_EVALUATION_TABS = (
    "Total Biaya SPG",
    "Cost Ratio Team",
    "Cost Ratio per SPG",
)
