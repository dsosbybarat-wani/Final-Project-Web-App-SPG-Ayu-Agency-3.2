
# ====================================================
# ADMIN: PETA RUTE, POLIGON, DAN TITIK LAPANGAN
# ====================================================
# Source: pages/admin/map.py
def _prepare_warkop_quick_search_results(
    df_warkop: pd.DataFrame,
    query: str,
) -> pd.DataFrame:
    columns = ["Nama", "Alamat", "Sektor", "Zona", "Koordinat", "Google Maps"]
    if df_warkop.empty:
        return pd.DataFrame(columns=columns)

    results = df_warkop.copy()
    results["Nama"] = results["Nama"].fillna("").astype(str).str.strip()
    results["Latitude"] = results["Latitude"].map(
        lambda value: _normalize_map_coordinate(value, "latitude")
    )
    results["Longitude"] = results["Longitude"].map(
        lambda value: _normalize_map_coordinate(value, "longitude")
    )
    results = results.dropna(subset=["Latitude", "Longitude"])
    results = results[
        ~results["Nama"].str.casefold().isin({"", "-", "nan", "none"})
    ].copy()

    search_text = str(query or "").strip()
    if search_text:
        results = results[
            results["Nama"].str.contains(search_text, case=False, regex=False)
        ].copy()

    latitudes = results["Latitude"].map(lambda value: f"{value:.6f}")
    longitudes = results["Longitude"].map(lambda value: f"{value:.6f}")
    coordinate_pairs = list(zip(latitudes.tolist(), longitudes.tolist()))
    results["Koordinat"] = [
        f"{latitude}, {longitude}" for latitude, longitude in coordinate_pairs
    ]
    results["Google Maps"] = [
        f"https://www.google.com/maps/search/?api=1&query={latitude},{longitude}"
        for latitude, longitude in coordinate_pairs
    ]
    return results[columns].reset_index(drop=True)


def _filter_warkop_map_points(
    df_warkop: pd.DataFrame,
    selected_sectors: list[str],
) -> pd.DataFrame:
    if df_warkop.empty:
        return df_warkop.copy()

    selected_sector_keys = {
        _normalize_district_key(sector)
        for sector in selected_sectors
        if str(sector).strip()
    }
    if not selected_sector_keys:
        return df_warkop.iloc[0:0].copy()

    sectors = df_warkop.get(
        "Sektor",
        pd.Series("", index=df_warkop.index),
    ).fillna("").astype(str).map(
        _normalize_district_key
    )
    return df_warkop.loc[sectors.isin(selected_sector_keys)].copy()


def _prepare_supervisi_lock_map_points(
    lock_history,
    df_warkop: pd.DataFrame | None = None,
    df_supervisi: pd.DataFrame | None = None,
    schedule_details: dict | None = None,
) -> pd.DataFrame:
    columns = [
        "Promotor",
        "Nama_Supervisi",
        "Kota_Kab",
        "Kecamatan",
        "Warkop_LKK",
        "Alamat_Warkop",
        "Tanggal",
        "Waktu",
        "Latitude",
        "Longitude",
        "Koordinat_Str",
        "Link_Google_Maps",
        "Tooltip_Text",
    ]
    history_entries = []
    if isinstance(lock_history, list):
        history_entries.extend(lock_history)
    elif isinstance(lock_history, dict):
        nested_history = lock_history.get(LOCKED_LKK_HISTORY_KEY)
        if isinstance(nested_history, list):
            history_entries.extend(nested_history)
        for key, payload in lock_history.items():
            if key == LOCKED_LKK_HISTORY_KEY or not isinstance(payload, dict):
                continue
            active_entry = dict(payload)
            if not active_entry.get("team"):
                active_entry["team"] = str(key).strip()
            history_entries.append(active_entry)

    scheduled_supervisors = {}
    for assignment_key_value, detail in (schedule_details or {}).items():
        if not isinstance(detail, dict):
            continue
        key_parts = str(assignment_key_value).split("|")
        date_key = _map_date_key(
            detail.get("tanggal")
            or (key_parts[0] if key_parts else "")
        )
        city = normalize_text(detail.get("kota", ""))
        district = normalize_text(detail.get("kecamatan", ""))
        if len(key_parts) >= 3:
            city = city or key_parts[1]
            district = district or key_parts[2]
        supervisor_name = normalize_text(detail.get("supervisi", ""))
        if not date_key or not supervisor_name or supervisor_name.casefold() in {
            "-",
            "nan",
            "none",
        }:
            continue
        scheduled_supervisors[
            (
                date_key,
                _normalize_district_key(city),
                _normalize_district_key(district),
            )
        ] = supervisor_name

    warkop_lookup = {}
    if isinstance(df_warkop, pd.DataFrame) and not df_warkop.empty:
        for _, row in df_warkop.iterrows():
            warkop_name = str(row.get("Nama") or "").strip()
            if not warkop_name:
                continue
            latitude = _normalize_map_coordinate(row.get("Latitude"), "latitude")
            longitude = _normalize_map_coordinate(row.get("Longitude"), "longitude")
            if not math.isfinite(latitude) or not math.isfinite(longitude):
                continue
            key = " ".join(warkop_name.split()).casefold()
            warkop_lookup.setdefault(key, (latitude, longitude))

    if isinstance(df_supervisi, pd.DataFrame) and not df_supervisi.empty:
        required = {"Promotor", "Warkop_LKK", "Waktu"}
        if required.issubset(set(df_supervisi.columns)):
            for _, row in df_supervisi.iterrows():
                warkop_name = str(row.get("Warkop_LKK") or "").strip()
                warkop_key = " ".join(warkop_name.split()).casefold()
                matched = warkop_lookup.get(warkop_key)
                latitude = _normalize_map_coordinate(
                    row.get("Latitude"), "latitude"
                )
                longitude = _normalize_map_coordinate(
                    row.get("Longitude"), "longitude"
                )
                if (
                    not math.isfinite(latitude)
                    or not math.isfinite(longitude)
                ) and matched:
                    latitude, longitude = matched
                if not math.isfinite(latitude) or not math.isfinite(longitude):
                    continue
                history_entries.append(
                    {
                        "team": str(row.get("Promotor") or "").strip(),
                        "nama_supervisi": "",
                        "kota": str(row.get("Kota_Kab") or "").strip(),
                        "kecamatan": str(row.get("Kecamatan") or "").strip(),
                        "warkop": warkop_name,
                        "alamat": str(row.get("Alamat_Warkop") or "").strip(),
                        "tanggal": str(row.get("Waktu") or "")[:10],
                        "locked_at": str(row.get("Waktu") or "").strip(),
                        "latitude": latitude,
                        "longitude": longitude,
                    }
                )

    if not history_entries:
        return pd.DataFrame(columns=columns)

    records = []
    seen_points = set()
    for entry in history_entries:
        if not isinstance(entry, dict):
            continue
        latitude = _normalize_map_coordinate(entry.get("latitude"), "latitude")
        longitude = _normalize_map_coordinate(entry.get("longitude"), "longitude")
        if not math.isfinite(latitude) or not math.isfinite(longitude):
            warkop_name = str(entry.get("warkop") or "").strip()
            warkop_key = " ".join(warkop_name.split()).casefold()
            matched = warkop_lookup.get(warkop_key)
            if matched:
                latitude, longitude = matched
        if not math.isfinite(latitude) or not math.isfinite(longitude):
            continue
        point_key = (
            str(entry.get("team") or "").strip().casefold(),
            str(entry.get("tanggal") or entry.get("locked_at") or "")[:10],
            str(entry.get("kecamatan") or "").strip().casefold(),
            str(entry.get("warkop") or "").strip().casefold(),
            f"{latitude:.6f}",
            f"{longitude:.6f}",
        )
        if point_key in seen_points:
            continue
        seen_points.add(point_key)

        koordinat = f"{latitude:.6f}, {longitude:.6f}"
        link = (
            "https://www.google.com/maps/search/?api=1&query="
            f"{latitude:.6f},{longitude:.6f}"
        )
        waktu = str(entry.get("locked_at") or "").strip()
        tanggal = str(entry.get("tanggal") or waktu[:10]).strip()
        nama_supervisi = normalize_text(entry.get("nama_supervisi", ""))
        if not nama_supervisi or nama_supervisi.casefold() in {"-", "nan", "none"}:
            nama_supervisi = scheduled_supervisors.get(
                (
                    _map_date_key(tanggal or waktu[:10]),
                    _normalize_district_key(entry.get("kota", "")),
                    _normalize_district_key(entry.get("kecamatan", "")),
                ),
                "",
            )
        record = {
            "Promotor": str(entry.get("team") or "").strip() or "-",
            "Nama_Supervisi": nama_supervisi or "-",
            "Kota_Kab": str(entry.get("kota") or "").strip() or "-",
            "Kecamatan": str(entry.get("kecamatan") or "").strip() or "-",
            "Warkop_LKK": str(entry.get("warkop") or "").strip() or "-",
            "Alamat_Warkop": str(entry.get("alamat") or "").strip() or "-",
            "Tanggal": tanggal,
            "Waktu": waktu or "-",
            "Latitude": latitude,
            "Longitude": longitude,
            "Koordinat_Str": koordinat,
            "Link_Google_Maps": link,
        }
        record["Tooltip_Text"] = _build_map_tooltip_text(
            [
                ("Supervisi", record["Nama_Supervisi"]),
                ("Team", record["Promotor"]),
                ("Warkop / LKK", record["Warkop_LKK"]),
                ("Lokasi", f"{record['Kecamatan']}, {record['Kota_Kab']}"),
                ("Jam lock", record["Waktu"]),
                ("Koordinat", koordinat),
            ]
        )
        records.append(record)

    return pd.DataFrame(records, columns=columns)


def _map_date_key(value) -> str:
    if value is None or pd.isna(value):
        return ""
    if isinstance(value, (date, datetime, pd.Timestamp)):
        return value.strftime("%Y-%m-%d")

    text = str(value).strip()
    for pattern, date_format in (
        (r"^(\d{4}-\d{2}-\d{2})(?=$|[ T])", "%Y-%m-%d"),
        (r"^(\d{2}-\d{2}-\d{4})(?=$|[ T])", "%d-%m-%Y"),
    ):
        match = re.match(pattern, text)
        if match:
            try:
                return datetime.strptime(match.group(1), date_format).strftime(
                    "%Y-%m-%d"
                )
            except ValueError:
                return text
    return text


def _map_date_label(value: str) -> str:
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%d-%m-%Y")
    except ValueError:
        return value


def _map_date_filter_labels(*date_series: pd.Series) -> dict[str, str]:
    date_keys = {
        key
        for series in date_series
        for value in series.dropna()
        if (key := _map_date_key(value))
    }
    return {
        key: _map_date_label(key)
        for key in sorted(date_keys, reverse=True)
    }


def _filter_map_points_by_date(
    dataframe: pd.DataFrame,
    selected_date: str,
) -> pd.DataFrame:
    if selected_date == "Semua Tanggal" or "Tanggal" not in dataframe.columns:
        return dataframe.copy()
    date_keys = dataframe["Tanggal"].map(_map_date_key)
    return dataframe.loc[date_keys.eq(selected_date)].copy()


def _scheduled_district_names(scheduled_slots: list[dict]) -> list[str]:
    districts = {}
    for slot in scheduled_slots:
        district = _canonical_district_name(
            str(slot.get("kecamatan") or "").strip()
        )
        if district:
            districts.setdefault(_normalize_district_key(district), district)
    return sorted(districts.values(), key=str.casefold)


def _filter_schedule_slots_by_district(
    scheduled_slots: list[dict],
    selected_district: str,
) -> list[dict]:
    if selected_district == "Semua Kecamatan/Sektor":
        return list(scheduled_slots)
    selected_key = _normalize_district_key(selected_district)
    return [
        slot
        for slot in scheduled_slots
        if _normalize_district_key(slot.get("kecamatan")) == selected_key
    ]


def _filter_map_points_by_district(
    dataframe: pd.DataFrame,
    selected_district: str,
) -> pd.DataFrame:
    if dataframe.empty or "Kecamatan" not in dataframe.columns:
        return dataframe.copy()
    selected_key = _normalize_district_key(selected_district)
    district_keys = dataframe["Kecamatan"].fillna("").astype(str).map(
        _normalize_district_key
    )
    return dataframe.loc[district_keys.eq(selected_key)].copy()


def _map_layers_for_mode(layers: list, mode: str) -> list:
    polygon_layers = [
        layer
        for layer in layers
        if getattr(layer, "id", None) == "layer_poligon_kecamatan"
    ]
    if mode == "Gabungan":
        return list(layers)

    layer_ids_by_mode = {
        "Kunjungan SPG": {"layer_rute_spg", "layer_titik_spg"},
        "Titik Warkop": {"layer_titik_warkop"},
        "Titik Supervisi": {"layer_titik_supervisi"},
    }
    selected_ids = layer_ids_by_mode.get(mode, set())
    return polygon_layers + [
        layer for layer in layers if getattr(layer, "id", None) in selected_ids
    ]


def _gps_distance_m(lat1, lon1, lat2, lon2):
    """Haversine meters, None for invalid coordinates."""
    try:
        values = [float(x) for x in (lat1, lon1, lat2, lon2)]
        if not all(math.isfinite(x) for x in values):
            return None
        a, b, c, d = map(math.radians, values)
        delta = math.sin((c-a)/2)**2 + math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2
        return 6371000 * 2 * math.asin(min(1, math.sqrt(delta)))
    except (ValueError, TypeError):
        return None


def _gps_anomaly_table(spg_points, supervisor_points, master_points):
    """Read-only audit; only unique name+district master matches are trusted."""
    if master_points.empty:
        return pd.DataFrame()
    master = {}
    for _, r in master_points.iterrows():
        key = (str(r.get("Nama", "")).strip().casefold(), str(r.get("Sektor", "")).strip().casefold())
        master.setdefault(key, []).append(r)
    entries = []
    sources = [("SPG", spg_points, "Warkop_LKK", "Nama_SPG"),
               ("Supervisi", supervisor_points, "Warkop_LKK", "Nama_Supervisi")]
    for source, frame, location_field, person_field in sources:
        if frame.empty:
            continue
        for _, r in frame.iterrows():
            name = str(r.get(location_field, r.get("Nama_Warkop", ""))).strip()
            district = str(r.get("Kecamatan", r.get("Sektor", ""))).strip()
            matches = master.get((name.casefold(), district.casefold()), [])
            if len(matches) != 1:
                continue
            m = matches[0]
            distance = _gps_distance_m(r.get("Latitude"), r.get("Longitude"), m.get("Latitude"), m.get("Longitude"))
            if distance is not None and distance > 100:
                entries.append({"Sumber": source, "Tanggal": str(r.get("Tanggal", "")),
                                "Petugas": str(r.get(person_field, "")), "Warkop/LKK": name,
                                "Kecamatan": district, "Jarak ke Master (m)": round(distance, 1),
                                "Catatan": "ANOMALI >100 m - Perlu verifikasi GPS/master"})
    return pd.DataFrame(entries)


def render_admin_map():
    import pydeck as pdk

    st.markdown("## 🗺️ Visualisasi Peta Rute & Poligon Kecamatan")
    st.caption(
        "Pantau urutan kunjungan, jam, rute perjalanan, dan batas wilayah poligon kecamatan "
        "berdasarkan filter Team SPG, Nama SPG, dan Tanggal."
    )


    df_peta_all = load_admin_dashboard_sales()
    df_warkop_supervisi_lookup = _lkk_overlay_corrections(_load_warkop_titik_cached(
        WARKOP_GEOJSON_FILE,
        _file_mtime(WARKOP_GEOJSON_FILE),
    ), name_col="Nama")
    locked_points_state = load_locked_lkk_points()
    df_supervisi_all = _prepare_supervisi_lock_map_points(
        locked_points_state,
        df_warkop=df_warkop_supervisi_lookup,
        df_supervisi=load_supervisi_database(),
        schedule_details=load_details(),
    )
    df_supervisi_map = df_supervisi_all.copy()
    layers_list = []
    view_state = None
    df_filtered_map = pd.DataFrame()
    mode_warna_titik = "Per Tanggal"
    scheduled_slots = []
    kecamatan_peta_terpilih = []
    pilih_tgl = "Semua Tanggal"

    # ============================================================
    # FILTER (hanya jika ada data penjualan)
    # ============================================================
    if (
        not df_peta_all.empty
        and "Latitude" in df_peta_all.columns
        and "Longitude" in df_peta_all.columns
    ):
        df_peta_all = df_peta_all.copy()
        if "_Latitude_Num" in df_peta_all.columns:
            df_peta_all["Latitude"] = df_peta_all["_Latitude_Num"]
        else:
            df_peta_all["Latitude"] = pd.to_numeric(
                df_peta_all["Latitude"], errors="coerce"
            )

        if "_Longitude_Num" in df_peta_all.columns:
            df_peta_all["Longitude"] = df_peta_all["_Longitude_Num"]
        else:
            df_peta_all["Longitude"] = pd.to_numeric(
                df_peta_all["Longitude"], errors="coerce"
            )

        df_peta_all["Latitude"] = df_peta_all["Latitude"].map(
            lambda value: _normalize_map_coordinate(value, "latitude")
        )
        df_peta_all["Longitude"] = df_peta_all["Longitude"].map(
            lambda value: _normalize_map_coordinate(value, "longitude")
        )
        df_peta_all = df_peta_all.dropna(subset=["Latitude", "Longitude"])

        col_p1, col_p2, col_p3 = st.columns(3)
        with col_p1:
            team_options = set(
                df_peta_all["Promotor"].dropna().astype(str).tolist()
            )
            if not df_supervisi_all.empty:
                team_options.update(
                    df_supervisi_all["Promotor"].dropna().astype(str).tolist()
                )
            team_options.update(
                str(slot.get("team") or "").strip()
                for slot in get_scheduled_slots_for_date(None)
                if str(slot.get("team") or "").strip()
            )
            list_team_filter = ["Semua Team"] + sorted(
                team_options,
                key=str.casefold,
            )
            pilih_team = st.selectbox(
                "Filter Team", list_team_filter, key="peta_filter_team"
            )
        with col_p2:
            list_spg_filter = ["Semua SPG"] + sorted(
                df_peta_all["Nama_SPG"].dropna().astype(str).unique().tolist()
            )
            pilih_spg = st.selectbox(
                "Filter Nama SPG", list_spg_filter, key="peta_filter_spg"
            )
        with col_p3:
            tanggal_labels = _map_date_filter_labels(
                df_peta_all["Tanggal"],
                df_supervisi_all["Tanggal"],
            )
            all_schedule_slots = get_scheduled_slots_for_date(None)
            schedule_date_keys = sorted(
                {
                    str(slot["tanggal"])
                    for slot in all_schedule_slots
                    if slot.get("tanggal") is not None
                },
                reverse=True,
            )
            for date_key in schedule_date_keys:
                if date_key not in tanggal_labels:
                    tanggal_labels[date_key] = _map_date_label(date_key)

            list_tgl_filter = ["Semua Tanggal", *tanggal_labels]
            today_key = (datetime.utcnow() + timedelta(hours=7)).strftime("%Y-%m-%d")
            if "peta_filter_tgl" not in st.session_state:
                st.session_state["peta_filter_tgl"] = (
                    today_key if today_key in tanggal_labels else "Semua Tanggal"
                )
            elif st.session_state["peta_filter_tgl"] not in list_tgl_filter:
                st.session_state["peta_filter_tgl"] = (
                    today_key if today_key in tanggal_labels else "Semua Tanggal"
                )

            pilih_tgl = st.selectbox(
                "Filter Tanggal",
                list_tgl_filter,
                format_func=lambda value: (
                    value
                    if value == "Semua Tanggal"
                    else tanggal_labels[value]
                ),
                key="peta_filter_tgl",
            )

        if pilih_tgl != "Semua Tanggal":
            try:
                scheduled_date = datetime.strptime(pilih_tgl, "%Y-%m-%d").date()
            except ValueError:
                scheduled_date = None
            scheduled_slots = (
                get_scheduled_slots_for_date(scheduled_date)
                if scheduled_date is not None
                else []
            )
        else:
            scheduled_slots = get_scheduled_slots_for_date(None)

        if pilih_team != "Semua Team":
            scheduled_slots = [
                slot
                for slot in scheduled_slots
                if _is_same_team_reference(slot.get("team", ""), pilih_team)
            ]

        df_filtered_map = df_peta_all.copy()
        if pilih_team != "Semua Team":
            df_filtered_map = df_filtered_map[
                df_filtered_map["Promotor"].astype(str) == pilih_team
            ]
        if pilih_spg != "Semua SPG":
            df_filtered_map = df_filtered_map[
                df_filtered_map["Nama_SPG"].astype(str) == pilih_spg
            ]
        if pilih_tgl != "Semua Tanggal":
            df_filtered_map = _filter_map_points_by_date(
                df_filtered_map,
                pilih_tgl,
            )

        if pilih_team != "Semua Team":
            df_supervisi_map = df_supervisi_map[
                df_supervisi_map["Promotor"].astype(str) == pilih_team
            ]
        if pilih_tgl != "Semua Tanggal":
            df_supervisi_map = _filter_map_points_by_date(
                df_supervisi_map,
                pilih_tgl,
            )

        mode_warna_titik = st.selectbox(
            "Warna Titik Kunjungan",
            options=["Per Tanggal", "Per Nama SPG", "Seragam (Oranye)"],
            key="peta_warna_titik",
        )

    else:
        st.info(
            "Belum ada data koordinat GPS yang terekam. Peta tetap menampilkan titik warkop."
        )
        scheduled_slots = get_scheduled_slots_for_date(None)

    district_options = _scheduled_district_names(scheduled_slots)
    all_districts_label = "Semua Kecamatan/Sektor"
    district_filter_options = [all_districts_label, *district_options]
    district_filter_key = "peta_filter_kecamatan_geojson"
    if st.session_state.get(district_filter_key) not in district_filter_options:
        st.session_state[district_filter_key] = all_districts_label
    pilih_kecamatan = st.selectbox(
        "Filter Kecamatan/Sektor",
        district_filter_options,
        key=district_filter_key,
        help="Pilihan kecamatan mengikuti jadwal kunjungan pada tanggal dan Team yang dipilih.",
    )
    selected_schedule_slots = _filter_schedule_slots_by_district(
        scheduled_slots,
        pilih_kecamatan,
    )
    kecamatan_peta_terpilih = _scheduled_district_names(
        selected_schedule_slots
    )
    if pilih_kecamatan != all_districts_label:
        df_filtered_map = _filter_map_points_by_district(
            df_filtered_map,
            pilih_kecamatan,
        )
        df_supervisi_map = _filter_map_points_by_district(
            df_supervisi_map,
            pilih_kecamatan,
        )

    # ============================================================
    # LAYER POLIGON
    # ============================================================
    polygon_kecamatan = tuple(kecamatan_peta_terpilih)
    polygon_signature = tuple(
        (
            name,
            (filepath := _resolve_kecamatan_filepath(name)),
            _file_mtime(filepath) if filepath else 0,
        )
        for name in polygon_kecamatan
    )
    features_gabungan = build_polygon_features(
        polygon_kecamatan,
        polygon_signature,
    )
    if features_gabungan:
        layers_list.append(
            pdk.Layer(
                "GeoJsonLayer",
                id="layer_poligon_kecamatan",
                data={"type": "FeatureCollection", "features": features_gabungan},
                stroked=True,
                filled=True,
                get_fill_color="properties.fill_color",
                get_line_color="properties.line_color",
                get_line_width=3,
                line_width_min_pixels=2,
                pickable=True,
                auto_highlight=True,
            )
        )
    elif kecamatan_peta_terpilih:
        st.warning(
            "⚠️ File GeoJSON untuk kecamatan terpilih tidak ditemukan atau kosong di folder `geojson_by_kecamatan/`."
        )

    # ============================================================
    # LAYER MASTER TITIK WARKOP (tidak dibatasi oleh jadwal team/tanggal)
    # ============================================================
    df_warkop_titik = _lkk_overlay_corrections(_load_warkop_titik_cached(
        WARKOP_GEOJSON_FILE,
        _file_mtime(WARKOP_GEOJSON_FILE),
    ), name_col="Nama").copy()
    df_warkop_search = df_warkop_titik.copy()

    df_warkop_titik = _filter_warkop_map_points(
        df_warkop_titik,
        kecamatan_peta_terpilih,
    )

    if not df_warkop_titik.empty:
        _wk_lat = pd.to_numeric(df_warkop_titik["Latitude"], errors="coerce")
        _wk_lon = pd.to_numeric(df_warkop_titik["Longitude"], errors="coerce")
        df_warkop_titik["Latitude"] = _wk_lat.map(
            lambda v: _normalize_map_coordinate(v, "latitude")
        )
        df_warkop_titik["Longitude"] = _wk_lon.map(
            lambda v: _normalize_map_coordinate(v, "longitude")
        )
        df_warkop_titik = df_warkop_titik.dropna(
            subset=["Latitude", "Longitude"]
        ).copy()

        if not df_warkop_titik.empty:
            _wk_lat_str = df_warkop_titik["Latitude"].map(lambda x: f"{x:.6f}")
            _wk_lon_str = df_warkop_titik["Longitude"].map(lambda x: f"{x:.6f}")
            df_warkop_titik["Koordinat_Str"] = _wk_lat_str + ", " + _wk_lon_str
            df_warkop_titik["Link_Google_Maps"] = (
                "https://www.google.com/maps/search/?api=1&query="
                + _wk_lat_str
                + ","
                + _wk_lon_str
            )
            nama_col = (
                "Nama"
                if "Nama" in df_warkop_titik.columns
                else df_warkop_titik.columns[0]
            )
            sektor_series = (
                df_warkop_titik["Sektor"].fillna("-")
                if "Sektor" in df_warkop_titik.columns
                else "-"
            )
            df_warkop_titik["Label_Titik"] = (
                "Warkop: " + df_warkop_titik[nama_col].fillna("-").astype(str)
            )
            df_warkop_titik["Tooltip_Text"] = (
                "🏪 Warkop / LKK: "
                + df_warkop_titik[nama_col].fillna("-").astype(str)
                + "\n📍 Sektor: "
                + sektor_series.astype(str)
                + "\n🧭 Koordinat: "
                + df_warkop_titik["Koordinat_Str"]
                + "\n💡 Klik titik untuk membuka tombol Google Maps"
            )

    if not df_warkop_titik.empty:
        st.caption(
            f"⚪ Menampilkan {len(df_warkop_titik)} titik Warkop dari master."
        )
    else:
        st.caption(
            "ℹ️ Tidak ada titik warkop yang bisa ditampilkan (cek file Excel / filter kecamatan)."
        )
    if not df_supervisi_map.empty:
        st.caption(
            f"🔵 Menampilkan {len(df_supervisi_map)} titik Supervisi sesuai filter."
        )
    else:
        st.caption(
            "ℹ️ Tidak ada titik Supervisi dengan koordinat pada filter ini."
        )

    # ============================================================
    # LAYER RUTE & TITIK PENJUALAN (hanya jika ada data)
    # ============================================================
    if not df_filtered_map.empty:
        df_filtered_map = df_filtered_map.sort_values(
            by=["Waktu_Dt", "Waktu"], ascending=[True, True], na_position="last"
        ).reset_index(drop=True)

        df_filtered_map["Urutan"] = (
            df_filtered_map.groupby(
                ["Tanggal", "Promotor"], dropna=False, sort=False
            ).cumcount()
            + 1
        )

        df_filtered_map["Jam_Label"] = (
            df_filtered_map["Waktu_Dt"].dt.strftime("%H:%M").fillna("-")
        )
        df_filtered_map["Warkop_Label"] = (
            df_filtered_map["Warkop_LKK"].fillna("-").astype(str)
        )
        df_filtered_map["Indikator_Titik"] = (
            "#"
            + df_filtered_map["Urutan"].astype(str)
            + " ("
            + df_filtered_map["Jam_Label"]
            + ") - "
            + df_filtered_map["Warkop_Label"]
        )
        df_filtered_map["Label_Titik"] = df_filtered_map["Indikator_Titik"]
        _lat_str = df_filtered_map["Latitude"].map(lambda x: f"{x:.6f}")
        _lon_str = df_filtered_map["Longitude"].map(lambda x: f"{x:.6f}")
        df_filtered_map["Koordinat_Str"] = _lat_str + ", " + _lon_str
        df_filtered_map["Link_Google_Maps"] = (
            "https://www.google.com/maps/search/?api=1&query="
            + _lat_str
            + ","
            + _lon_str
        )
        df_filtered_map["Tooltip_Text"] = (
            _build_filtered_sales_tooltip(df_filtered_map)
            + "\n💡 Klik titik untuk membuka tombol Google Maps"
        )
        df_filtered_map["Point_Option_Label"] = (
            "#"
            + df_filtered_map["Urutan"].astype(str)
            + " | "
            + df_filtered_map["Tanggal"].fillna("-").astype(str)
            + " "
            + df_filtered_map["Jam_Label"].astype(str)
            + " | "
            + df_filtered_map["Warkop_LKK"].fillna("-").astype(str)
            + " ("
            + df_filtered_map["Koordinat_Str"].astype(str)
            + ")"
        )

        point_palette_rgba = [
            [234, 88, 12, 235],
            [37, 99, 235, 235],
            [22, 163, 74, 235],
            [147, 51, 234, 235],
            [219, 39, 119, 235],
            [13, 148, 136, 235],
            [202, 138, 4, 235],
            [71, 85, 105, 235],
        ]

        if mode_warna_titik == "Per Tanggal":
            categories = sorted(
                df_filtered_map["Tanggal"].fillna("-").astype(str).unique().tolist()
            )
            cat_to_idx = {
                cat: idx % len(point_palette_rgba) for idx, cat in enumerate(categories)
            }
            df_filtered_map["_color_idx"] = (
                df_filtered_map["Tanggal"].fillna("-").astype(str).map(cat_to_idx)
            )
            df_filtered_map["Titik_Color"] = df_filtered_map["_color_idx"].apply(
                lambda i: point_palette_rgba[i]
            )
        elif mode_warna_titik == "Per Nama SPG":
            categories = sorted(
                df_filtered_map["Nama_SPG"].fillna("-").astype(str).unique().tolist()
            )
            cat_to_idx = {
                cat: idx % len(point_palette_rgba) for idx, cat in enumerate(categories)
            }
            df_filtered_map["_color_idx"] = (
                df_filtered_map["Nama_SPG"].fillna("-").astype(str).map(cat_to_idx)
            )
            df_filtered_map["Titik_Color"] = df_filtered_map["_color_idx"].apply(
                lambda i: point_palette_rgba[i]
            )
        else:
            df_filtered_map["_color_idx"] = 0
            df_filtered_map["Titik_Color"] = [point_palette_rgba[0]] * len(
                df_filtered_map
            )

        map_point_records = _build_pydeck_point_records(df_filtered_map)
        center_lat = float(df_filtered_map["Latitude"].mean())
        center_lon = float(df_filtered_map["Longitude"].mean())

        route_records = _build_team_route_records(df_filtered_map)
        if route_records:
            layers_list.append(
                pdk.Layer(
                    "PathLayer",
                    id="layer_rute_spg",
                    data=route_records,
                    get_path="path",
                    get_color="Rute_Color",
                    get_width=3,
                    width_units="pixels",
                    width_min_pixels=2,
                    width_max_pixels=4,
                    pickable=True,
                )
            )

        layers_list.append(
            pdk.Layer(
                "ScatterplotLayer",
                id="layer_titik_spg",
                data=map_point_records,
                get_position=["Longitude", "Latitude"],
                get_fill_color="Titik_Color",
                get_line_color=[255, 255, 255, 240],
                line_width_min_pixels=2,
                get_radius=25,
                radius_min_pixels=6,
                radius_max_pixels=12,
                pickable=True,
                auto_highlight=True,
            )
        )

        # Layer warkop putih diletakkan paling akhir
        if not df_warkop_titik.empty:
            layers_list.append(
                pdk.Layer(
                    "ScatterplotLayer",
                    id="layer_titik_warkop",
                    data=df_warkop_titik.to_dict(orient="records"),
                    get_position=["Longitude", "Latitude"],
                    get_fill_color=[255, 255, 255, 255],
                    get_line_color=[15, 23, 42, 255],
                    stroked=True,
                    filled=True,
                    line_width_min_pixels=2,
                    get_radius=45,
                    radius_min_pixels=7,
                    radius_max_pixels=16,
                    pickable=True,
                    auto_highlight=True,
                )
            )

        view_state = pdk.ViewState(
            latitude=center_lat, longitude=center_lon, zoom=12, pitch=30
        )

    elif not df_warkop_titik.empty:
        center_lat = float(df_warkop_titik["Latitude"].mean())
        center_lon = float(df_warkop_titik["Longitude"].mean())
        view_state = pdk.ViewState(
            latitude=center_lat, longitude=center_lon, zoom=11, pitch=0
        )
        st.info(
            "Belum ada data kunjungan SPG pada filter ini. Peta menampilkan titik Warkop dan Supervisi."
        )

        layers_list.append(
            pdk.Layer(
                "ScatterplotLayer",
                id="layer_titik_warkop",
                data=df_warkop_titik.to_dict(orient="records"),
                get_position=["Longitude", "Latitude"],
                get_fill_color=[255, 255, 255, 255],
                get_line_color=[15, 23, 42, 255],
                stroked=True,
                filled=True,
                line_width_min_pixels=2,
                get_radius=45,
                radius_min_pixels=4,
                radius_max_pixels=16,
                pickable=True,
                auto_highlight=True,
            )
        )

    if not df_supervisi_map.empty:
        layers_list.append(
            pdk.Layer(
                "ScatterplotLayer",
                id="layer_titik_supervisi",
                data=df_supervisi_map.to_dict(orient="records"),
                get_position=["Longitude", "Latitude"],
                get_fill_color=[6, 182, 212, 255],
                get_line_color=[15, 23, 42, 255],
                stroked=True,
                filled=True,
                line_width_min_pixels=2,
                get_radius=38,
                radius_min_pixels=8,
                radius_max_pixels=16,
                pickable=True,
                auto_highlight=True,
            )
        )
        if view_state is None:
            view_state = pdk.ViewState(
                latitude=float(df_supervisi_map["Latitude"].mean()),
                longitude=float(df_supervisi_map["Longitude"].mean()),
                zoom=12,
                pitch=0,
            )

    # ============================================================
    # RENDER PETA — MODE: KUNJUNGAN / WARKOP / SUPERVISI / GABUNGAN
    # ============================================================
    clicked_warkop_info = None

    if layers_list and (view_state is not None or features_gabungan):
        mode_tampilan = st.radio(
            "Tampilan peta",
            options=[
                "Gabungan",
                "Kunjungan SPG",
                "Titik Warkop",
                "Titik Supervisi",
            ],
            index=0,
            horizontal=True,
            key="peta_mode_tampilan",
        )
        st.caption(
            "🔹 Titik Supervisi berwarna cyan • Titik kunjungan SPG mengikuti palet warna • "
            "Titik master Warkop berwarna kuning."
        )

        deck_tooltip = {
            "text": "{Tooltip_Text}",
            "style": {
                "backgroundColor": "#0F172A",
                "color": "white",
                "whiteSpace": "pre-line",
                "maxWidth": "340px",
                "lineHeight": "1.45",
                "padding": "10px 12px",
            },
        }

        deck_layers = _map_layers_for_mode(layers_list, mode_tampilan)

        if deck_layers:
            if mode_tampilan == "Kunjungan SPG":
                view_dataframes = [df_filtered_map]
                pitch = 30
            elif mode_tampilan == "Titik Warkop":
                view_dataframes = [df_warkop_titik]
                pitch = 0
            elif mode_tampilan == "Titik Supervisi":
                view_dataframes = [df_supervisi_map]
                pitch = 0
            else:
                view_dataframes = [
                    df_filtered_map,
                    df_warkop_titik,
                    df_supervisi_map,
                ]
                pitch = 20

            map_view = _calculate_map_view(view_dataframes, features_gabungan)
            if map_view is not None:
                center_lat, center_lon, zoom = map_view
                view_state = pdk.ViewState(
                    latitude=center_lat,
                    longitude=center_lon,
                    zoom=zoom,
                    pitch=pitch,
                )

            selected_master = st.session_state.get("quick_master_point")
            if isinstance(selected_master, dict):
                selected_layer = pdk.Layer(
                    "ScatterplotLayer", id="layer_quick_master_yellow",
                    data=[selected_master],
                    get_position=["Longitude", "Latitude"],
                    get_fill_color=[255, 215, 0, 255],
                    get_line_color=[90, 65, 0, 255],
                    stroked=True, line_width_min_pixels=3,
                    get_radius=85, radius_min_pixels=12,
                    radius_max_pixels=22, pickable=True,
                )
                deck_layers = list(deck_layers) + [selected_layer]
                view_state = pdk.ViewState(
                    latitude=selected_master["Latitude"],
                    longitude=selected_master["Longitude"], zoom=15, pitch=0,
                )

            deck_map = pdk.Deck(
                layers=deck_layers,
                map_style="road",
                initial_view_state=view_state,
                tooltip=deck_tooltip,
            )
            chart_event = st.pydeck_chart(
                deck_map,
                on_select="rerun",
                selection_mode="single-object",
                key="admin_peta_interaktif",
            )

            clicked_spg_obj = None
            clicked_warkop_obj = None
            clicked_supervisi_obj = None
            if chart_event and getattr(chart_event, "selection", None):
                objects_dict = chart_event.selection.get("objects", {})
                if isinstance(objects_dict, dict):
                    for obj in objects_dict.get("layer_titik_spg") or []:
                        if isinstance(obj, dict):
                            clicked_spg_obj = obj
                            break
                    if clicked_spg_obj is None:
                        for obj in objects_dict.get("layer_titik_warkop") or []:
                            if isinstance(obj, dict):
                                clicked_warkop_obj = obj
                                break
                    if clicked_spg_obj is None and clicked_warkop_obj is None:
                        for obj in objects_dict.get("layer_titik_supervisi") or []:
                            if isinstance(obj, dict):
                                clicked_supervisi_obj = obj
                                break

            if isinstance(clicked_spg_obj, dict) and not df_filtered_map.empty:
                lat_val = _normalize_map_coordinate(
                    clicked_spg_obj.get("Latitude"), "latitude"
                )
                lon_val = _normalize_map_coordinate(
                    clicked_spg_obj.get("Longitude"), "longitude"
                )
                gmaps_url = str(clicked_spg_obj.get("Link_Google_Maps") or "").strip()
                if gmaps_url.casefold() in {"", "nan", "none"}:
                    gmaps_url = ""
                if not gmaps_url and math.isfinite(lat_val) and math.isfinite(lon_val):
                    gmaps_url = (
                        f"https://www.google.com/maps/search/?api=1&query="
                        f"{lat_val:.6f},{lon_val:.6f}"
                    )

                judul_titik = (
                    str(clicked_spg_obj.get("Point_Option_Label") or "").strip()
                    or str(clicked_spg_obj.get("Indikator_Titik") or "").strip()
                    or "Titik Kunjungan SPG"
                )
                option_labels = df_filtered_map["Point_Option_Label"].tolist()
                matched_label = None
                if judul_titik in option_labels:
                    matched_label = judul_titik
                elif gmaps_url:
                    matched_rows = df_filtered_map[
                        df_filtered_map["Link_Google_Maps"].astype(str).str.strip()
                        == gmaps_url
                    ]
                    if not matched_rows.empty:
                        matched_label = str(matched_rows.iloc[0]["Point_Option_Label"])

                if (
                    matched_label
                    and st.session_state.get("peta_pilih_titik_gmap") != matched_label
                ):
                    st.session_state["peta_pilih_titik_gmap"] = matched_label
                    st.rerun()

            elif isinstance(clicked_warkop_obj, dict):
                lat_val = _normalize_map_coordinate(
                    clicked_warkop_obj.get("Latitude"), "latitude"
                )
                lon_val = _normalize_map_coordinate(
                    clicked_warkop_obj.get("Longitude"), "longitude"
                )
                gmaps_url = str(clicked_warkop_obj.get("Link_Google_Maps") or "").strip()
                if gmaps_url.casefold() in {"", "nan", "none"}:
                    gmaps_url = ""
                if not gmaps_url and math.isfinite(lat_val) and math.isfinite(lon_val):
                    gmaps_url = (
                        f"https://www.google.com/maps/search/?api=1&query="
                        f"{lat_val:.6f},{lon_val:.6f}"
                    )
                judul_titik = (
                    str(clicked_warkop_obj.get("Label_Titik") or "").strip()
                    or str(clicked_warkop_obj.get("Nama") or "").strip()
                    or "Titik Warkop"
                )
                koordinat_titik = (
                    str(clicked_warkop_obj.get("Koordinat_Str") or "").strip()
                    or (
                        f"{lat_val:.6f}, {lon_val:.6f}"
                        if math.isfinite(lat_val) and math.isfinite(lon_val)
                        else "-"
                    )
                )
                if gmaps_url:
                    clicked_warkop_info = (judul_titik, koordinat_titik, gmaps_url)
            elif isinstance(clicked_supervisi_obj, dict):
                lat_val = _normalize_map_coordinate(
                    clicked_supervisi_obj.get("Latitude"), "latitude"
                )
                lon_val = _normalize_map_coordinate(
                    clicked_supervisi_obj.get("Longitude"), "longitude"
                )
                gmaps_url = str(
                    clicked_supervisi_obj.get("Link_Google_Maps") or ""
                ).strip()
                if gmaps_url.casefold() in {"", "nan", "none"}:
                    gmaps_url = ""
                if not gmaps_url and math.isfinite(lat_val) and math.isfinite(lon_val):
                    gmaps_url = (
                        f"https://www.google.com/maps/search/?api=1&query="
                        f"{lat_val:.6f},{lon_val:.6f}"
                    )
                supervisor_name = str(
                    clicked_supervisi_obj.get("Nama_Supervisi") or "-"
                ).strip()
                warkop_name = str(
                    clicked_supervisi_obj.get("Warkop_LKK") or "-"
                ).strip()
                koordinat_titik = str(
                    clicked_supervisi_obj.get("Koordinat_Str") or "-"
                ).strip()
                if gmaps_url:
                    clicked_warkop_info = (
                        f"Supervisi {supervisor_name} • {warkop_name}",
                        koordinat_titik,
                        gmaps_url,
                    )
        else:
            st.info("Tidak ada layer untuk mode tampilan ini.")
    else:
        st.warning("Tidak ada layer yang bisa ditampilkan pada peta.")

    # ============================================================
    # MENU PILIHAN TITIK SPG, LINK GOOGLE MAPS & TABEL URUTAN
    # ============================================================
    if not df_filtered_map.empty:
        st.markdown("#### 🔗 Buka Titik di Google Maps")
        option_labels = df_filtered_map["Point_Option_Label"].tolist()
        option_map = dict(
            zip(
                df_filtered_map["Point_Option_Label"],
                df_filtered_map["Link_Google_Maps"],
            )
        )

        if st.session_state.get("peta_pilih_titik_gmap") not in option_map:
            st.session_state["peta_pilih_titik_gmap"] = option_labels[0]

        col_pick_gmap, col_btn_gmap = st.columns([0.65, 0.35])
        with col_pick_gmap:
            selected_point_label = st.selectbox(
                "Pilih titik kunjungan SPG",
                options=option_labels,
                key="peta_pilih_titik_gmap",
            )

        selected_rows = df_filtered_map[
            df_filtered_map["Point_Option_Label"] == selected_point_label
        ]
        selected_info = selected_rows.iloc[0] if not selected_rows.empty else None

        active_gmaps_url = str(option_map.get(selected_point_label) or "").strip()
        if not active_gmaps_url and selected_info is not None:
            lat_sel = _normalize_map_coordinate(
                selected_info.get("Latitude"), "latitude"
            )
            lon_sel = _normalize_map_coordinate(
                selected_info.get("Longitude"), "longitude"
            )
            if math.isfinite(lat_sel) and math.isfinite(lon_sel):
                active_gmaps_url = (
                    f"https://www.google.com/maps/search/?api=1&query="
                    f"{lat_sel:.6f},{lon_sel:.6f}"
                )

        with col_btn_gmap:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            if active_gmaps_url:
                st.link_button(
                    "📍 Buka Google Maps",
                    url=active_gmaps_url,
                    width="stretch",
                )


        selected_mask = df_filtered_map["Point_Option_Label"] == selected_point_label
        df_table_source = pd.concat(
            [
                df_filtered_map.loc[selected_mask],
                df_filtered_map.loc[~selected_mask],
            ],
            ignore_index=True,
        )

        df_urutan_view = df_table_source[
            [
                "Urutan",
                "Tanggal",
                "Jam_Label",
                "Promotor",
                "Nama_SPG",
                "Kota_Kab",
                "Kecamatan",
                "Warkop_LKK",
                "Brand_Rokok",
                "Jumlah_Bungkus",
                "Koordinat_Str",
                "Link_Google_Maps",
            ]
        ].rename(columns={"Jam_Label": "Jam", "Koordinat_Str": "Koordinat"})
        render_toggleable_dataframe(
            format_sales_table(df_urutan_view),
            state_key="view_tbl_map_urutan_kunjungan",
            title="Tabel Urutan Kunjungan & Koordinat",
            width="stretch",
            hide_index=True,
            column_config={
                "Link_Google_Maps": st.column_config.LinkColumn(
                    "Google Maps",
                    display_text="Buka Maps 📍",
                )
            },
        )

    if clicked_warkop_info is not None:
        w_judul, w_coord, w_url = clicked_warkop_info
        col_w_info, col_w_btn = st.columns([0.68, 0.32])
        with col_w_info:
            st.info(
                f"🏪 **Titik Warkop Dipilih:** {escape(w_judul)} (`{w_coord}`)"
            )
        with col_w_btn:
            st.link_button(
                "🗺️ Buka di Google Maps",
                url=w_url,
                width="stretch",
            )

    st.markdown("---")
    with st.container(border=True):
        st.markdown("### 🔎 Quick Search Warkop / LKK")
        st.caption("Ketik minimal 3 huruf untuk mencari dari master Warkop/LKK. Pilih hasil untuk melihat titik kuning pada peta.")
        query = st.text_input("Nama Warkop / LKK", key="peta_quick_search_warkop", placeholder="Minimal 3 huruf...").strip()
        if len(query) < 3:
            if st.session_state.pop("quick_master_point", None) is not None:
                st.rerun()
            st.info("Ketik minimal 3 huruf untuk melihat hasil.")
        else:
            master = load_master_lokasi_excel()
            matches = master[master["Nama Warkop / LKK"].str.contains(query, case=False, regex=False, na=False)].copy() if not master.empty else pd.DataFrame()
            if matches.empty:
                st.warning("Nama Warkop/LKK tidak ditemukan pada master.")
            else:
                matches = matches.head(100).reset_index(drop=True)
                labels = [f"{r['Nama Warkop / LKK']} | {r['Kecamatan']} | {r['Kota']} | #{i+1}" for i, r in matches.iterrows()]
                chosen = st.selectbox("Pilih Warkop/LKK", range(len(labels)), format_func=lambda i: labels[i], key="quick_search_master_choice")
                selected = matches.iloc[chosen]
                name = str(selected["Nama Warkop / LKK"]).strip()
                district = str(selected["Kecamatan"]).strip()
                geo_matches = df_warkop_search[
                    (df_warkop_search["Nama"].astype(str).str.strip().str.casefold() == name.casefold()) &
                    (df_warkop_search["Sektor"].astype(str).str.strip().str.casefold() == district.casefold())
                ] if not df_warkop_search.empty else pd.DataFrame()
                if len(geo_matches) != 1:
                    st.warning("Koordinat master tidak ditemukan atau ada beberapa titik dengan nama dan kecamatan yang sama. Periksa master.")
                else:
                    point = geo_matches.iloc[0]
                    lat = _normalize_map_coordinate(point.get("Latitude"), "latitude")
                    lon = _normalize_map_coordinate(point.get("Longitude"), "longitude")
                    if math.isfinite(lat) and math.isfinite(lon):
                        selected_point = {"Latitude": lat, "Longitude": lon, "Nama": name,
                                          "Sektor": district, "Tooltip_Text": f"🟡 Warkop/LKK: {name}"}
                        if st.session_state.get("quick_master_point") != selected_point:
                            st.session_state["quick_master_point"] = selected_point
                            st.rerun()
                        st.success(f"🟡 Titik {name} ditandai kuning pada peta utama di atas.")
                    else:
                        st.warning("Koordinat master belum valid.")


    with st.expander("⚠️ Daftar Anomali GPS (>100 meter)", expanded=False):
        st.caption("Pemeriksaan read-only. Jarak dihitung ke titik master yang cocok secara unik berdasarkan nama dan kecamatan. Tidak otomatis mengubah nilai SPG.")
        anomalies = _gps_anomaly_table(df_filtered_map, df_supervisi_map, df_warkop_search)
        if anomalies.empty:
            st.info("Tidak ada anomali terverifikasi dari pasangan data yang dapat dicocokkan. Data yang tidak cocok dengan master belum dinilai.")
        else:
            st.caption("Pilih Warkop/LKK untuk otomatis memilih seluruh catatan anomali terkait.")
            names = sorted(set(anomalies[["Warkop/LKK", "Kecamatan"]].drop_duplicates().itertuples(index=False, name=None)))
            options = [None] + names
            selected_warkop = st.selectbox(
                "Pilih Warkop/LKK anomali", options,
                format_func=lambda pair: "Semua Warkop/LKK (pilih manual)" if pair is None else f"{pair[0]} | {pair[1]}",
                key="gps_anomaly_warkop_choice")
            filtered_anomalies = anomalies.copy()
            if selected_warkop is not None:
                filtered_anomalies = anomalies[
                    (anomalies["Warkop/LKK"] == selected_warkop[0]) &
                    (anomalies["Kecamatan"] == selected_warkop[1])].copy()
                st.success(f"{len(filtered_anomalies)} catatan anomali terpilih otomatis.")
            view = filtered_anomalies.reset_index(drop=True).copy()
            view.insert(0, "Pilih", selected_warkop is not None)
            edited = st.data_editor(view, key="gps_anomaly_selection", hide_index=True,
                                    width="stretch", num_rows="fixed",
                                    disabled=[c for c in view.columns if c != "Pilih"],
                                    column_config={"Pilih": st.column_config.CheckboxColumn("Pilih", default=False)})
            st.download_button("Unduh daftar anomali CSV", anomalies.to_csv(index=False).encode("utf-8-sig"),
                               "anomali_gps.csv", "text/csv")
            selected = edited[edited["Pilih"].fillna(False)]
            if selected.empty:
                st.info("Centang satu atau beberapa baris untuk menampilkan peta anomali.")
            else:
                show_master = st.checkbox("🟡 Titik Warkop/LKK seharusnya", value=True, key="gps_show_master")
                show_spg = st.checkbox("🔵 Titik SPG saat transaksi", value=True, key="gps_show_spg")
                show_supervisor = st.checkbox("🟠 Titik Supervisi saat check-in", value=True, key="gps_show_supervisor")
                selected_keys = {(str(r["Warkop/LKK"]).strip().casefold(),
                                  str(r["Kecamatan"]).strip().casefold(), _map_date_key(r["Tanggal"]))
                                 for _, r in selected.iterrows()}
                records = []
                st.caption("Peta menampilkan semua titik SPG dan Supervisi pada Warkop dan tanggal terpilih, termasuk titik normal (≤100 m), selama koordinat tersedia.")
                def add_records(frame, source, name_field, district_field, color):
                    if frame.empty:
                        return
                    for _, r in frame.iterrows():
                        key = (str(r.get(name_field, "")).strip().casefold(),
                               str(r.get(district_field, "")).strip().casefold(), _map_date_key(r.get("Tanggal", "")))
                        if key not in selected_keys:
                            continue
                        lat = _normalize_map_coordinate(r.get("Latitude"), "latitude")
                        lon = _normalize_map_coordinate(r.get("Longitude"), "longitude")
                        if math.isfinite(lat) and math.isfinite(lon):
                            records.append({"Latitude": lat, "Longitude": lon, "Warna": color,
                                            "Label": f"{source}: {r.get(name_field, '')}"})
                if show_spg:
                    add_records(df_filtered_map, "SPG", "Warkop_LKK", "Kecamatan", [36, 116, 219, 235])
                if show_supervisor:
                    add_records(df_supervisi_map, "Supervisi", "Warkop_LKK", "Kecamatan", [245, 134, 52, 235])
                if show_master and not df_warkop_search.empty:
                    for name, district, _ in selected_keys:
                        candidates = df_warkop_search[
                            (df_warkop_search["Nama"].astype(str).str.strip().str.casefold() == name) &
                            (df_warkop_search["Sektor"].astype(str).str.strip().str.casefold() == district)]
                        if len(candidates) != 1:
                            continue
                        r = candidates.iloc[0]
                        lat = _normalize_map_coordinate(r.get("Latitude"), "latitude")
                        lon = _normalize_map_coordinate(r.get("Longitude"), "longitude")
                        if math.isfinite(lat) and math.isfinite(lon):
                            records.append({"Latitude": lat, "Longitude": lon, "Warna": [255, 215, 0, 255],
                                            "Label": f"Master Warkop/LKK: {r.get('Nama', '')}"})
                if records:
                    map_df = pd.DataFrame(records)
                    st.pydeck_chart(pdk.Deck(
                        map_style="road",
                        initial_view_state=pdk.ViewState(latitude=float(map_df["Latitude"].mean()),
                                                         longitude=float(map_df["Longitude"].mean()), zoom=12),
                        layers=[pdk.Layer("ScatterplotLayer", data=records,
                                          get_position=["Longitude", "Latitude"],
                                          get_fill_color="Warna", get_line_color=[20, 30, 50, 255],
                                          stroked=True, line_width_min_pixels=2,
                                          get_radius=4, radius_units="pixels", radius_min_pixels=3,
                                          radius_max_pixels=5, pickable=True)],
                        tooltip={"text": "{Label}"}), use_container_width=True)
                else:
                    st.warning("Tidak ada koordinat valid untuk kombinasi titik yang dicentang.")

    st.markdown("---")
    if st.button("⬅️ Kembali ke Dashboard"):
        st.session_state["admin_view"] = "Dashboard"
        st.rerun()
    st.stop()
    # ============================================================
    # RENDER PETA — MODE: KUNJUNGAN / WARKOP / GABUNGAN
    # ============================================================
    if layers_list and (view_state is not None or features_gabungan):
        mode_tampilan = st.radio(
            "Tampilan peta",
            options=["Gabungan", "Kunjungan SPG", "Titik Warkop"],
            index=0,
            horizontal=True,
            key="peta_mode_tampilan",
        )

        def _layer_punya_field(layer, field):
            data = getattr(layer, "data", None)
            return (
                isinstance(layer, pdk.Layer)
                and isinstance(data, list)
                and data
                and isinstance(data[0], dict)
                and field in data[0]
            )

        layers_poligon = [
            lyr
            for lyr in layers_list
            if isinstance(getattr(lyr, "data", None), dict)
            and getattr(lyr, "data", {}).get("type") == "FeatureCollection"
        ]
        layers_kunjungan = layers_poligon + [
            lyr for lyr in layers_list if _layer_punya_field(lyr, "Urutan")
        ]
        layers_warkop = layers_poligon + [
            lyr for lyr in layers_list if _layer_punya_field(lyr, "Nama")
        ]
        layers_gabungan = layers_list

        deck_tooltip = {
            "text": "{Tooltip_Text}",
            "style": {
                "backgroundColor": "#0F172A",
                "color": "white",
                "whiteSpace": "pre-line",
                "maxWidth": "340px",
                "lineHeight": "1.45",
                "padding": "10px 12px",
            },
        }

        if mode_tampilan == "Kunjungan SPG":
            deck_layers = layers_kunjungan
        elif mode_tampilan == "Titik Warkop":
            deck_layers = layers_warkop
        else:
            deck_layers = layers_gabungan

        if deck_layers:
            if mode_tampilan == "Kunjungan SPG":
                view_dataframes = [df_filtered_map]
                pitch = 30
            elif mode_tampilan == "Titik Warkop":
                view_dataframes = [df_warkop_titik]
                pitch = 0
            else:
                view_dataframes = [df_filtered_map, df_warkop_titik]
                pitch = 20

            map_view = _calculate_map_view(view_dataframes, features_gabungan)
            if map_view is not None:
                center_lat, center_lon, zoom = map_view
                view_state = pdk.ViewState(
                    latitude=center_lat,
                    longitude=center_lon,
                    zoom=zoom,
                    pitch=pitch,
                )

            deck_map = pdk.Deck(
                layers=deck_layers,
                initial_view_state=view_state,
                tooltip=deck_tooltip,
            )
            chart_event = st.pydeck_chart(
                deck_map,
                on_select="rerun",
                selection_mode="single-object",
                key="admin_peta_interaktif",
            )
            st.write("DEBUG chart_event:", getattr(chart_event, "selection", None))

            clicked_spg_obj = None
            clicked_warkop_obj = None
            if chart_event and getattr(chart_event, "selection", None):
                objects_dict = chart_event.selection.get("objects", {})
                if isinstance(objects_dict, dict):
                    for obj in objects_dict.get("layer_titik_spg") or []:
                        if isinstance(obj, dict):
                            clicked_spg_obj = obj
                            break
                    if clicked_spg_obj is None:
                        for obj in objects_dict.get("layer_titik_warkop") or []:
                            if isinstance(obj, dict):
                                clicked_warkop_obj = obj
                                break

            if isinstance(clicked_spg_obj, dict):
                lat_val = _normalize_map_coordinate(
                    clicked_spg_obj.get("Latitude"), "latitude"
                )
                lon_val = _normalize_map_coordinate(
                    clicked_spg_obj.get("Longitude"), "longitude"
                )
                gmaps_url = str(clicked_spg_obj.get("Link_Google_Maps") or "").strip()
                if gmaps_url.casefold() in {"", "nan", "none"}:
                    gmaps_url = ""
                if not gmaps_url and math.isfinite(lat_val) and math.isfinite(lon_val):
                    gmaps_url = (
                        f"https://www.google.com/maps/search/?api=1&query="
                        f"{lat_val:.6f},{lon_val:.6f}"
                    )

                judul_titik = (
                    str(clicked_spg_obj.get("Point_Option_Label") or "").strip()
                    or str(clicked_spg_obj.get("Indikator_Titik") or "").strip()
                    or "Titik Kunjungan SPG"
                )
                koordinat_titik = (
                    str(clicked_spg_obj.get("Koordinat_Str") or "").strip()
                    or (
                        f"{lat_val:.6f}, {lon_val:.6f}"
                        if math.isfinite(lat_val) and math.isfinite(lon_val)
                        else "-"
                    )
                )

                if gmaps_url:
                    col_sel_info, col_sel_btn = st.columns([0.68, 0.32])
                    with col_sel_info:
                        st.success(
                            f"📍 **Titik Kunjungan SPG Dipilih:** {escape(judul_titik)} (`{koordinat_titik}`)"
                        )
                    with col_sel_btn:
                        st.link_button(
                            "🗺️ Buka di Google Maps",
                            url=gmaps_url,
                            width="stretch",
                        )

                # Sinkronkan pilihan dropdown & tabel ke titik SPG yang diklik
                if "df_filtered_map" in locals() and not df_filtered_map.empty:
                    option_labels = df_filtered_map["Point_Option_Label"].tolist()
                    matched_label = None
                    if judul_titik in option_labels:
                        matched_label = judul_titik
                    elif gmaps_url:
                        matched_rows = df_filtered_map[
                            df_filtered_map["Link_Google_Maps"].astype(str).str.strip()
                            == gmaps_url
                        ]
                        if not matched_rows.empty:
                            matched_label = str(
                                matched_rows.iloc[0]["Point_Option_Label"]
                            )
                    if (
                        matched_label
                        and st.session_state.get("peta_pilih_titik_gmap") != matched_label
                    ):
                        st.session_state["peta_pilih_titik_gmap"] = matched_label


            elif isinstance(clicked_warkop_obj, dict):
                lat_val = _normalize_map_coordinate(
                    clicked_warkop_obj.get("Latitude"), "latitude"
                )
                lon_val = _normalize_map_coordinate(
                    clicked_warkop_obj.get("Longitude"), "longitude"
                )
                gmaps_url = str(clicked_warkop_obj.get("Link_Google_Maps") or "").strip()
                if gmaps_url.casefold() in {"", "nan", "none"}:
                    gmaps_url = ""
                if not gmaps_url and math.isfinite(lat_val) and math.isfinite(lon_val):
                    gmaps_url = (
                        f"https://www.google.com/maps/search/?api=1&query="
                        f"{lat_val:.6f},{lon_val:.6f}"
                    )
                judul_titik = (
                    str(clicked_warkop_obj.get("Label_Titik") or "").strip()
                    or str(clicked_warkop_obj.get("Nama") or "").strip()
                    or "Titik Warkop"
                )
                koordinat_titik = (
                    str(clicked_warkop_obj.get("Koordinat_Str") or "").strip()
                    or (
                        f"{lat_val:.6f}, {lon_val:.6f}"
                        if math.isfinite(lat_val) and math.isfinite(lon_val)
                        else "-"
                    )
                )
                if gmaps_url:
                    col_sel_info, col_sel_btn = st.columns([0.68, 0.32])
                    with col_sel_info:
                        st.info(
                            f"🏪 **Titik Warkop Dipilih:** {escape(judul_titik)} (`{koordinat_titik}`)"
                        )
                    with col_sel_btn:
                        st.link_button(
                            "🗺️ Buka di Google Maps",
                            url=gmaps_url,
                            width="stretch",
                        )
            else:
                st.caption(
                    "💡 Arahkan kursor (*hover*) untuk melihat detail, lalu **klik titik SPG di peta** "
                    "untuk memunculkan link **Google Maps**."
                )                        

        else:
            st.info("Tidak ada layer untuk mode tampilan ini.")
    else:
        st.warning("Tidak ada layer yang bisa ditampilkan pada peta.")

    st.markdown("---")
    if st.button("⬅️ Kembali ke Dashboard"):
        st.session_state["admin_view"] = "Dashboard"
        st.rerun()
    st.stop()
