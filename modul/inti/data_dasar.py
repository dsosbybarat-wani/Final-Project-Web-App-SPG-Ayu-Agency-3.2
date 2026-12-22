

def clear_supabase_entry_queue() -> int:
    """Clear pending entries under the same lock as enqueue and flush."""
    queue_path = os.path.abspath(QUEUE_FILE_PATH)
    with _supabase_queue_guard(queue_path):
        data = _read_queue(queue_path)
        write_json_atomic(queue_path, [])
        return len(data)


from schedule_entry import (
    SCHEDULE_AUDIT_FILE,
    SCHEDULE_DETAIL_FILE,
    brands_for_team,
    get_scheduled_personnel_for_team,
    get_scheduled_spg_names,
    get_scheduled_vehicles,
    load_details,
    location_master_for_storage,
    normalize_location_master_columns,
    render_today_schedule_editor,
    render_schedule_audit,
    render_schedule_entry,
    schedule_last_updated_label,
)
from team_brand_sync import resolve_team_allowed_brands
from import_rekap_excel import render_import_rekap_excel, render_import_supabase_csv
from import_supabase_frame import (
    render_import_supabase_csv_with_mode,
    render_import_supabase_frame,
)

# ====================================================
# KONFIGURASI APLIKASI, NAMA FILE, DAN SKEMA DATA
# ====================================================
# Source: config/constants.py
WEB_APP_URL = "https://script.google.com/macros/s/AKfycbwF5mjcLr4YQ_F5onegsv6C72ykL-4J3aZduF4srMn6v88sIrHb1vrVVF4lUCeMycQF3w/exec"
LOCAL_ENV_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "config", ".env"
)

DB_FILE = "rekap_laporan_spg.csv"
DB_SUPERVISI_KONTAK_FILE = "rekap_kontak_supervisi.csv"
SUPABASE_ENTRY_QUEUE_FILE = "supabase_entry_sync_queue.json"
MASTER_BRAND_FILE = "master_brand_rokok.json"
MASTER_TARGET_FILE = "master_target_brand.json"
MASTER_HARGA_FILE = "master_harga_konsumen.json"
MASTER_FEE_FILE = "master_fee_spg_supervisi.json"
MASTER_MANAGEMENT_FEE_FILE = "master_management_fee.json"
DEFAULT_FEE_MASTER = {
    "fee_spg_per_hari": 350_000,
    "fee_supervisi_per_hari": 200_000,
}
FEE_MASTER_MODE_OLD = "lama"
FEE_MASTER_MODE_NEW = "baru"
DEFAULT_FEE_MASTER_NEW = {
    "fee_spg_per_hari": 450_000,
    "fee_supervisi_per_hari": 250_000,
}
MANAGEMENT_FEE_MODE_TARGET_BASED = "target_based"
MANAGEMENT_FEE_MODE_DEFAULT_10 = "default_10"
DEFAULT_MANAGEMENT_FEE_MASTER = {"mode": MANAGEMENT_FEE_MODE_TARGET_BASED}
STOK_SUPERVISI_FILE = "stok_rokok_supervisi.json"
MASTER_AKSES_FILE = "master_akses_user.json"
MASTER_LOKASI_FILE = "WarkopLKK_Sudah_Validasi_Geotag.xlsx"
MASTER_SPG_FILE = "master_nama_spg.json"
MASTER_SPG_PHOTOS_FILE = "master_foto_spg.json"
SPG_OF_MONTH_FILE = "spg_of_the_month.json"
MASTER_SUPERVISI_FILE = "master_nama_supervisi.json"
MASTER_TEAM_BRAND_FILE = "master_team_brand.json"
MASTER_PLAT_FILE = "master_plat_kendaraan.json"
MASTER_TEAM_NAME_FILE = "master_nama_team.json"
JADWAL_SPG_FILE = "Jadwal SPG AA.xlsx"
LOCKED_LKK_POINT_FILE = "titik_lkk_aktif_team.json"
LOCKED_LKK_HISTORY_KEY = "_riwayat_lock_titik_supervisi"
WARKOP_VISIT_STATUS_FILE = "status_warkop_kunjungan.json"
GEO_TAG_SETTINGS_FILE = "pengaturan_geotag.json"
GEOJSON_INDEX_FILE = os.path.join("geojson_by_kecamatan", "_index.json")
GEO_TAG_REQUIRE_POLYGON = "require_polygon"
GEO_TAG_ALLOW_OUTSIDE = "allow_outside"
MASTER_BUMO_FILE = "Master_BUMO.xlsx"
EVENT_DATA_FILE = "data_event.json"
BUMO_MANUAL_SENTINEL = "➕ Lainnya (Ketik Manual)"
RESTORE_BOOT_FLAG_FILE = ".supabase_boot_restored.flag"
RESTORE_SAFETY_SNAPSHOT_FILE = ".supabase_restore_safety/latest.json"

WARKOP_GEOJSON_FILE = MASTER_LOKASI_FILE

DEFAULT_SUPERVISI_PIN = "1122"
DEFAULT_SPG_PIN = "2233"

DEFAULT_HARGA_KONSUMEN = {
  "D.Super 12": 25000,
  "D.Super Kretek 12": 18000,
  "MLD Fresh Cola 16": 32000,
  "D.76 Apel 12": 16000,
  "D.76 Apel Royal 12": 17000,
  "Djarum 76 Aksara 12": 15000,
  "Black Matcha K12": 17000,
  "Black Matcha Siro 16": 35000,
  "Black Matcha Kuro 16": 35000,
  "Forte Fuji Apple 20": 30000,
  "Forte Hokkaido Melon 20": 30000,
  "LA Lights 16": 36000,
  "LA Ice 16": 36000,
  "LA Ice Purple Boost 16": 36000,
  "LA Ice Mangoboost 16": 36000,
  "LA Bold 20": 40000,
  "LA Bold 16": 31000,
  "LA Bold 20 - Venue Shamrock": 40000,
  "LA Bold 16 - Venue Shamrock": 31000
}


EXPECTED_COLUMNS = [
    "Waktu",
    "Transaction_ID",
    "Promotor",
    "Plat_Mobil",
    "Nama_SPG",
    "Kota_Kab",
    "Kecamatan",
    "Warkop_LKK",
    "Alamat_Warkop",
    "Brand_Rokok",
    "Nama_Konsumen",
    "Gender",
    "Range_Umur",
    "No_HP",
    "Instagram",
    "Jumlah_Bungkus",
    "Harga_Konsumen",
    "Omset_Rp",
    "Target_SPG_Snapshot",
    "Target_Team_Snapshot",
    "Target_Group_Snapshot",
    "Fee_SPG_Snapshot",
    "Fee_Supervisi_Snapshot",
    "Management_Fee_Mode_Snapshot",
    "Rokok_Asal_BUMO",
    "Latitude",
    "Longitude",
]

SNAPSHOT_COLUMNS = ("Harga_Konsumen", "Omset_Rp", "Target_SPG_Snapshot", "Target_Team_Snapshot", "Target_Group_Snapshot", "Fee_SPG_Snapshot", "Fee_Supervisi_Snapshot", "Management_Fee_Mode_Snapshot")

EXPECTED_SUPERVISI_COLUMNS = [
    "Waktu",
    "Transaction_ID",
    "Promotor",
    "Nama_Supervisi",
    "Plat_Mobil",
    "Kota_Kab",
    "Kecamatan",
    "Warkop_LKK",
    "Alamat_Warkop",
    "Jumlah_Kontak_Manual",
    "Latitude",
    "Longitude",
]

VISIT_STATUS_WAJIB = "Wajib Kunjung"
VISIT_STATUS_TIDAK_WAJIB = "Opsional"
VISIT_STATUS_OPTIONS = [VISIT_STATUS_WAJIB, VISIT_STATUS_TIDAK_WAJIB]

MAX_KUNJUNGAN_LKK_PER_MINGGU = 2
MANUAL_LKK_SENTINEL = "➕ Tambah LKK baru (input manual)…"
LKK_DUPLICATE_DISTANCE_WARNING_METERS = 50

KECAMATAN_BY_KOTA = {
    "Surabaya": [
        "Asemrowo", "Benowo", "Bubutan", "Dukuh Pakis", "Genteng",
        "Karang Pilang", "Krembangan", "Lakarsantri", "Pabean Cantian",
        "Pakal", "Sambikerep", "Sawahan", "Sukomanunggal", "Tandes",
        "Tegalsari", "Wiyung",
    ],
    "Gresik": [
        "Balongpanggang", "Benjeng", "Bungah", "Cerme", "Driyorejo",
        "Duduksampeyan", "Dukun", "Gresik", "Kebomas", "Kedamean",
        "Manyar", "Menganti", "Panceng", "Sangkapura", "Sidayu",
        "Tambak", "Ujungpangkah", "Wringinanom",
    ],
}

DEFAULT_BRANDS = list(DEFAULT_BRAND_NAMES)
DEFAULT_SPGS = ["Nanda"]
DEFAULT_PLATS = ["L 1234 ABC"]

DEFAULT_TARGET_RULES = {
    "D.Super 12": {"target_spg": 40, "target_team": 80, "group": "D_Super"},
    "D.Super Kretek 12": {"target_spg": 40, "target_team": 80, "group": "D_Super"},
    "MLD Fresh Cola 16": {"target_spg": 40, "target_team": 80},
    "D.76 Apel Royal 12": {"target_spg": 50, "target_team": 100, "group": "D_76_Apel"},
    "D.76 Apel 12": {"target_spg": 50, "target_team": 100, "group": "D_76_Apel"},
    "Djarum 76 Aksara 12": {"target_spg": 50, "target_team": 100},
    "Black Matcha K12": {"target_spg": 40, "target_team": 80, "group": "Black_Matcha"},
    "Black Matcha Siro 16": {"target_spg": 40, "target_team": 80, "group": "Black_Matcha"},
    "Black Matcha Kuro 16": {"target_spg": 40, "target_team": 80, "group": "Black_Matcha"},
    "Forte Fuji Apple 20": {"target_spg": 30, "target_team": 60, "group": "Forte"},
    "Forte Hokkaido Melon 20": {"target_spg": 30, "target_team": 60, "group": "Forte"},
    "LA Lights 16": {"target_spg": 40, "target_team": 80},
    "LA Ice 16": {"target_spg": 50, "target_team": 100, "group": "LA_Bold_Combined"},
    "LA Ice Purple Boost 16": {"target_spg": 50, "target_team": 100, "group": "LA_Bold_Combined"},
    "LA Ice Mangoboost 16": {"target_spg": 50, "target_team": 100, "group": "LA_Bold_Combined"},
    "LA Bold 16": {"target_spg": 50, "target_team": 100, "group": "LA_Bold_Combined"},
    "LA Bold 20": {"target_spg": 50, "target_team": 100, "group": "LA_Bold_Combined"},
    "LA Bold 16 - Venue Shamrock": {"target_spg": 25, "target_team": 50, "group": "Venue_Shamrock"},
    "LA Bold 20 - Venue Shamrock": {"target_spg": 25, "target_team": 50, "group": "Venue_Shamrock"},
}

TARGET_GROUP_LABELS = {
    "D_Super": "D. Super (Gabungan)",
    "D_76_Apel": "D.76 Apel & Apel Royal (Gabungan)",
    "Black_Matcha": "Black Matcha (Gabungan)",
    "Forte": "Forte (Gabungan)",
    "LA_Family": "LA Ice (Gabungan)",
    "Bold_Family": "Bold (Gabungan)",
    "LA_Bold_Combined": "LA Ice & LA Bold (Gabungan)",
    "Venue_Shamrock": "Venue_Shamrock (Gabungan)",
}
TARGET_GROUP_OPTIONS = {
    "": "Tidak digabungkan",
    "D_Super": TARGET_GROUP_LABELS["D_Super"],
    "D_76_Apel": TARGET_GROUP_LABELS["D_76_Apel"],
    "Black_Matcha": TARGET_GROUP_LABELS["Black_Matcha"],
    "Forte": TARGET_GROUP_LABELS["Forte"],
    "LA_Family": TARGET_GROUP_LABELS["LA_Family"],
    "Bold_Family": TARGET_GROUP_LABELS["Bold_Family"],
    "LA_Bold_Combined": TARGET_GROUP_LABELS["LA_Bold_Combined"],
    "Venue_Shamrock": TARGET_GROUP_LABELS["Venue_Shamrock"],
}

@st.cache_data(show_spinner=False, max_entries=16)
def _cached_read_csv(path: str, mtime: int) -> pd.DataFrame:
    return pd.read_csv(path)


@st.cache_data(show_spinner=False, max_entries=16)
def _cached_read_excel(path: str, mtime: int) -> pd.DataFrame:
    df = pd.read_excel(path)
    df.columns = [str(column).strip() for column in df.columns]
    return df


@st.cache_data(show_spinner=False, max_entries=16)
def _cached_read_json(path: str, mtime: int):
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as file:
            raw_text = file.read().strip()
        if not raw_text:
            return None
        return json.loads(raw_text)
    except (OSError, json.JSONDecodeError):
        return None


def _read_json_safe(path: str) -> dict | list | None:
    return _cached_read_json(path, _file_mtime(path))


def load_geo_tag_mode() -> str:
    settings = _read_json_safe(GEO_TAG_SETTINGS_FILE)
    if isinstance(settings, dict) and settings.get("mode") == GEO_TAG_REQUIRE_POLYGON:
        return GEO_TAG_REQUIRE_POLYGON
    return GEO_TAG_ALLOW_OUTSIDE


def render_toggleable_dataframe(
    data,
    state_key: str,
    title: str = "Tabel Data",
    default_visible: bool = False,
    **dataframe_kwargs,
) -> None:
    is_visible = bool(st.session_state.get(state_key, default_visible))
    col_lbl, col_btn = st.columns([0.72, 0.28])
    with col_lbl:
        st.caption(f"📋 {title}")
    with col_btn:
        btn_label = "🙈 Unview Tabel" if is_visible else "👁️ View Tabel"
        if st.button(btn_label, key=f"btn_toggle_{state_key}", width="stretch"):
            st.session_state[state_key] = not is_visible
            st.rerun()
    if st.session_state.get(state_key, default_visible):
        st.dataframe(paginate_dataframe(data, state_key), **dataframe_kwargs)


def paginate_dataframe(data, state_key: str, page_size: int = 100):
    if isinstance(data, pd.DataFrame):
        dataframe = data
        styler = None
    elif isinstance(data, pd.io.formats.style.Styler):
        dataframe = data.data
        styler = copy.copy(data)
    else:
        return data

    if len(dataframe) <= page_size:
        return data

    page_count = (len(dataframe) + page_size - 1) // page_size
    page_key = f"{state_key}_page"
    try:
        current_page = int(st.session_state.get(page_key, 1))
    except (TypeError, ValueError):
        current_page = 1
    st.session_state[page_key] = min(max(current_page, 1), page_count)

    page = st.number_input(
        "Halaman tabel",
        min_value=1,
        max_value=page_count,
        step=1,
        key=page_key,
    )
    start = (int(page) - 1) * page_size
    end = min(start + page_size, len(dataframe))
    st.caption(f"Menampilkan baris {start + 1}–{end} dari {len(dataframe)}.")
    if styler is not None:
        styler.data = dataframe.iloc[start:end]
        return styler
    return dataframe.iloc[start:end]


def save_geo_tag_mode(mode: str) -> None:
    if mode not in {GEO_TAG_REQUIRE_POLYGON, GEO_TAG_ALLOW_OUTSIDE}:
        raise ValueError(f"Mode geotag tidak valid: {mode}")
    write_json_atomic(GEO_TAG_SETTINGS_FILE, {"mode": mode})
    trigger_auto_supabase_backup("Pengaturan Geotag")


def can_submit_spg_sale(mode: str, gps_available: bool, is_inside_geofence: bool) -> bool:
    return gps_available and (
        mode == GEO_TAG_ALLOW_OUTSIDE or is_inside_geofence
    )


@st.cache_data(show_spinner=False, max_entries=16)
def _cached_load_db_transformed(path: str, mtime: int) -> pd.DataFrame:
    df = pd.read_csv(path)
    if "Usia" in df.columns and "Range_Umur" not in df.columns:
        df = df.rename(columns={"Usia": "Range_Umur"})
    for column in EXPECTED_COLUMNS:
        if column not in df.columns:
            df[column] = "-"
    return df[EXPECTED_COLUMNS]


def load_database():
    if os.path.exists(DB_FILE):
        try:
            return _cached_load_db_transformed(DB_FILE, _file_mtime(DB_FILE)).copy()
        except Exception:
            return pd.DataFrame(columns=EXPECTED_COLUMNS)
    return pd.DataFrame(columns=EXPECTED_COLUMNS)


def save_database(df):
    with _supabase_queue_guard(DB_FILE):
        write_dataframe_atomic(df, DB_FILE)


def _normalize_consumer_name(value) -> str:
    if value is None or pd.isna(value):
        return ""
    return " ".join(str(value).casefold().split())


def find_consecutive_consumer_duplicate(
    existing_records: pd.DataFrame,
    new_record: dict,
) -> dict | None:
    """Return the latest same-context record if the consumer name is repeated."""
    required_columns = {
        "Waktu",
        "Promotor",
        "Kota_Kab",
        "Kecamatan",
        "Warkop_LKK",
        "Nama_Konsumen",
    }
    if existing_records.empty or not required_columns.issubset(existing_records.columns):
        return None

    consumer_name = _normalize_consumer_name(new_record.get("Nama_Konsumen"))
    work_date = str(new_record.get("Waktu", "")).strip()[:10]
    if not consumer_name or len(work_date) != 10:
        return None

    same_context = existing_records.copy()
    for column in ("Promotor", "Kota_Kab", "Kecamatan", "Warkop_LKK"):
        expected = _normalize_consumer_name(new_record.get(column))
        same_context = same_context[
            same_context[column].map(_normalize_consumer_name) == expected
        ]
    same_context = same_context[
        same_context["Waktu"].fillna("").astype(str).str.startswith(work_date)
    ]
    if same_context.empty:
        return None

    previous_record = same_context.iloc[-1]
    if _normalize_consumer_name(previous_record["Nama_Konsumen"]) == consumer_name:
        return previous_record.to_dict()
    return None
