
# ====================================================
# ADMIN: PENGATURAN GEOTAG DAN GEOFENCING
# ====================================================
# Source: admin geotag settings
def render_admin_geotag():
    st.markdown("## 📍 Pengaturan Geotag Penjualan")
    st.caption(
        "Atur apakah laporan penjualan SPG harus dikirim dari dalam poligon wilayah."
    )
    current_mode = load_geo_tag_mode()
    options = {
        GEO_TAG_REQUIRE_POLYGON: "Wajib sesuai poligon",
        GEO_TAG_ALLOW_OUTSIDE: "Boleh jualan di luar poligon",
    }

    with st.form("form_pengaturan_geotag"):
        selected_mode = st.radio(
            "Aturan lokasi untuk mengirim laporan penjualan SPG",
            options=list(options),
            format_func=options.get,
            index=list(options).index(current_mode),
            help=(
                "Mode wajib akan menahan laporan jika GPS tidak tersedia, posisi di luar "
                "poligon, atau batas wilayah tidak dapat diverifikasi."
            ),
        )
        st.info(
            "GPS tetap wajib dan koordinatnya dicatat pada laporan. Mode ini hanya "
            "mengatur validasi poligon untuk penjualan SPG, bukan laporan kontak Supervisi."
        )
        if st.form_submit_button(
            "💾 Simpan Pengaturan Geotag",
            type="primary",
            width="stretch",
        ):
            save_geo_tag_mode(selected_mode)
            st.success("Pengaturan geotag berhasil disimpan.")
            st.rerun()

    if st.button("⬅️ Kembali ke Dashboard", key="btn_back_admin_geotag"):
        st.session_state["admin_view"] = "Dashboard"
        st.rerun()
    st.stop()
