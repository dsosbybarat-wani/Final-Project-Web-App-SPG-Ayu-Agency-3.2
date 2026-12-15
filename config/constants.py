# config/constants.py

# --- NAMA FILE DATABASE & MASTER ---
DB_FILE = "database_sales.csv"
SUPERVISI_DB_FILE = "database_supervisi.csv"
MASTER_LOKASI_FILE = "master_lokasi.xlsx"
MASTER_AKSES_FILE = "master_akses.json"
JADWAL_SPG_FILE = "jadwal_spg.json"
STOK_SUPERVISI_FILE = "stok_supervisi.json"
HARGA_KONSUMEN_FILE = "harga_konsumen.json"
WARKOP_VISIT_STATUS_FILE = "warkop_visit_status.json"
MASTER_NAMA_TEAM_FILE = "master_nama_team.json"
MASTER_BRAND_ROKOK_FILE = "master_brand_rokok.json"
MASTER_TEAM_BRAND_FILE = "master_team_brand.json"

# --- ATURAN OPERASIONAL LKK ---
MIN_KONTAK_LKK_HARIAN = 15
MAX_KUNJUNGAN_LKK_PER_MINGGU = 2
MANUAL_LKK_SENTINEL = "__MANUAL_LKK__"

# --- DEFAULT HARGA KONSUMEN (SESUAIKAN DENGAN HARGA RESMI TERBARU) ---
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

# --- DEFAULT TARGET PENJUALAN ---
DEFAULT_TARGET_RULES = {
    "D.Super 12": {"target_spg": 40, "target_team": 80, "group": "D_Super"},
    "D.Super Kretek 12": {"target_spg": 40, "target_team": 80, "group": "D_Super"},
    "MLD Fresh Cola 16": {"target_spg": 40, "target_team": 80, "group": "D_Super"},
    "D.76 Apel Royal 12": {"target_spg": 40, "target_team": 80, "group": "D_76_Apel"},
    "D.76 Apel 12": {"target_spg": 40, "target_team": 80, "group": "D_76_Apel"},
    "Djarum 76 Aksara 12": {"target_spg": 40, "target_team": 80},
    "Black Matcha K12": {"target_spg": 40, "target_team": 80, "group": "Black_Matcha"},
    "Black Matcha Siro 16": {"target_spg": 40, "target_team": 80, "group": "Black_Matcha"},
    "Black Matcha Kuro 16": {"target_spg": 40, "target_team": 80, "group": "Black_Matcha"},
    "Forte Fuji Apple 20": {"target_spg": 30, "target_team": 60, "group": "Forte"},
    "Forte Hokkaido Melon 20": {"target_spg": 30, "target_team": 60, "group": "Forte"},
    "LA Lights 16": {"target_spg": 40, "target_team": 80, "group": "LA_Family"},
    "LA Ice 16": {"target_spg": 40, "target_team": 80, "group": "LA_Family"},
    "LA Ice Purple Boost 16": {"target_spg": 40, "target_team": 80, "group": "LA_Family"},
    "LA Ice Mangoboost 16": {"target_spg": 40, "target_team": 80, "group": "LA_Family"},
    "LA Bold 16": {"target_spg": 40, "target_team": 80, "group": "Bold_Family"},
    "LA Bold 20": {"target_spg": 40, "target_team": 80, "group": "Bold_Family"},
    "LA Bold 16 - Venue Shamrock": {"target_spg": 25, "target_team": 50, "group": "Venue_Shamrock"},
    "LA Bold 20 - Venue Shamrock": {"target_spg": 25, "target_team": 50, "group": "Venue_Shamrock"},
}


DEFAULT_BIAYA_PENGELUARAN = {
    "Konsumsi / Makan": 0,
    "BBM / Transport": 0,
    "Parkir & Tol": 0,
    "ATK & Perlengkapan": 0,
    "Sewa Tempat / Lapak": 0,
    "Lain-lain": 0,
}

def get_target_for_brand(brand: str, role: str = "spg") -> int:
    rule = DEFAULT_TARGET_RULES.get(str(brand).strip(), {"spg": 40, "spv": 80})
    return int(rule.get(role.lower(), 40))

def hitung_omset(brand: str, qty_pack: int | float, harga_map: dict | None = None) -> int:
    source = harga_map if harga_map is not None else DEFAULT_HARGA_KONSUMEN
    harga = int(source.get(str(brand).strip(), DEFAULT_HARGA_KONSUMEN.get(str(brand).strip(), 0)))
    return int(float(qty_pack or 0) * harga)
