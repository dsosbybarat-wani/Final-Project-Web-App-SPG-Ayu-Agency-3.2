

@st.cache_data(show_spinner=False)
def _cached_load_sup_transformed(path: str, mtime: int) -> pd.DataFrame:
    df = pd.read_csv(path)
    for column in EXPECTED_SUPERVISI_COLUMNS:
        if column not in df.columns:
            df[column] = "-"
    return df[EXPECTED_SUPERVISI_COLUMNS]


def load_supervisi_database():
    if os.path.exists(DB_SUPERVISI_KONTAK_FILE):
        try:
            return _cached_load_sup_transformed(
                DB_SUPERVISI_KONTAK_FILE,
                _file_mtime(DB_SUPERVISI_KONTAK_FILE),
            ).copy()
        except Exception:
            return pd.DataFrame(columns=EXPECTED_SUPERVISI_COLUMNS)
    return pd.DataFrame(columns=EXPECTED_SUPERVISI_COLUMNS)


def save_supervisi_database(df):
    with _supabase_queue_guard(DB_SUPERVISI_KONTAK_FILE):
        write_dataframe_atomic(df, DB_SUPERVISI_KONTAK_FILE)


# --- Koreksi koordinat master yang disetujui Admin (disimpan di Supabase, tahan reboot) ---
@st.cache_data(ttl=60, show_spinner=False)
def _lkk_fetch_corrections():
    try:
        return _lkk_validation_request("lkk_coordinate_history", params={
            "select": "lkk_id,old_latitude,old_longitude,new_latitude,new_longitude",
            "application_status": "eq.APPLIED", "order": "applied_at.asc", "limit": "1000"})
    except Exception:
        return []


def _lkk_overlay_corrections(df, name_col="Nama Warkop / LKK"):
    """Timpa koordinat hanya jika nilai di Excel masih sama dengan koordinat lama.

    Edit manual di Master Lokasi karena itu tetap diutamakan.
    """
    try:
        rows = _lkk_fetch_corrections()
        kec_col = "Kecamatan" if "Kecamatan" in df.columns else "Sektor"
        if not rows or df.empty or not {"Kota", kec_col, name_col, "Latitude", "Longitude"}.issubset(df.columns):
            return df
        keys = pd.Series([_lkk_master_key(a, b, c) for a, b, c in
                          zip(df["Kota"], df[kec_col], df[name_col])], index=df.index)
        df = df.copy()
        for row in rows:
            if row.get("old_latitude") is None or row.get("old_longitude") is None:
                continue
            for idx in keys.index[keys == str(row["lkk_id"])]:
                lat = _normalize_map_coordinate(df.at[idx, "Latitude"], "latitude")
                lon = _normalize_map_coordinate(df.at[idx, "Longitude"], "longitude")
                if (abs(lat - float(row["old_latitude"])) < 1e-6
                        and abs(lon - float(row["old_longitude"])) < 1e-6):
                    for col, value in (("Latitude", row["new_latitude"]), ("Longitude", row["new_longitude"])):
                        if df[col].dtype.kind != "f":
                            df[col] = df[col].astype(object)
                        df.at[idx, col] = float(value)
        return df
    except Exception:
        return df


def load_master_lokasi_excel(apply_corrections: bool = True):
    path = MASTER_LOKASI_FILE
    if os.path.exists(path):
        try:
            df = _cached_read_excel(path, _file_mtime(path)).copy()
        except Exception as exc:
            st.error(f"Gagal membaca file Excel {path}: {exc}")
            return pd.DataFrame(columns=["Kota", "Kecamatan", "Nama Warkop / LKK", "Alamat Warkop / LKK"])

        df = normalize_location_master_columns(df)

        for col in ["Kota", "Kecamatan", "Nama Warkop / LKK", "Alamat Warkop / LKK"]:
            if col not in df.columns:
                df[col] = ""
            df[col] = df[col].fillna("").astype(str).str.strip()

        valid_name = ~df["Nama Warkop / LKK"].str.casefold().isin(
            {"", "nan", "none"}
        )
        valid_district = ~df["Kecamatan"].str.casefold().isin(
            {"", "nan", "none"}
        )
        df = df[valid_name & valid_district].copy()

        df = df.reset_index(drop=True)
        return _lkk_overlay_corrections(df) if apply_corrections else df

    st.error(f"File {path} tidak ditemukan di root project.")
    return pd.DataFrame(columns=["Kota", "Kecamatan", "Nama Warkop / LKK", "Alamat Warkop / LKK"])


def save_master_lokasi_excel(df_excel):
    try:
        write_dataframe_atomic(
            location_master_for_storage(df_excel),
            MASTER_LOKASI_FILE,
            sheet_name="Data LKK Rapih",
        )
        return True
    except Exception as exc:
        st.error(f"Gagal menyimpan file Excel: {exc}")
        return False


def append_new_lkk_to_master(
    kota: str,
    kecamatan: str,
    nama_warkop: str,
    alamat: str,
    latitude: float,
    longitude: float,
    allow_duplicate: bool = False,
) -> bool:
    """Append an LKK only after validating its district and duplicate status."""
    try:
        latitude = float(latitude)
        longitude = float(longitude)
    except (TypeError, ValueError):
        return False
    if (
        not math.isfinite(latitude)
        or not math.isfinite(longitude)
        or not -90 <= latitude <= 90
        or not -180 <= longitude <= 180
    ):
        return False

    df_master = load_master_lokasi_excel()
    if df_master is None:
        df_master = pd.DataFrame(
            columns=["Kota", "Kecamatan", "Nama Warkop / LKK", "Alamat Warkop / LKK"]
        )

    c_kota = next((c for c in df_master.columns if "kota" in str(c).lower()), "Kota")
    c_kec = next((c for c in df_master.columns if "kec" in str(c).lower() or "wilayah" in str(c).lower()), "Kecamatan")
    c_wrk = next((c for c in df_master.columns if "warkop" in str(c).lower() or "lkk" in str(c).lower() or "nama" in str(c).lower()), "Nama Warkop / LKK")
    c_alm = next((c for c in df_master.columns if "alamat" in str(c).lower() or "address" in str(c).lower()), "Alamat Warkop / LKK")
    c_lat = next(
        (c for c in df_master.columns if str(c).strip().casefold() == "latitude"),
        "Latitude",
    )
    c_lon = next(
        (c for c in df_master.columns if str(c).strip().casefold() == "longitude"),
        "Longitude",
    )

    kota_cf = _normalize_lkk_value(kota)
    kec_cf = _normalize_lkk_value(kecamatan)
    wrk_cf = _normalize_lkk_value(nama_warkop)

    if not wrk_cf or not kec_cf:
        return False

    dup = (
        df_master[c_kec].map(_normalize_lkk_value).eq(kec_cf)
        & df_master[c_wrk].map(_normalize_lkk_value).eq(wrk_cf)
    )
    if c_kota in df_master.columns:
        dup &= df_master[c_kota].map(_normalize_lkk_value).eq(kota_cf)
    if c_alm in df_master.columns:
        exact_address = (
            df_master[c_alm]
            .astype(str)
            .map(_normalize_lkk_value)
            .eq(_normalize_lkk_value(alamat))
        )
        if (dup & exact_address).any():
            return False
    if dup.any() and not allow_duplicate:
        return False
    if is_point_within_kecamatan(kecamatan, latitude, longitude) is not True:
        return False

    new_row = {
        c_kota: str(kota or "Surabaya").strip(),
        c_kec: str(kecamatan).strip(),
        c_wrk: str(nama_warkop).strip(),
        c_alm: str(alamat or "-").strip() or "-",
        c_lat: latitude,
        c_lon: longitude,
    }
    df_master = pd.concat([df_master, pd.DataFrame([new_row])], ignore_index=True)
    return save_master_lokasi_excel(df_master)


def find_similar_lkk_master_names(
    df_master: pd.DataFrame,
    nama_warkop: str,
    kota: str,
    kecamatan: str,
) -> list[tuple[str, float]]:
    """Cari nama LKK di kota/kecamatan yang sama dengan kemiripan minimal 80%."""
    if df_master is None or df_master.empty or not nama_warkop.strip():
        return []

    required_columns = {"Kota", "Kecamatan", "Nama Warkop / LKK"}
    if not required_columns.issubset(df_master.columns):
        return []

    def normalize_name(value: object) -> str:
        return re.sub(r"[^\w]+", " ", str(value).casefold()).strip()

    proposed = normalize_name(nama_warkop)
    same_area = df_master[
        df_master["Kota"].astype(str).str.strip().str.casefold()
        .eq(str(kota).strip().casefold())
        & df_master["Kecamatan"].astype(str).str.strip().str.casefold()
        .eq(str(kecamatan).strip().casefold())
    ]

    matches: dict[str, tuple[str, float]] = {}
    for existing_name in same_area["Nama Warkop / LKK"].dropna().astype(str):
        normalized_existing = normalize_name(existing_name)
        if not normalized_existing:
            continue
        similarity = SequenceMatcher(
            None, proposed, normalized_existing, autojunk=False
        ).ratio()
        if similarity >= 0.8:
            matches[normalized_existing] = (existing_name.strip(), similarity)

    return sorted(matches.values(), key=lambda match: match[1], reverse=True)


def _normalize_lkk_value(value: object) -> str:
    text = str(value).strip()
    if text.casefold() in {"nan", "none", "<na>"}:
        return ""
    return " ".join(text.casefold().split())


def find_exact_lkk_master_duplicate(
    df_master: pd.DataFrame,
    kota: str,
    kecamatan: str,
    nama_warkop: str,
    alamat: str,
) -> tuple[str, str] | None:
    if df_master is None or df_master.empty:
        return None
    required_columns = {"Kota", "Kecamatan", "Nama Warkop / LKK"}
    if not required_columns.issubset(df_master.columns):
        return None
    alamat_column = next(
        (column for column in df_master.columns if "alamat" in str(column).casefold()),
        None,
    )
    for _, row in df_master.iterrows():
        if (
            _normalize_lkk_value(row.get("Kota")) == _normalize_lkk_value(kota)
            and _normalize_lkk_value(row.get("Kecamatan"))
            == _normalize_lkk_value(kecamatan)
            and _normalize_lkk_value(row.get("Nama Warkop / LKK"))
            == _normalize_lkk_value(nama_warkop)
            and _normalize_lkk_value(row.get(alamat_column, "") if alamat_column else "")
            == _normalize_lkk_value(alamat)
        ):
            return (
                str(row.get("Nama Warkop / LKK", "")).strip(),
                str(row.get(alamat_column, "") if alamat_column else "").strip(),
            )
    return None


def find_nearby_lkk_master_points(
    df_master: pd.DataFrame,
    latitude: float,
    longitude: float,
    threshold_meters: float = LKK_DUPLICATE_DISTANCE_WARNING_METERS,
) -> list[tuple[str, str, float]]:
    if df_master is None or df_master.empty:
        return []
    latitude_column = next(
        (column for column in df_master.columns if str(column).strip().casefold() == "latitude"),
        None,
    )
    longitude_column = next(
        (column for column in df_master.columns if str(column).strip().casefold() == "longitude"),
        None,
    )
    name_column = next(
        (
            column
            for column in df_master.columns
            if "warkop" in str(column).casefold()
            or "lkk" in str(column).casefold()
            or "nama" in str(column).casefold()
        ),
        None,
    )
    address_column = next(
        (column for column in df_master.columns if "alamat" in str(column).casefold()),
        None,
    )
    if not latitude_column or not longitude_column or not name_column:
        return []

    try:
        latitude = float(latitude)
        longitude = float(longitude)
    except (TypeError, ValueError):
        return []
    if not math.isfinite(latitude) or not math.isfinite(longitude):
        return []
    latitude_radians = math.radians(latitude)
    nearby = []
    seen = set()
    for _, row in df_master.iterrows():
        existing_latitude = _normalize_map_coordinate(
            row.get(latitude_column), "latitude"
        )
        existing_longitude = _normalize_map_coordinate(
            row.get(longitude_column), "longitude"
        )
        if not math.isfinite(existing_latitude) or not math.isfinite(existing_longitude):
            continue

        lat_delta = math.radians(existing_latitude - latitude)
        lon_delta = math.radians(existing_longitude - longitude)
        haversine = (
            math.sin(lat_delta / 2) ** 2
            + math.cos(latitude_radians)
            * math.cos(math.radians(existing_latitude))
            * math.sin(lon_delta / 2) ** 2
        )
        distance = 6_371_000 * 2 * math.atan2(
            math.sqrt(haversine), math.sqrt(max(0, 1 - haversine))
        )
        if distance > threshold_meters:
            continue

        name = str(row.get(name_column, "")).strip()
        address = str(row.get(address_column, "") if address_column else "").strip()
        key = (_normalize_lkk_value(name), _normalize_lkk_value(address), round(distance))
        if key not in seen:
            seen.add(key)
            nearby.append((name, address, distance))
    return sorted(nearby, key=lambda match: match[2])


def _build_lkk_duplicate_confirmation_signature(
    kota: str,
    kecamatan: str,
    nama_warkop: str,
    alamat: str,
    similar_matches: list[tuple[str, float]],
    nearby_matches: list[tuple[str, str, float]],
) -> tuple:
    return (
        _normalize_lkk_value(kota),
        _normalize_lkk_value(kecamatan),
        _normalize_lkk_value(nama_warkop),
        _normalize_lkk_value(alamat),
        tuple(
            (_normalize_lkk_value(name), round(similarity, 4))
            for name, similarity in similar_matches
        ),
        tuple(
            sorted(
                (
                    _normalize_lkk_value(name),
                    _normalize_lkk_value(address),
                )
                for name, address, _ in nearby_matches
            )
        ),
    )
