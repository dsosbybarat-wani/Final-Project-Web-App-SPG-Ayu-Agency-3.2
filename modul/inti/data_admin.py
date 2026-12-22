
# ====================================================
# FUNGSI BANTUAN UMUM
# ====================================================


def get_custom_week_info(dt):
    if pd.isna(dt):
        return "-", "-"
    from operational_calendar import operational_week
    _, _, year, number = operational_week(dt)
    return f"Minggu ke-{number} ({year})", (year, number)


def add_custom_week_columns(df, date_col="Waktu_Dt"):
    if df.empty or date_col not in df.columns:
        df["Periode_Minggu"] = "-"
        return df
    periods = []
    for val in df[date_col]:
        p_label, _ = get_custom_week_info(val)
        periods.append(p_label)
    df["Periode_Minggu"] = periods
    return df


@st.cache_data(show_spinner=False, max_entries=8)
def _cached_admin_dashboard_sales(path: str, mtime: int) -> pd.DataFrame:
    if not os.path.exists(path):
        sales = pd.DataFrame(columns=EXPECTED_COLUMNS)
    else:
        sales = _cached_load_db_transformed(path, mtime).copy()

    sales["Waktu_Dt"] = _parse_waktu_series(sales["Waktu"])
    sales["Tanggal_Date"] = sales["Waktu_Dt"].dt.date
    sales["Tanggal"] = sales["Waktu_Dt"].dt.strftime("%d-%m-%Y")
    sales = add_custom_week_columns(sales, "Waktu_Dt")
    sales["Minggu_Akhir"] = sales["Waktu_Dt"].map(_custom_week_ending)
    sales["Jumlah_Bungkus"] = pd.to_numeric(
        sales["Jumlah_Bungkus"], errors="coerce"
    ).fillna(0)
    sales["_Nama_SPG_Clean"] = sales["Nama_SPG"].fillna("").astype(str).str.strip()
    sales["SPG_Key"] = sales["_Nama_SPG_Clean"].map(
        lambda name: " ".join(name.casefold().split())
    )
    for column in ("Latitude", "Longitude"):
        if column in sales.columns:
            sales[f"_{column}_Num"] = pd.to_numeric(sales[column], errors="coerce")
    if "Brand_Rokok" in sales.columns:
        sales["_Brand_Rokok_Key"] = (
            sales["Brand_Rokok"].fillna("").map(normalize_brand_key)
        )
    return sales


def load_admin_dashboard_sales() -> pd.DataFrame:
    return _cached_admin_dashboard_sales(DB_FILE, _file_mtime(DB_FILE))


# ====================================================
# DATABASE TRANSAKSI & SUPERVISI
# ====================================================


def get_latest_supervisi_point_today(
    team_name: str,
    fallback_kota: str = "",
    fallback_kec: str = "",
    df_sup: pd.DataFrame | None = None,
) -> dict | None:
    """Mengambil titik LKK terbaru yang sudah diinput & disimpan oleh Supervisi hari ini untuk team tersebut."""
    today_str = (datetime.utcnow() + timedelta(hours=7)).strftime("%Y-%m-%d")
    if df_sup is None:
        df_sup = load_supervisi_database()
    if df_sup is None or df_sup.empty:
        return None

    mask = (
        df_sup["Promotor"].astype(str).str.strip().str.casefold()
        == str(team_name or "").strip().casefold()
    ) & (
        df_sup["Waktu"].astype(str).str.startswith(today_str)
    )
    if fallback_kota:
        mask = mask & (
            df_sup["Kota_Kab"].astype(str).str.strip().str.casefold()
            == str(fallback_kota).strip().casefold()
        )

    df_today = df_sup[mask].copy()
    if df_today.empty:
        return None

    parsed = _parse_waktu_series(df_today["Waktu"])
    if parsed.notna().any():
        df_today = df_today.assign(_dt=parsed).sort_values("_dt", ascending=False)
    else:
        df_today = df_today.iloc[::-1]

    for _, row in df_today.iterrows():
        warkop = str(row.get("Warkop_LKK", "") or "").strip()
        if warkop:
            return {
                "kota": str(row.get("Kota_Kab", fallback_kota) or fallback_kota).strip(),
                "kecamatan": str(row.get("Kecamatan", fallback_kec) or fallback_kec).strip(),
                "warkop": warkop,
                "alamat": str(row.get("Alamat_Warkop", "-") or "-").strip() or "-",
                "kontak": int(pd.to_numeric(row.get("Jumlah_Kontak_Manual", 0), errors="coerce") or 0),
                "waktu": str(row.get("Waktu", "") or "").strip(),
            }
    return None


def get_supervisi_points_today(
    team_name: str,
    fallback_kota: str = "",
    fallback_kec: str = "",
    df_sup: pd.DataFrame | None = None,
) -> list[dict]:
    """Mengambil daftar titik LKK unik yang sudah diinput Supervisi hari ini (terbaru di atas)."""
    today_str = (datetime.utcnow() + timedelta(hours=7)).strftime("%Y-%m-%d")
    if df_sup is None:
        df_sup = load_supervisi_database()
    if df_sup is None or df_sup.empty:
        return []

    mask = (
        df_sup["Promotor"].astype(str).str.strip().str.casefold()
        == str(team_name or "").strip().casefold()
    ) & (
        df_sup["Waktu"].astype(str).str.startswith(today_str)
    )
    if fallback_kota:
        mask = mask & (
            df_sup["Kota_Kab"].astype(str).str.strip().str.casefold()
            == str(fallback_kota).strip().casefold()
        )

    df_today = df_sup[mask].copy()
    if df_today.empty:
        return []

    parsed = _parse_waktu_series(df_today["Waktu"])
    if parsed.notna().any():
        df_today = df_today.assign(_dt=parsed).sort_values("_dt", ascending=False)
    else:
        df_today = df_today.iloc[::-1]

    points = []
    seen = set()
    for _, row in df_today.iterrows():
        warkop = str(row.get("Warkop_LKK", "") or "").strip()
        if not warkop:
            continue
        kec = str(row.get("Kecamatan", fallback_kec) or fallback_kec).strip()
        key = (kec.casefold(), warkop.casefold())
        if key in seen:
            continue
        seen.add(key)
        points.append({
            "kota": str(row.get("Kota_Kab", fallback_kota) or fallback_kota).strip(),
            "kecamatan": kec,
            "warkop": warkop,
            "alamat": str(row.get("Alamat_Warkop", "-") or "-").strip() or "-",
            "kontak": int(pd.to_numeric(row.get("Jumlah_Kontak_Manual", 0), errors="coerce") or 0),
            "waktu": str(row.get("Waktu", "") or "").strip(),
        })
    return points
