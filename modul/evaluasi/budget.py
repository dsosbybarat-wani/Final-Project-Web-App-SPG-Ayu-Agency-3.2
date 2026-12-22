

def build_monthly_budget_report(
    sales_df: pd.DataFrame,
) -> pd.DataFrame:
    if sales_df is None or sales_df.empty:
        return pd.DataFrame(columns=BUDGET_REPORT_COLUMNS)

    required_columns = {"Promotor", "Jumlah_Bungkus", "Harga_Konsumen"}
    missing_columns = required_columns - set(sales_df.columns)
    if missing_columns:
        raise ValueError(
            "Data penjualan tidak memiliki kolom yang diperlukan: "
            + ", ".join(sorted(missing_columns))
        )

    work = sales_df.copy()
    if "Tanggal_Date" in work.columns:
        work["Tanggal"] = pd.to_datetime(work["Tanggal_Date"], errors="coerce")
    else:
        work["Tanggal"] = pd.Series(pd.NaT, index=work.index, dtype="datetime64[ns]")

    if "Waktu" in work.columns:
        timestamps = work["Waktu"].astype(str).str.replace(
            r"\s*\(WIB\)$", "", case=False, regex=True
        )
        parsed_times = pd.to_datetime(timestamps, errors="coerce")
        work["Tanggal"] = work["Tanggal"].fillna(parsed_times)
    work["Tanggal"] = work["Tanggal"].dt.normalize()
    work["Tanggal_Date"] = work["Tanggal"].dt.date
    work["Nama_Team"] = work["Promotor"].fillna("").astype(str).str.strip()
    work["_Team_Key"] = work["Nama_Team"].str.casefold().str.split().str.join(" ")
    work = work[
        work["Tanggal"].notna()
        & work["_Team_Key"].ne("")
        & ~work["_Team_Key"].isin({"-", "nan", "none"})
    ].copy()
    if work.empty:
        return pd.DataFrame(columns=BUDGET_REPORT_COLUMNS)

    spg_column = (
        "_Nama_SPG_Clean"
        if "_Nama_SPG_Clean" in work.columns
        else "Nama_SPG"
    )
    if spg_column in work.columns:
        work["_SPG_Key"] = (
            work[spg_column]
            .fillna("")
            .astype(str)
            .str.strip()
            .str.casefold()
            .str.split()
            .str.join(" ")
        )
    else:
        work["_SPG_Key"] = ""
    work["Nama_SPG"] = work["_SPG_Key"]
    if "Nama_Konsumen" not in work.columns:
        work["Nama_Konsumen"] = ""

    work["Jumlah_Bungkus"] = pd.to_numeric(
        work["Jumlah_Bungkus"], errors="coerce"
    ).fillna(0)
    work["Harga_Konsumen"] = pd.to_numeric(
        work["Harga_Konsumen"], errors="coerce"
    ).fillna(0)
    work["Omset_Rp"] = pd.to_numeric(work.get("Omset_Rp"), errors="coerce").fillna(work["Jumlah_Bungkus"] * work["Harga_Konsumen"])

    team_names = work.groupby("_Team_Key", sort=False)["Nama_Team"].first().to_dict()
    daily_sales = work.groupby(
        ["Tanggal", "_Team_Key"], as_index=False
    ).agg(Omset_Rp=("Omset_Rp", "sum"))

    daily_cost = pd.DataFrame(
        columns=[
            "Tanggal",
            "_Team_Key",
            "Jumlah_SPG",
            "Fee_SPG",
            "Fee_Supervisi",
            "Management_Fee",
            "Total_Tagihan_Harian",
        ]
    )
    spg_rows = work[
        work["_SPG_Key"].ne("")
        & ~work["_SPG_Key"].isin({"-", "nan", "none"})
    ].copy()
    if not spg_rows.empty:
        spg_rows["Promotor"] = spg_rows["_Team_Key"]
        from pages.admin.evaluation_advanced import (
            build_daily_team_billing_df,
            build_daily_team_target_report,
        )

        daily_targets, _ = build_daily_team_target_report(spg_rows)
        if not daily_targets.empty:
              # Snapshot berasal dari SEMUA transaksi harian, bukan baris pertama.
            # build_daily_team_target_report sudah menyiapkan snapshot per team/hari.
            daily_targets["Tanggal"] = pd.to_datetime(daily_targets["Tanggal"], errors="coerce").dt.normalize()
            daily_billing = build_daily_team_billing_df(daily_targets)
            daily_billing["Tanggal"] = pd.to_datetime(
                daily_billing["Tanggal"],
                errors="coerce",
            ).dt.normalize()
            daily_billing = daily_billing[daily_billing["Tanggal"].notna()].copy()
            daily_billing["_Team_Key"] = (
                daily_billing["Nama_Team"]
                .fillna("")
                .astype(str)
                .str.strip()
                .str.casefold()
                .str.split()
                .str.join(" ")
            )
            daily_cost = daily_billing[
                [
                    "Tanggal",
                    "_Team_Key",
                    "Jumlah_SPG",
                    "Fee_SPG",
                    "Fee_Supervisi",
                    "Management_Fee",
                    "Total_Tagihan_Harian",
                ]
            ]

    daily = daily_sales.merge(
        daily_cost,
        on=["Tanggal", "_Team_Key"],
        how="outer",
    )
    cost_columns = [
        "Jumlah_SPG",
        "Fee_SPG",
        "Fee_Supervisi",
        "Management_Fee",
        "Total_Tagihan_Harian",
    ]
    daily[cost_columns] = daily[cost_columns].apply(
        pd.to_numeric,
        errors="coerce",
    )
    daily["Omset_Rp"] = pd.to_numeric(
        daily["Omset_Rp"],
        errors="coerce",
    ).fillna(0)
    daily["Nama_Team"] = daily["_Team_Key"].map(team_names)
    daily["Tahun"] = daily["Tanggal"].dt.year
    daily["Bulan"] = daily["Tanggal"].dt.month

    monthly = (
        daily.groupby(["Tahun", "Bulan", "Nama_Team"], as_index=False)
        .agg(
            Hari_Team_Aktif=("Tanggal", "nunique"),
            SPG_Hari=("Jumlah_SPG", "sum"),
            Fee_SPG=("Fee_SPG", lambda x: x.sum(min_count=len(x))),
            Fee_Supervisi=("Fee_Supervisi", lambda x: x.sum(min_count=len(x))),
            Management_Fee=("Management_Fee", lambda x: x.sum(min_count=len(x))),
            Total_Biaya=("Total_Tagihan_Harian", lambda x: x.sum(min_count=len(x))),
            Omset_Rp=("Omset_Rp", "sum"),
        )
        .sort_values(["Tahun", "Bulan", "Nama_Team"])
        .reset_index(drop=True)
    )
    monthly["Cost_Ratio"] = (
        monthly["Total_Biaya"] / monthly["Omset_Rp"]
    ).where(monthly["Omset_Rp"] > 0)
    return monthly[BUDGET_REPORT_COLUMNS]


def build_spg_cost_ratio_report(
    sales_df: pd.DataFrame,
    fee_spg_per_day: int,
    year: int | None = None,
    month: int | None = None,
    team: str | None = None,
) -> pd.DataFrame:
    """Cost Ratio SPG: satu snapshot per SPG/team/tanggal, tidak membaca master aktif."""
    if sales_df is None or sales_df.empty:
        return pd.DataFrame(columns=SPG_COST_RATIO_COLUMNS)
    required = {"Promotor", "Nama_SPG", "Jumlah_Bungkus", "Fee_SPG_Snapshot"}
    missing = required - set(sales_df.columns)
    if missing:
        raise ValueError("Kolom laporan SPG tidak tersedia: " + ", ".join(sorted(missing)))
    work = sales_df.copy()
    if "Tanggal_Date" in work.columns:
        dates = pd.to_datetime(work["Tanggal_Date"], errors="coerce")
    else:
        dates = pd.Series(pd.NaT, index=work.index, dtype="datetime64[ns]")
    if "Waktu" in work.columns:
        fallback = pd.to_datetime(work["Waktu"].astype(str).str.replace(r"\s*\(WIB\)$", "", case=False, regex=True), errors="coerce")
        dates = dates.fillna(fallback)
    work["Tanggal"] = dates.dt.normalize()
    work["_Team_Key"] = work["Promotor"].fillna("").astype(str).str.strip().str.casefold().str.split().str.join(" ")
    work["Nama_SPG"] = work["Nama_SPG"].fillna("").astype(str).str.strip()
    work["_SPG_Key"] = work["Nama_SPG"].str.casefold().str.split().str.join(" ")
    work = work.loc[work["Tanggal"].notna() & ~work["_Team_Key"].isin(["", "-", "nan", "none"]) & ~work["_SPG_Key"].isin(["", "-", "nan", "none"])].copy()
    if year is not None:
        work = work.loc[work["Tanggal"].dt.year == year]
    if month is not None:
        work = work.loc[work["Tanggal"].dt.month == month]
    if team is not None:
        work = work.loc[work["_Team_Key"] == " ".join(str(team).casefold().split())]
    if work.empty:
        return pd.DataFrame(columns=SPG_COST_RATIO_COLUMNS)
    work["Jumlah_Bungkus"] = pd.to_numeric(work["Jumlah_Bungkus"], errors="coerce").fillna(0)
    price = pd.to_numeric(work.get("Harga_Konsumen", pd.Series(index=work.index, dtype=float)), errors="coerce")
    revenue = pd.to_numeric(work.get("Omset_Rp", pd.Series(index=work.index, dtype=float)), errors="coerce")
    work["Omset_Rp"] = revenue.fillna(work["Jumlah_Bungkus"] * price)
    rate = pd.to_numeric(work["Fee_SPG_Snapshot"], errors="coerce")
    if rate.isna().any() or rate.lt(0).any() or not rate.mod(1).eq(0).all():
        raise ValueError("Fee SPG historis kosong atau tidak valid. Verifikasi snapshot transaksi.")
    work["_Rate"] = rate
    keys = ["Tanggal", "_Team_Key", "_SPG_Key"]
    grouped = work.groupby(keys, dropna=False)["_Rate"]
    if grouped.nunique(dropna=False).gt(1).any():
        raise ValueError("Fee SPG berbeda pada SPG/team/tanggal yang sama. Verifikasi snapshot.")
    daily = grouped.first().reset_index()
    fees = daily.groupby("_SPG_Key").agg(Hari_SPG_Aktif=("Tanggal", "size"), Fee_SPG=("_Rate", "sum")).reset_index()
    report = work.groupby("_SPG_Key", as_index=False).agg(Nama_SPG=("Nama_SPG", "first"), Omset_Rp=("Omset_Rp", lambda x: x.sum(min_count=len(x))))
    report = report.merge(fees, on="_SPG_Key", how="left", validate="one_to_one")
    report["Cost_Ratio"] = (report["Fee_SPG"] / report["Omset_Rp"]).where(report["Omset_Rp"] > 0)
    report["Peringkat"] = report["Cost_Ratio"].rank(method="min", ascending=True).astype("Int64")
    return report.sort_values(["Cost_Ratio", "Omset_Rp", "Nama_SPG"], ascending=[True, False, True], na_position="last")[SPG_COST_RATIO_COLUMNS].reset_index(drop=True)


def filter_budget_report(
    report: pd.DataFrame,
    year: int | None = None,
    month: int | None = None,
    team: str | None = None,
) -> pd.DataFrame:
    filtered = report.copy()
    if year is not None:
        filtered = filtered[filtered["Tahun"] == year]
    if month is not None:
        filtered = filtered[filtered["Bulan"] == month]
    if team is not None:
        filtered = filtered[filtered["Nama_Team"] == team]
    return filtered.reset_index(drop=True)


def _normalize_cost_ratio_team_name(name) -> str:
    team_name = "" if pd.isna(name) else str(name).strip()
    team_name = re.sub(
        r"(?:\s+(?:AA(?:\s*-\s*|\s*)\d*|[A-Z](?:(?:\s*-\s*|\s*)\d+)?|\d+)|[-_/]\s*(?:AA(?:\s*-\s*|\s*)\d*|[A-Z](?:(?:\s*-\s*|\s*)\d+)?|\d+))$",
        "",
        team_name,
        flags=re.IGNORECASE,
    )
    return re.sub(r"\s*[-_/]\s*$", "", team_name).strip()


def build_team_cost_ratio_report(
    report: pd.DataFrame,
    year: int | None = None,
    month: int | None = None,
    team: str | None = None,
) -> pd.DataFrame:
    if report is None or report.empty:
        return pd.DataFrame(columns=BUDGET_REPORT_COLUMNS)

    filtered = report.copy()
    if year is not None:
        filtered = filtered[filtered["Tahun"] == year]
    if month is not None:
        filtered = filtered[filtered["Bulan"] == month]
    filtered["_Nama_Team_Canonical"] = filtered["Nama_Team"].map(
        _normalize_cost_ratio_team_name
    )
    if team is not None:
        canonical_team = _normalize_cost_ratio_team_name(team).casefold()
        filtered = filtered[
            filtered["_Nama_Team_Canonical"].str.casefold() == canonical_team
        ]
    if filtered.empty:
        return pd.DataFrame(columns=BUDGET_REPORT_COLUMNS)

    additive_columns = [
        "Hari_Team_Aktif",
        "SPG_Hari",
        "Fee_SPG",
        "Fee_Supervisi",
        "Management_Fee",
        "Total_Biaya",
        "Omset_Rp",
    ]
    grouped = (
        filtered.groupby(
            ["Tahun", "Bulan", "_Nama_Team_Canonical"],
            as_index=False,
            sort=False,
        )[additive_columns]
        .sum(min_count=1)
        .rename(columns={"_Nama_Team_Canonical": "Nama_Team"})
    )
    grouped["Cost_Ratio"] = (
        grouped["Total_Biaya"] / grouped["Omset_Rp"]
    ).where(grouped["Omset_Rp"] > 0)
    return (
        grouped[BUDGET_REPORT_COLUMNS]
        .sort_values(["Tahun", "Bulan", "Nama_Team"])
        .reset_index(drop=True)
    )


def _format_budget_month(month: int) -> str:
    return BUDGET_MONTH_NAMES[int(month) - 1]


def _format_budget_rupiah(value) -> str:
    """Format rupiah without coercing missing historical costs into zero."""
    if pd.isna(value):
        return "Belum terverifikasi"
    try:
        amount = float(value)
        if not math.isfinite(amount):
            return "Belum terverifikasi"
        return f"Rp {int(round(amount)):,}".replace(",", ".")
    except (TypeError, ValueError, OverflowError):
        return "Belum terverifikasi"


def _prepare_budget_display_table(
    report: pd.DataFrame,
    include_ratio: bool,
) -> pd.DataFrame:
    table = report.copy()
    table["Bulan"] = table["Bulan"].map(_format_budget_month)
    currency_columns = [
        "Fee_SPG",
        "Fee_Supervisi",
        "Management_Fee",
        "Total_Biaya",
    ]
    for column in currency_columns:
        table[column] = table[column].map(_format_budget_rupiah)
    if include_ratio:
        table["Omset_Rp"] = table["Omset_Rp"].map(_format_budget_rupiah)
        table["Cost_Ratio"] = table["Cost_Ratio"].map(
            lambda value: "—" if pd.isna(value) else f"{value * 100:.2f}%"
        )
        table = table.rename(
            columns={
                "Nama_Team": "Nama Team",
                "Hari_Team_Aktif": "Hari Aktif",
                "SPG_Hari": "SPG-Hari",
                "Fee_SPG": "Fee SPG",
                "Fee_Supervisi": "Fee Supervisi",
                "Management_Fee": "Management Fee",
                "Total_Biaya": "Total Biaya",
                "Omset_Rp": "Omzet Penjualan",
                "Cost_Ratio": "Cost Ratio",
            }
        )
        return table[
            [
                "Tahun",
                "Bulan",
                "Nama Team",
                "Hari Aktif",
                "SPG-Hari",
                "Fee SPG",
                "Fee Supervisi",
                "Management Fee",
                "Total Biaya",
                "Omzet Penjualan",
                "Cost Ratio",
            ]
        ]

    table = table.rename(
        columns={
            "Nama_Team": "Nama Team",
            "Hari_Team_Aktif": "Hari Aktif",
            "SPG_Hari": "SPG-Hari",
            "Fee_SPG": "Fee SPG",
            "Fee_Supervisi": "Fee Supervisi",
            "Management_Fee": "Management Fee",
            "Total_Biaya": "Total Biaya",
        }
    )
    return table[
        [
            "Tahun",
            "Bulan",
            "Nama Team",
            "Hari Aktif",
            "SPG-Hari",
            "Fee SPG",
            "Fee Supervisi",
            "Management Fee",
            "Total Biaya",
        ]
    ]


def _prepare_spg_cost_ratio_display(report: pd.DataFrame) -> pd.DataFrame:
    table = report.rename(
        columns={
            "Peringkat": "Peringkat",
            "Nama_SPG": "Nama SPG",
            "Hari_SPG_Aktif": "Hari Aktif",
            "Fee_SPG": "Fee SPG",
            "Omset_Rp": "Omzet SPG",
            "Cost_Ratio": "Cost Ratio",
        }
    ).copy()
    table["Peringkat"] = table["Peringkat"].map(
        lambda value: "—" if pd.isna(value) else str(int(value))
    )
    for column in ("Fee SPG", "Omzet SPG"):
        table[column] = table[column].map(_format_budget_rupiah)
    table["Cost Ratio"] = table["Cost Ratio"].map(
        lambda value: "—" if pd.isna(value) else f"{value * 100:.2f}%"
    )
    return table[
        [
            "Peringkat",
            "Nama SPG",
            "Hari Aktif",
            "Fee SPG",
            "Omzet SPG",
            "Cost Ratio",
        ]
    ]


def _render_admin_budget_evaluation():
    st.markdown("## 📊 Evaluasi Budget")
    st.caption(
        "Total biaya mencakup Fee SPG, Fee Supervisi (1 unit per 2 SPG), dan "
        "Management Fee sesuai skema Master Management Fee aktif. Omzet "
        "dihitung dari jumlah bungkus × harga konsumen pada Master Harga."
    )

    try:
        fees = load_fee_master()
        management_fee_mode = load_management_fee_master()["mode"]
        management_fee_description = (
            "Management Fee memakai Default 10% untuk semua kondisi."
            if management_fee_mode == MANAGEMENT_FEE_MODE_DEFAULT_10
            else "Management Fee 15% jika target tercapai dan 10% jika belum."
        )
        st.caption(
            "Tarif Master untuk transaksi baru (bukan untuk laporan historis): "
            f"SPG {_format_budget_rupiah(fees['fee_spg_per_hari'])}/orang/hari • "
            f"Supervisi {_format_budget_rupiah(fees['fee_supervisi_per_hari'])}/unit/hari. "
            f"{management_fee_description}"
        )
        sales = load_admin_dashboard_sales()
        # Filter tanggal berlaku SEBELUM agregasi agar hari parsial dihitung tepat.
        if sales is not None and not sales.empty:
            if "Tanggal_Date" in sales.columns:
                _budget_dates = pd.to_datetime(sales["Tanggal_Date"], errors="coerce")
            else:
                _budget_dates = pd.Series(pd.NaT, index=sales.index, dtype="datetime64[ns]")
            if "Waktu" in sales.columns:
                _waktu = sales["Waktu"].astype(str).str.replace(
                    r"\s*\(WIB\)$", "", case=False, regex=True
                )
                _budget_dates = _budget_dates.fillna(pd.to_datetime(_waktu, errors="coerce"))
            _budget_dates = _budget_dates.dt.date
            _available_dates = _budget_dates.dropna()
            if not _available_dates.empty:
                _first, _last = _available_dates.min(), _available_dates.max()
                _start_default = max(_first, _last - timedelta(days=29))
                st.session_state.setdefault("budget_start_date_v2", _start_default)
                st.session_state.setdefault("budget_end_date_v2", _last)
                _date_col1, _date_col2 = st.columns(2)
                with _date_col1:
                    _budget_start = st.date_input("Dari Tanggal", key="budget_start_date_v2")
                with _date_col2:
                    _budget_end = st.date_input("Sampai Tanggal", key="budget_end_date_v2")
                if _budget_start > _budget_end:
                    st.warning("Tanggal awal tidak boleh melewati tanggal akhir.")
                    return
                sales = sales.loc[_budget_dates.between(_budget_start, _budget_end)].copy()
                st.caption(f"Periode Evaluasi Budget: {_budget_start:%d-%m-%Y} s.d. {_budget_end:%d-%m-%Y} (termasuk kedua tanggal)")
            else:
                st.warning("Tanggal transaksi tidak tersedia untuk filter tanggal.")
        report = build_monthly_budget_report(sales)
    except (OSError, RuntimeError, TypeError, ValueError, KeyError) as exc:
        st.error(f"Gagal memuat evaluasi budget: {exc}")
        return

    filter_year, filter_month, filter_team = st.columns(3)
    year_options = [None, *sorted(int(year) for year in report["Tahun"].unique())]
    month_options = [None, *sorted(int(month) for month in report["Bulan"].unique())]
    team_options = [None, *sorted(report["Nama_Team"].unique())]
    with filter_year:
        selected_year = st.selectbox(
            "Tahun",
            options=year_options,
            format_func=lambda value: "Semua Tahun" if value is None else str(value),
            key="budget_filter_year",
        )
    with filter_month:
        selected_month = st.selectbox(
            "Bulan",
            options=month_options,
            format_func=lambda value: (
                "Semua Bulan"
                if value is None
                else _format_budget_month(value)
            ),
            key="budget_filter_month",
        )
    with filter_team:
        selected_team = st.selectbox(
            "Nama Team",
            options=team_options,
            format_func=lambda value: "Semua Team" if value is None else value,
            key="budget_filter_team",
        )

    st.caption(
        "Filter rentang tanggal, Tahun, Bulan, dan Nama Team berlaku untuk semua tab. "
        "Pada Cost Ratio Team, pilihan team mencakup varian suffix dalam "
        "keluarga brand yang sama."
    )
    filtered = filter_budget_report(
        report,
        year=selected_year,
        month=selected_month,
        team=selected_team,
    )
    team_cost_ratio = build_team_cost_ratio_report(
        report,
        year=selected_year,
        month=selected_month,
        team=selected_team,
    )
    try:
        spg_cost_ratio = build_spg_cost_ratio_report(
            sales,
            fee_spg_per_day=fees["fee_spg_per_hari"],
            year=selected_year,
            month=selected_month,
            team=selected_team,
        )
        spg_fee_warning = None
    except ValueError as exc:
        # Data tidak valid tetap perlu diverifikasi; jangan isi tarif master.
        spg_cost_ratio = pd.DataFrame(columns=SPG_COST_RATIO_COLUMNS)
        spg_fee_warning = str(exc)
    total_cost = (int(filtered["Total_Biaya"].sum()) if not filtered.empty and filtered["Total_Biaya"].notna().all() else None)
    total_spg_days = int(filtered["SPG_Hari"].sum()) if not filtered.empty else 0
    tabs = st.tabs(list(BUDGET_EVALUATION_TABS))

    with tabs[0]:
        metric_cost, metric_spg_days = st.columns(2)
        metric_cost.metric("Total Biaya", _format_budget_rupiah(total_cost) if total_cost is not None else "Belum terverifikasi")
        metric_spg_days.metric(
            "SPG-Hari",
            f"{total_spg_days:,}".replace(",", "."),
        )
        if filtered.empty:
            st.info("Belum ada data penjualan untuk filter yang dipilih.")
        else:
            st.dataframe(
                _prepare_budget_display_table(filtered, include_ratio=False),
                width="stretch",
                hide_index=True,
            )

    with tabs[1]:
        st.caption(
            "Team dengan nama brand yang sama digabungkan meskipun memiliki "
            "akhiran kode varian seperti AA1, AA 1, atau nomor team."
        )
        metric_cost, metric_revenue, metric_ratio = st.columns(3)
        team_total_cost = (
            int(team_cost_ratio["Total_Biaya"].sum())
            if not team_cost_ratio.empty and team_cost_ratio["Total_Biaya"].notna().all()
            else None
        )
        team_total_revenue = (
            int(team_cost_ratio["Omset_Rp"].sum())
            if not team_cost_ratio.empty
            else 0
        )
        metric_cost.metric("Total Biaya", _format_budget_rupiah(team_total_cost) if team_total_cost is not None else "Belum terverifikasi")
        metric_revenue.metric(
            "Omzet Penjualan",
            _format_budget_rupiah(team_total_revenue),
        )
        ratio = (
            team_total_cost / team_total_revenue
            if team_total_cost is not None and team_total_revenue > 0
            else None
        )
        metric_ratio.metric(
            "Cost Ratio",
            "—" if ratio is None else f"{ratio * 100:.2f}%",
        )
        if team_cost_ratio.empty:
            st.info("Belum ada data penjualan untuk filter yang dipilih.")
        else:
            st.dataframe(
                _prepare_budget_display_table(
                    team_cost_ratio,
                    include_ratio=True,
                ),
                width="stretch",
                hide_index=True,
            )
    with tabs[2]:
        if spg_fee_warning:
            st.warning("Cost Ratio per SPG belum dapat dihitung: " + spg_fee_warning)
        st.caption(
            "Cost Ratio = jumlah snapshot Fee SPG harian ÷ omzet historis SPG. "
            "Peringkat 1 adalah rasio "
            "terendah dan paling efisien; fee supervisi dan management fee "
            "tidak termasuk. SPG tanpa omzet ditampilkan tanpa peringkat."
        )
        if spg_cost_ratio.empty:
            st.info("Tidak ada data SPG pada filter yang dipilih.")
        else:
            st.dataframe(
                _prepare_spg_cost_ratio_display(spg_cost_ratio),
                width="stretch",
                hide_index=True,
            )
