
# ====================================================
# PEMUATAN POLIGON DAN DATA WILAYAH
# ====================================================
# Source: geo/loader.py
def _normalize_district_key(value) -> str:
    return "".join(str(value or "").split()).casefold()


def _canonical_district_name(name: str) -> str:
    target_key = _normalize_district_key(name)
    if not target_key:
        return ""
    for item in load_geojson_index(_file_mtime(GEOJSON_INDEX_FILE)).values():
        canonical_name = str(item.get("nm_kecamatan") or "").strip()
        if _normalize_district_key(canonical_name) == target_key:
            return canonical_name
    return str(name).strip()


@st.cache_data(ttl=3600, max_entries=8, show_spinner=False)
def _get_kecamatan_filepath_map(index_mtime: int) -> dict:
    """Cache mapping kecamatan names to their GeoJSON files."""
    result = {}
    if os.path.exists(GEOJSON_INDEX_FILE):
        try:
            index = _cached_read_json(GEOJSON_INDEX_FILE, _file_mtime(GEOJSON_INDEX_FILE))
            if isinstance(index, dict):
                for key, value in index.items():
                    if isinstance(value, dict) and value.get("file"):
                        result[str(key).strip().casefold()] = value["file"]
        except Exception:
            pass
    return result


@st.cache_data(ttl=3600, show_spinner=False)
def load_geojson_index(mtime: float = 0.0) -> dict:
    if os.path.exists(GEOJSON_INDEX_FILE):
        try:
            raw_index = _cached_read_json(GEOJSON_INDEX_FILE, _file_mtime(GEOJSON_INDEX_FILE))
            if isinstance(raw_index, dict):
                return {
                    str(key).strip().casefold(): {"nm_kecamatan": str(key).strip(), **value}
                    for key, value in raw_index.items()
                    if isinstance(value, dict)
                }
        except Exception:
            pass
    return {}


def _resolve_kecamatan_filepath(nm_kecamatan: str) -> str | None:
    if not nm_kecamatan:
        return None
    target = str(nm_kecamatan).strip()
    file_map = _get_kecamatan_filepath_map(_file_mtime(GEOJSON_INDEX_FILE))
    target_key = _normalize_district_key(target)
    candidate = next(
        (
            filepath
            for name, filepath in file_map.items()
            if _normalize_district_key(name) == target_key
        ),
        None,
    )
    if candidate:
        if os.path.exists(candidate):
            return candidate
        base_candidate = os.path.join("geojson_by_kecamatan", os.path.basename(candidate))
        if os.path.exists(base_candidate):
            return base_candidate
    slug = re.sub(r"[^a-z0-9]+", "_", target.lower()).strip("_")
    fallback_path = os.path.join("geojson_by_kecamatan", f"{slug}.geojson")
    if os.path.exists(fallback_path):
        return fallback_path
    return None


@st.cache_data(ttl=3600, max_entries=40, show_spinner=False)
def load_kecamatan_geojson(nm_kecamatan: str, mtime: float = 0.0) -> dict | None:
    filepath = _resolve_kecamatan_filepath(nm_kecamatan)
    if not filepath:
        return None
    try:
        with open(filepath, "r", encoding="utf-8") as file:
            return json.load(file)
    except Exception as exc:
        st.error(f"Gagal memuat GeoJSON kecamatan '{nm_kecamatan}': {exc}")
        return None


@st.cache_data(ttl=3600, max_entries=40, show_spinner=False)
def load_kecamatan_gdf(nm_kecamatan: str, mtime: float = 0.0):
    data = load_kecamatan_geojson(nm_kecamatan, mtime)
    if not data:
        return None
    try:
        import geopandas as gpd

        gdf = gpd.GeoDataFrame.from_features(data)
        if gdf.crs is None:
            gdf.set_crs("EPSG:4326", inplace=True)
        return gdf
    except Exception as exc:
        st.error(f"Gagal memproses geometri kecamatan '{nm_kecamatan}': {exc}")
        return None


def _build_map_tooltip_text(fields: list[tuple[str, object]]) -> str:
    rows = []
    for label, value in fields:
        text = "" if value is None else str(value).strip()
        if text.casefold() in {"", "nan", "none", "<na>"}:
            text = "-"
        rows.append(f"{label}: {text}")
    return "\n".join(rows)


def _build_pydeck_point_records(dataframe: pd.DataFrame) -> list[dict]:
    cols = [
        "Longitude",
        "Latitude",
        "Urutan",
        "Titik_Color",
        "Indikator_Titik",
        "Tooltip_Text",
    ]
    for extra in ("Point_Option_Label", "Link_Google_Maps", "Koordinat_Str", "Label_Titik"):
        if extra in dataframe.columns:
            cols.append(extra)

    records = dataframe[cols].to_dict(orient="records")
    for record in records:
        record["Longitude"] = float(record["Longitude"])
        record["Latitude"] = float(record["Latitude"])
        record["Urutan"] = int(record["Urutan"])
        record["Titik_Color"] = [int(value) for value in record["Titik_Color"]]
        record["Indikator_Titik"] = str(record["Indikator_Titik"])
        record["Tooltip_Text"] = str(record["Tooltip_Text"])
        for extra in ("Point_Option_Label", "Link_Google_Maps", "Koordinat_Str", "Label_Titik"):
            if extra in record:
                record[extra] = str(record[extra] or "")
    return records


def _normalize_map_coordinate(value, axis: str) -> float:
    numeric = pd.to_numeric(value, errors="coerce")
    if pd.isna(numeric):
        return float("nan")
    numeric = float(numeric)

    if axis == "latitude":
        coordinate_limit = 90
        degree_digits = 1
        plausible_bounds = (-8, -6)
    elif axis == "longitude":
        coordinate_limit = 180
        degree_digits = 3
        plausible_bounds = (112, 114)
    else:
        raise ValueError(f"Sumbu koordinat tidak valid: {axis}")

    if abs(numeric) <= coordinate_limit:
        return numeric
    if not numeric.is_integer():
        return float("nan")

    digits = str(abs(int(numeric)))
    if len(digits) <= degree_digits:
        return float("nan")
    restored = float(f"{digits[:degree_digits]}.{digits[degree_digits:]}")
    if numeric < 0:
        restored *= -1
    return (
        restored
        if plausible_bounds[0] <= restored <= plausible_bounds[1]
        else float("nan")
    )


def _calculate_map_view(
    dataframes: list[pd.DataFrame],
    polygon_features: list[dict] | None = None,
) -> tuple[float, float, float] | None:
    coordinate_frames = []
    for dataframe in dataframes:
        if dataframe.empty or not {"Latitude", "Longitude"}.issubset(dataframe.columns):
            continue
        coordinates = dataframe[["Latitude", "Longitude"]].apply(
            pd.to_numeric, errors="coerce"
        ).dropna()
        coordinates = coordinates[
            coordinates["Latitude"].between(-90, 90)
            & coordinates["Longitude"].between(-180, 180)
        ]
        if not coordinates.empty:
            coordinate_frames.append(coordinates)

    if polygon_features:
        from shapely.geometry import shape

        polygon_bounds = []
        for feature in polygon_features:
            geometry = feature.get("geometry")
            if not geometry:
                continue
            min_lon, min_lat, max_lon, max_lat = shape(geometry).bounds
            polygon_bounds.extend(
                [
                    {"Latitude": min_lat, "Longitude": min_lon},
                    {"Latitude": max_lat, "Longitude": max_lon},
                ]
            )
        if polygon_bounds:
            coordinate_frames.append(pd.DataFrame(polygon_bounds))

    if not coordinate_frames:
        return None

    coordinates = pd.concat(coordinate_frames, ignore_index=True)
    min_lat, max_lat = coordinates["Latitude"].min(), coordinates["Latitude"].max()
    min_lon, max_lon = coordinates["Longitude"].min(), coordinates["Longitude"].max()
    center_lat = (min_lat + max_lat) / 2
    center_lon = (min_lon + max_lon) / 2
    latitude_span = max(max_lat - min_lat, 0.001)
    longitude_span = max(max_lon - min_lon, 0.001) * math.cos(
        math.radians(center_lat)
    )
    visible_span = max(latitude_span, longitude_span)
    zoom = min(13.0, max(8.0, math.log2(360 * 600 / (512 * visible_span))))
    return center_lat, center_lon, zoom


def _build_team_route_records(
    dataframe: pd.DataFrame,
) -> list[dict]:
    red_route_color = [220, 38, 38, 220]
    route_records = []
    for (date_value, team_value), group in dataframe.groupby(
        ["Tanggal", "Promotor"], dropna=False, sort=False
    ):
        team_name = "-" if pd.isna(team_value) else str(team_value).strip() or "-"
        date_name = "-" if pd.isna(date_value) else str(date_value)
        path = group[["Longitude", "Latitude"]].values.tolist()
        if len(path) < 2:
            continue
        route_records.append(
            {
                "path": path,
                "name": f"Rute {team_name} | {date_name}",
                "Urutan": 0,
                "Rute_Color": red_route_color,
                "Tooltip_Text": f"Team: {team_name}\nTanggal: {date_name}",
            }
        )
    return route_records


@st.cache_data(show_spinner=False)
def _load_warkop_titik_cached(filepath: str, mtime: float) -> pd.DataFrame:
    df_w = load_warkop_titik(filepath, mtime)
    if df_w is None or df_w.empty:
        return pd.DataFrame()

    df_w = df_w.copy()
    nama_s = df_w.get("Nama", pd.Series("-", index=df_w.index)).fillna("-").astype(str)
    alamat_s = df_w.get("Alamat", pd.Series("-", index=df_w.index)).fillna("-").astype(str)
    sektor_s = df_w.get("Sektor", pd.Series("-", index=df_w.index)).fillna("-").astype(str)

    df_w["Tooltip_Text"] = (
        "Nama Warkop/LKK: " + nama_s
        + "\nAlamat: " + alamat_s
        + "\nKecamatan/Sektor: " + sektor_s
    )
    return df_w


def _build_filtered_sales_tooltip(df: pd.DataFrame) -> pd.Series:
    urutan_s = "#" + df["Urutan"].astype(str) + " (Jam: " + df["Jam_Label"].astype(str) + ")"
    warkop_s = df.get("Warkop_LKK", pd.Series("-", index=df.index)).fillna("-").astype(str)
    kota_s = df.get("Kota_Kab", pd.Series("-", index=df.index)).fillna("-").astype(str)
    kec_s = df.get("Kecamatan", pd.Series("-", index=df.index)).fillna("-").astype(str)
    team_s = df.get("Promotor", pd.Series("-", index=df.index)).fillna("-").astype(str)
    spg_s = df.get("Nama_SPG", pd.Series("-", index=df.index)).fillna("-").astype(str)
    plat_s = df.get("Plat_Mobil", pd.Series("-", index=df.index)).fillna("-").astype(str)
    brand_s = df.get("Brand_Rokok", pd.Series("-", index=df.index)).fillna("-").astype(str)
    bks_s = df.get("Jumlah_Bungkus", pd.Series("-", index=df.index)).fillna("-").astype(str)
    coord_s = df["Koordinat_Str"].fillna("-").astype(str)
    waktu_s = df.get("Waktu", pd.Series("-", index=df.index)).fillna("-").astype(str)

    return (
        "Kunjungan Ke: " + urutan_s
        + "\nWarkop/LKK: " + warkop_s
        + "\nWilayah: " + kota_s + " / " + kec_s
        + "\nTeam: " + team_s
        + "\nSPG: " + spg_s
        + "\nPlat: " + plat_s
        + "\nBrand & Penjualan: " + brand_s + " (" + bks_s + " bks)"
        + "\nKoordinat: " + coord_s
        + "\nWaktu: " + waktu_s
    )

MAP_POLYGON_SIMPLIFY_TOLERANCE_DEGREES = 0.00002


@st.cache_data(ttl=3600, show_spinner=False)
def build_polygon_features(
    kecamatan_tuple: tuple,
    source_signature: tuple = (),
) -> list:
    """Build combined PyDeck features for the selected districts."""
    from shapely.geometry import mapping, shape

    gresik_set = {name.casefold() for name in KECAMATAN_BY_KOTA["Gresik"]}
    source_by_name = {
        name: (filepath, mtime)
        for name, filepath, mtime in source_signature
    }
    features = []
    for kecamatan_name in kecamatan_tuple:
        is_gresik = kecamatan_name.strip().casefold() in gresik_set
        fill_color = [16, 185, 129, 35] if is_gresik else [30, 144, 255, 35]
        line_color = [5, 150, 105, 210] if is_gresik else [37, 99, 235, 210]
        city_label = "Gresik" if is_gresik else "Surabaya"
        filepath, mtime = source_by_name.get(kecamatan_name, (None, 0))
        if filepath is None:
            filepath = _resolve_kecamatan_filepath(kecamatan_name)
            mtime = _file_mtime(filepath) if filepath else 0
        geojson = load_kecamatan_geojson(kecamatan_name, mtime)
        if not geojson or not isinstance(geojson.get("features"), list):
            continue
        for feature in geojson["features"]:
            properties = dict(feature.get("properties") or {})
            properties.setdefault("Kota_Wilayah", city_label)
            properties["fill_color"] = fill_color
            properties["line_color"] = line_color
            tooltip_text = _build_map_tooltip_text(
                [
                    (
                        "Sektor",
                        properties.get("nm_kecamatan")
                        or properties.get("Sektor")
                        or properties.get("Kecamatan")
                        or kecamatan_name,
                    ),
                    (
                        "Kota",
                        properties.get("Kota_Wilayah")
                        or properties.get("kota_kab")
                        or city_label,
                    ),
                ]
            )
            properties["Tooltip_Text"] = tooltip_text
            geometry = feature.get("geometry")
            if geometry:
                geometry = mapping(
                    shape(geometry).simplify(
                        MAP_POLYGON_SIMPLIFY_TOLERANCE_DEGREES,
                        preserve_topology=True,
                    )
                )
            features.append({
                "type": "Feature",
                "properties": properties,
                "geometry": geometry,
                "Tooltip_Text": tooltip_text,
            })
    return features


def load_master_wilayah(kota, kecamatan_list=None):
    city = str(kota or "").strip().casefold()
    if city == "surabaya":
        all_districts = KECAMATAN_BY_KOTA["Surabaya"]
    elif city == "gresik":
        all_districts = KECAMATAN_BY_KOTA["Gresik"]
    else:
        return None

    target_districts = (
        [str(name).strip() for name in kecamatan_list if str(name).strip()]
        if kecamatan_list is not None
        else all_districts
    )
    geodataframes = []
    for district in target_districts:
        filepath = _resolve_kecamatan_filepath(district)
        mtime = _file_mtime(filepath) if filepath else 0
        geodataframe = load_kecamatan_gdf(district, mtime)
        if geodataframe is not None and not geodataframe.empty:
            geodataframe_copy = geodataframe.copy()
            if "nm_kecamatan" not in geodataframe_copy.columns:
                geodataframe_copy["nm_kecamatan"] = district
            geodataframes.append(geodataframe_copy)
    if not geodataframes:
        return None
    import geopandas as gpd

    combined = pd.concat(geodataframes, ignore_index=True)
    return gpd.GeoDataFrame(combined, crs="EPSG:4326")


def _city_geojson_signature(kota: str) -> tuple:
    city = str(kota or "").strip().casefold()
    districts = (
        KECAMATAN_BY_KOTA["Surabaya"]
        if city == "surabaya"
        else KECAMATAN_BY_KOTA["Gresik"]
        if city == "gresik"
        else []
    )
    signature = []
    for district in districts:
        filepath = _resolve_kecamatan_filepath(district)
        signature.append(
            (district, filepath or "", _file_mtime(filepath) if filepath else 0)
        )
    return tuple(signature)


@st.cache_resource(ttl=3600, max_entries=4, show_spinner=False)
def _cached_city_boundary(kota: str, geojson_signature: tuple):
    from shapely.geometry import shape
    from shapely.ops import unary_union

    geometries = []
    for district, _, mtime in geojson_signature:
        geojson = load_kecamatan_geojson(district, mtime)
        if not geojson or not isinstance(geojson.get("features"), list):
            continue
        for feature in geojson["features"]:
            geometry = feature.get("geometry")
            if isinstance(geometry, dict):
                try:
                    geometries.append(shape(geometry))
                except (TypeError, ValueError) as exc:
                    st.error(
                        f"Gagal memproses geometri kecamatan '{district}': {exc}"
                    )
    if not geometries:
        return None
    boundary = unary_union(geometries)
    return None if boundary is None or boundary.is_empty else boundary


def is_point_within_city(kota, point) -> bool | None:
    """Check a GPS point against the combined district polygons for a city."""
    city_geodata_signature = _city_geojson_signature(kota)
    if not city_geodata_signature:
        return None
    city_boundary = _cached_city_boundary(
        str(kota or "").strip(), city_geodata_signature
    )
    if city_boundary is None:
        return None
    return bool(city_boundary.covers(point))


@st.cache_resource(ttl=3600, max_entries=40, show_spinner=False)
def _cached_kecamatan_boundary(kecamatan: str, filepath: str, mtime: int):
    from shapely.geometry import shape
    from shapely.ops import unary_union

    geojson = load_kecamatan_geojson(kecamatan, mtime)
    if not geojson or not isinstance(geojson.get("features"), list):
        return None

    geometries = []
    for feature in geojson["features"]:
        geometry = feature.get("geometry")
        if isinstance(geometry, dict):
            try:
                geometries.append(shape(geometry))
            except (TypeError, ValueError) as exc:
                st.error(f"Gagal memproses poligon kecamatan '{kecamatan}': {exc}")
                return None
    if not geometries:
        return None
    boundary = unary_union(geometries)
    return None if boundary is None or boundary.is_empty else boundary


def is_point_within_kecamatan(
    kecamatan: str,
    latitude: float,
    longitude: float,
) -> bool | None:
    """Return whether a GPS point falls inside a district polygon, or None if unavailable."""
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

    filepath = _resolve_kecamatan_filepath(kecamatan)
    if not filepath:
        return None
    boundary = _cached_kecamatan_boundary(
        str(kecamatan).strip(),
        filepath,
        _file_mtime(filepath),
    )
    if boundary is None:
        return None

    from shapely.geometry import Point

    return bool(boundary.covers(Point(longitude, latitude)))


def build_warkop_polygon_audit_dataframe(df_master: pd.DataFrame) -> pd.DataFrame:
    columns = [
        "No",
        "Kota",
        "Kecamatan",
        "Nama Warkop / LKK",
        "Latitude",
        "Longitude",
        "Hasil Poligon",
        "Kecamatan dari Poligon",
        "Lihat di peta",
    ]
    if df_master is None or df_master.empty:
        return pd.DataFrame(columns=columns)

    districts = get_geo_districts("")
    rows = []
    for _, row in df_master.iterrows():
        district = str(row.get("Kecamatan") or "").strip()
        latitude = _normalize_map_coordinate(row.get("Latitude"), "latitude")
        longitude = _normalize_map_coordinate(row.get("Longitude"), "longitude")
        polygon_district = "-"
        map_link = ""
        if (
            not district
            or not math.isfinite(latitude)
            or not math.isfinite(longitude)
            or not -90 <= latitude <= 90
            or not -180 <= longitude <= 180
            or (latitude == 0 and longitude == 0)
        ):
            result = "Koordinat tidak valid"
        else:
            map_link = (
                "https://www.google.com/maps/search/?api=1&query="
                f"{latitude:.6f},{longitude:.6f}"
            )
            within_assigned_district = is_point_within_kecamatan(
                district,
                latitude,
                longitude,
            )
            if within_assigned_district is True:
                result = "Sesuai poligon"
                polygon_district = district
            elif within_assigned_district is None:
                result = "Poligon kecamatan tidak ditemukan"
            else:
                matching_districts = [
                    candidate
                    for candidate in districts
                    if _normalize_district_key(candidate)
                    != _normalize_district_key(district)
                    and is_point_within_kecamatan(
                        candidate,
                        latitude,
                        longitude,
                    )
                    is True
                ]
                result = "Di luar poligon sektor"
                polygon_district = ", ".join(matching_districts) or (
                    "Tidak masuk poligon manapun"
                )

        audit_row = {
            "No": row.get("No", ""),
            "Kota": row.get("Kota", ""),
            "Kecamatan": district,
            "Nama Warkop / LKK": row.get("Nama Warkop / LKK", ""),
            "Latitude": latitude,
            "Longitude": longitude,
            "Hasil Poligon": result,
            "Kecamatan dari Poligon": polygon_district,
            "Lihat di peta": map_link,
        }
        rows.append(audit_row)

    return pd.DataFrame(rows, columns=columns)


def get_geo_districts(kota: str) -> list[str]:
    """Get district names without loading all polygon data."""
    city = str(kota or "").strip().casefold()
    if city == "surabaya":
        return sorted(KECAMATAN_BY_KOTA["Surabaya"])
    if city == "gresik":
        return sorted(KECAMATAN_BY_KOTA["Gresik"])
    index = load_geojson_index(_file_mtime(GEOJSON_INDEX_FILE))
    return sorted(item["nm_kecamatan"] for item in index.values())

# ====================================================
# KOMPONEN UI, FORMAT DATA, DAN TABEL
# ====================================================
# Source: ui/components.py
_SALES_NUMBER_MARKERS = (
    "bungkus",
    "omset",
    "terjual",
    "stok",
    "uang",
    "harga",
    "transaksi",
    "konsumen_beli",
    "target",
)
