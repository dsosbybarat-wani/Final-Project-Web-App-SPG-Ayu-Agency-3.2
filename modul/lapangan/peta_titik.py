

def _lkk_points_map(points, user_pos, key):
    """Peta terang pydeck; kembalikan titik yang diketuk (atau None)."""
    import pydeck as pdk
    rgb = {"WAJIB": [220, 60, 50], "BARU": [245, 158, 11], "PENGAJUAN LAIN": [147, 51, 234]}
    data = [{**p, "color": rgb.get(p["status"], [40, 110, 230])} for p in points]
    layers = [pdk.Layer("ScatterplotLayer", data, id="lkk_titik", get_position="[lon, lat]",
                        get_fill_color="color", get_radius=20, radius_min_pixels=9, radius_max_pixels=12,
                        stroked=True, get_line_color=[255, 255, 255], line_width_min_pixels=2, pickable=True)]
    if user_pos:
        layers.append(pdk.Layer("ScatterplotLayer", [{"lat": user_pos[0], "lon": user_pos[1]}], id="posisi_saya",
                                get_position="[lon, lat]", get_fill_color=[20, 160, 70],
                                get_radius=15, radius_min_pixels=6, radius_max_pixels=8))
    lats, lons = [p["lat"] for p in data], [p["lon"] for p in data]
    span = max(max(lats) - min(lats), max(lons) - min(lons))
    zoom = 15 if span < 0.008 else 14 if span < 0.016 else 13 if span < 0.035 else 12 if span < 0.07 else 11
    event = st.pydeck_chart(
        pdk.Deck(layers=layers, map_style="light", tooltip={"text": "[{status}] {nama}"},
                 initial_view_state=pdk.ViewState(latitude=(max(lats) + min(lats)) / 2,
                                                  longitude=(max(lons) + min(lons)) / 2, zoom=zoom)),
        on_select="rerun", selection_mode="single-object", key=key, height=360)
    selection = getattr(event, "selection", None) or {}
    picked = (selection.get("objects") or {}).get("lkk_titik") or []
    return picked[0] if picked else None


@st.fragment
def render_lkk_scheduled_map(kota, kecamatan, df_master, status_map, user_lat, user_lon):
    """Peta semua Warkop/LKK di kecamatan terpilih; tersembunyi sampai tombol peta ditekan."""
    import math

    def toggle():
        st.session_state["lkk_map_show"] = not st.session_state.get("lkk_map_show", False)

    show = st.session_state.get("lkk_map_show", False)
    # on_click di dalam fragment: hanya bagian peta yang dimuat ulang.
    aksi = "Sembunyikan" if show else "Lihat"
    st.button(f"🗺️ {aksi} Semua Titik LKK/Warkop di Kecamatan {kecamatan}", key="lkk_map_toggle",
              type="primary" if show else "secondary", on_click=toggle, width="stretch")
    if not show or df_master.empty:
        return

    district = _normalize_district_key(kecamatan)
    area = df_master[df_master["Kecamatan"].astype(str).map(_normalize_district_key) == district]
    city = str(kota or "").strip().casefold()
    area = area[area["Kota"].astype(str).str.strip().str.casefold() == city]
    area_names = area["Nama Warkop / LKK"].astype(str).str.strip().str.casefold()

    names = area["Nama Warkop / LKK"].dropna().astype(str).str.strip()
    names = names[(names != "") & ~names.str.casefold().duplicated()]

    points, missing = [], []
    for name in names:
        rows = area[area_names == str(name).strip().casefold()]
        lat = lon = float("nan")
        if len(rows) == 1:
            lat = _normalize_map_coordinate(rows.iloc[0]["Latitude"], "latitude")
            lon = _normalize_map_coordinate(rows.iloc[0]["Longitude"], "longitude")
        if not (math.isfinite(lat) and math.isfinite(lon)) or (lat, lon) == (0.0, 0.0):
            missing.append(str(name))
            continue
        status = get_warkop_visit_status(kota, kecamatan, name, status_map)
        wajib = status == VISIT_STATUS_WAJIB
        points.append({"nama": str(name), "status": "WAJIB" if wajib else "OPSI", "lat": lat, "lon": lon})

    if not points:
        st.info("Tidak ada titik dengan koordinat valid di kecamatan ini.")
        return

    me = [user_lat, user_lon] if user_lat is not None and user_lon is not None else None
    st.caption(f"🔴 Wajib · 🔵 Opsi · 🟢 Posisi Anda. {len(points)} titik.")
    point = _lkk_points_map(points, me, f"lkk_map_{district}")
    if point:
        st.markdown(f"**📍 [{point['status']}] {point['nama']}**")
        target = f"{float(point['lat']):.6f},{float(point['lon']):.6f}"
        left, right = st.columns(2)
        left.link_button("📍 Lihat Lokasi", "https://www.google.com/maps/search/?api=1&query=" + target,
                         use_container_width=True)
        right.link_button("🧭 Petunjuk Arah", "https://www.google.com/maps/dir/?api=1&destination=" + target
                          + "&travelmode=driving", use_container_width=True)
    else:
        st.caption("Ketuk titik untuk navigasi.")
    if missing:
        st.caption("Tanpa titik (koordinat kosong/ganda): " + ", ".join(missing))
