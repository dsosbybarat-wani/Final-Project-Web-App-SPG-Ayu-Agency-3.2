
def _warkop_status_key(kota: str, kecamatan: str, warkop: str) -> str:
    return "|".join([
        str(kota or "").strip().casefold(),
        str(kecamatan or "").strip().casefold(),
        str(warkop or "").strip().casefold(),
    ])


def load_warkop_visit_status_map() -> dict:
    data = _read_json_safe(WARKOP_VISIT_STATUS_FILE)
    return data if isinstance(data, dict) else {}


def save_warkop_visit_status_map(status_map: dict) -> bool:
    try:
        cleaned = {}
        for k, v in (status_map or {}).items():
            val = str(v or "").strip()
            if val in VISIT_STATUS_OPTIONS:
                cleaned[str(k)] = val
            elif "tidak" in val.casefold() or "opsional" in val.casefold():
                cleaned[str(k)] = VISIT_STATUS_TIDAK_WAJIB
            else:
                cleaned[str(k)] = VISIT_STATUS_WAJIB
        write_json_atomic(WARKOP_VISIT_STATUS_FILE, cleaned)
        return True
    except Exception as e:
        st.error(f"Gagal menyimpan status warkop wajib/tidak wajib: {e}")
        return False


def get_warkop_visit_status(kota: str, kecamatan: str, warkop: str, status_map: dict | None = None) -> str:
    smap = status_map if isinstance(status_map, dict) else load_warkop_visit_status_map()
    key = _warkop_status_key(kota, kecamatan, warkop)
    raw_val = smap.get(key)
    if raw_val in VISIT_STATUS_OPTIONS:
        return raw_val
    suffix = f"|{str(kecamatan or '').strip().casefold()}|{str(warkop or '').strip().casefold()}"
    for k, v in smap.items():
        if str(k).endswith(suffix) and v in VISIT_STATUS_OPTIONS:
            return v
    return VISIT_STATUS_TIDAK_WAJIB


def build_warkop_status_dataframe(df_lokasi: pd.DataFrame, status_map: dict | None = None) -> pd.DataFrame:
    smap = status_map if isinstance(status_map, dict) else load_warkop_visit_status_map()
    empty_cols = ["Kota", "Kecamatan", "Nama Warkop / LKK", "Alamat Warkop / LKK", "Status Kunjungan"]
    if df_lokasi is None or df_lokasi.empty:
        return pd.DataFrame(columns=empty_cols)

    c_kota = next((c for c in df_lokasi.columns if "kota" in str(c).lower()), None)
    c_kec = next((c for c in df_lokasi.columns if "kec" in str(c).lower() or "wilayah" in str(c).lower()), None)
    c_wrk = next((c for c in df_lokasi.columns if "warkop" in str(c).lower() or "lkk" in str(c).lower() or "nama" in str(c).lower()), None)
    c_alm = next((c for c in df_lokasi.columns if "alamat" in str(c).lower() or "address" in str(c).lower()), None)

    out = pd.DataFrame({
        "Kota": df_lokasi[c_kota].astype(str).str.strip().replace("", "Surabaya") if c_kota else "Surabaya",
        "Kecamatan": df_lokasi[c_kec].astype(str).str.strip() if c_kec else "",
        "Nama Warkop / LKK": df_lokasi[c_wrk].astype(str).str.strip() if c_wrk else "",
        "Alamat Warkop / LKK": (df_lokasi[c_alm].astype(str).str.strip().replace("", "-") if c_alm else "-"),
    })
    out = out[out["Nama Warkop / LKK"] != ""].reset_index(drop=True)

    out["Status Kunjungan"] = [
        get_warkop_visit_status(k, kc, w, smap)
        for k, kc, w in zip(out["Kota"], out["Kecamatan"], out["Nama Warkop / LKK"])
    ]
    return out[empty_cols]
