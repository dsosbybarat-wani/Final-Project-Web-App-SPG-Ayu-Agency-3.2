
@st.cache_data(show_spinner=False)
def load_warkop_titik(path: str = WARKOP_GEOJSON_FILE, mtime: int = 0) -> pd.DataFrame:
    """Load titik warkop dari Excel (sheet Data LKK Rapih) untuk layer peta."""
    empty_cols = ["Nama", "Alamat", "Latitude", "Longitude", "Sektor", "Zona"]

    if not os.path.exists(path):
        return pd.DataFrame(columns=empty_cols)

    try:
        xls = pd.ExcelFile(path)
        sheet_name = "Data LKK Rapih" if "Data LKK Rapih" in xls.sheet_names else xls.sheet_names[0]
        df = pd.read_excel(xls, sheet_name=sheet_name)
    except Exception:
        return pd.DataFrame(columns=empty_cols)

    df.columns = [str(c).strip() for c in df.columns]
    if "Sektor" not in df.columns:
        sector_column = next(
            (
                column
                for column in df.columns
                if str(column).strip().casefold()
                in {"kecamatan", "kecamatan/sektor", "wilayah"}
            ),
            None,
        )
        if sector_column is not None:
            df = df.rename(columns={sector_column: "Sektor"})
    rename_map = {
        "Nama LKK (Rapih)": "Nama",
        "Nama LKK": "Nama",
        "Nama Warkop / LKK": "Nama",
        "Alamat LKK (Rapih)": "Alamat",
        "Alamat LKK": "Alamat",
        "Alamat Warkop / LKK": "Alamat",
        "SEKTOR": "Sektor",
        "Sektor": "Sektor",
        "ZONA": "Zona",
        "Zona": "Zona",
    }
    df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})

    if "Latitude" not in df.columns:
        df["Latitude"] = None
    if "Longitude" not in df.columns:
        df["Longitude"] = None
    df["Latitude"] = pd.to_numeric(df["Latitude"], errors="coerce")
    df["Longitude"] = pd.to_numeric(df["Longitude"], errors="coerce")
    df = df.dropna(subset=["Latitude", "Longitude"]).copy()

    for col in ("Nama", "Alamat", "Sektor", "Zona"):
        if col not in df.columns:
            df[col] = ""
        df[col] = df[col].astype(str).str.strip()

    return df[empty_cols].reset_index(drop=True)


def load_master_akses() -> dict:
    """Load PIN/access settings by role and person."""
    data = _read_json_safe(MASTER_AKSES_FILE)
    base = {
        "supervisi_default_pin": DEFAULT_SUPERVISI_PIN,
        "spg_default_pin": DEFAULT_SPG_PIN,
        "require_spg_pin": False,
        "supervisi_pins": {},
        "spg_pins": {},
    }
    if isinstance(data, dict):
        base["supervisi_default_pin"] = str(data.get("supervisi_default_pin") or DEFAULT_SUPERVISI_PIN).strip()
        base["spg_default_pin"] = str(data.get("spg_default_pin") or DEFAULT_SPG_PIN).strip()
        base["require_spg_pin"] = bool(data.get("require_spg_pin", False))
        if isinstance(data.get("supervisi_pins"), dict):
            base["supervisi_pins"] = {
                str(key).strip(): str(value).strip()
                for key, value in data["supervisi_pins"].items()
                if str(key).strip() and str(value).strip()
            }
        if isinstance(data.get("spg_pins"), dict):
            base["spg_pins"] = {
                str(key).strip(): str(value).strip()
                for key, value in data["spg_pins"].items()
                if str(key).strip() and str(value).strip()
            }
    return base


def save_master_akses(akses_cfg: dict) -> bool:
    payload = {
        "supervisi_default_pin": str(akses_cfg.get("supervisi_default_pin") or DEFAULT_SUPERVISI_PIN).strip(),
        "spg_default_pin": str(akses_cfg.get("spg_default_pin") or DEFAULT_SPG_PIN).strip(),
        "require_spg_pin": bool(akses_cfg.get("require_spg_pin", False)),
        "supervisi_pins": {
            str(key).strip(): str(value).strip()
            for key, value in (akses_cfg.get("supervisi_pins") or {}).items()
            if str(key).strip() and str(value).strip()
        },
        "spg_pins": {
            str(key).strip(): str(value).strip()
            for key, value in (akses_cfg.get("spg_pins") or {}).items()
            if str(key).strip() and str(value).strip()
        },
    }
    write_json_atomic(MASTER_AKSES_FILE, payload)
    trigger_auto_supabase_backup("PIN & Hak Akses")
    return True


def verify_user_pin(role: str, person_name: str, entered_pin: str, akses_cfg: dict | None = None) -> bool:
    cfg = akses_cfg if isinstance(akses_cfg, dict) else load_master_akses()
    pin_in = str(entered_pin or "").strip()
    if not pin_in:
        return False

    role_norm = str(role or "").strip().casefold()
    person_key = str(person_name or "").strip().casefold()

    if role_norm == "supervisi":
        expected = cfg.get("supervisi_default_pin", DEFAULT_SUPERVISI_PIN)
        for key, value in cfg.get("supervisi_pins", {}).items():
            if str(key).strip().casefold() == person_key and str(value).strip():
                expected = str(value).strip()
                break
        return hmac.compare_digest(_hash_pin(pin_in), _hash_pin(expected))

    if role_norm == "spg":
        expected = cfg.get("spg_default_pin", DEFAULT_SPG_PIN)
        for key, value in cfg.get("spg_pins", {}).items():
            if str(key).strip().casefold() == person_key and str(value).strip():
                expected = str(value).strip()
                break
        return hmac.compare_digest(_hash_pin(pin_in), _hash_pin(expected))

    return False


def verify_admin_password(entered_password: str) -> bool:
    try:
        expected = st.secrets.get("ADMIN_PASSWORD")
    except FileNotFoundError:
        expected = None
    expected = expected or os.environ.get("ADMIN_PASSWORD")
    if not expected:
        st.error("Password admin belum dikonfigurasi. Atur ADMIN_PASSWORD di Streamlit secrets atau environment.")
        return False
    return hmac.compare_digest(str(entered_password or ""), str(expected or ""))


def reset_session_on_user_change():
    st.session_state["logged_in"] = False
    st.session_state.pop("spg_pending_consumer_report", None)
    st.session_state["user_spg"] = st.session_state.get("selected_team_login", "")
    st.session_state["nama_supervisi_aktif"] = ""
    st.session_state["spg_terjadwal_list"] = []
    st.session_state["sektor_terjadwal_login"] = ""
    st.session_state["spg_authenticated_name"] = ""
    st.session_state["show_titik_lkk_spg"] = False
    st.session_state["draft_konsumen"] = ""
    st.session_state["draft_nohp"] = ""
    st.session_state["draft_ig"] = ""
    st.session_state["draft_bungkus"] = 0
    st.session_state["draft_bumo"] = ""
    st.session_state["draft_brand"] = ""
    st.session_state["draft_gender"] = "L"
    st.session_state["draft_range_umur"] = ""
    st.session_state["spg_form_nonce"] = st.session_state.get("spg_form_nonce", 0) + 1
    st.session_state["sup_kontak_nonce"] = st.session_state.get("sup_kontak_nonce", 0) + 1

# ====================================================
# BACKUP DAN RESTORE GOOGLE SHEETS / SUPABASE
# ====================================================
# Source: core/backup.py
GOOGLE_SHEET_BACKUP_TABS = {
    "rekap_laporan": "Rekap_Laporan",
    "rekap_supervisi": "Rekap_Supervisi",
    "jadwal_spg": "Jadwal_SPG",
    "master_warkop": "Master_Warkop",
    "nama_spg": "Master_Nama_SPG",
    "nama_supervisi": "Master_Nama_Supervisi",
    "nama_team": "Master_Nama_Team",
    "team_brand": "Master_Team_Brand",
    "brand_rokok": "Master_Brand_Rokok",
    "target_brand": "Master_Target_Brand",
    "harga_konsumen": "Master_Harga_Konsumen",
    "fee_master": "Master_Fee_SPG_Supervisi",
    "management_fee_master": "Master_Management_Fee",
    "plat_kendaraan": "Master_Plat_Kendaraan",
    "jadwal_detail": "Jadwal_SPG_Detail",
    "akses_user": "Master_Akses_User",
    "status_warkop": "Status_Warkop_Kunjungan",
    "pengaturan_geotag": "Pengaturan_Geotag",
    "stok_supervisi": "Stok_Supervisi",
    "titik_lkk_aktif": "Titik_LKK_Aktif_Team",
    "master_bumo": "Master_BUMO",
    "geojson_index": "GeoJSON_Index",
}
