

def parse_uploaded_sales_file(uploaded_file) -> pd.DataFrame:
    file_name = (getattr(uploaded_file, "name", "") or "").lower()
    if file_name.endswith(".xlsx"):
        excel_file = pd.ExcelFile(uploaded_file)
        sheet_name = "Data_Penjualan" if "Data_Penjualan" in excel_file.sheet_names else excel_file.sheet_names[0]
        df = pd.read_excel(excel_file, sheet_name=sheet_name)
    elif file_name.endswith(".csv"):
        df = pd.read_csv(uploaded_file)
    else:
        raise ValueError("Format file harus berupa .xlsx atau .csv.")

    df.columns = [str(col).strip() for col in df.columns]
    if "Usia" in df.columns and "Range_Umur" not in df.columns:
        df = df.rename(columns={"Usia": "Range_Umur"})

    legacy_required = [c for c in EXPECTED_COLUMNS if c not in SNAPSHOT_COLUMNS and c != "Transaction_ID"]
    missing_cols = [col for col in legacy_required if col not in df.columns]
    if missing_cols:
        raise ValueError(f"Kolom wajib tidak ditemukan: {', '.join(missing_cols)}")

    for col in (*SNAPSHOT_COLUMNS, "Transaction_ID"):
        if col not in df.columns:
            df[col] = pd.NA
    df = df[EXPECTED_COLUMNS].copy()
    df["Jumlah_Bungkus"] = pd.to_numeric(df["Jumlah_Bungkus"], errors="coerce").fillna(0).astype(int)
    df["Waktu"] = df["Waktu"].astype(str).str.strip()
    return df
