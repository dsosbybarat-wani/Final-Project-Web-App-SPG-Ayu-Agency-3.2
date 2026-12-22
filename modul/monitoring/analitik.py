
# ====================================================
# ADMIN: ANALISIS MARKET ATTRACTIVENESS
# ====================================================
# Source: pages/admin/analytics.py
def _render_market_donut(counts, chart_key: str):
    """Donut persentase dengan legenda dan tooltip, tanpa mengubah data transaksi."""
    import altair as alt
    values = pd.to_numeric(counts, errors="coerce").fillna(0)
    values = values[values > 0]
    if values.empty:
        st.info("Belum ada data untuk grafik ini.")
        return
    chart_data = values.rename("Jumlah").rename_axis("Kategori").reset_index()
    chart_data["Kategori"] = chart_data["Kategori"].astype(str)
    chart_data["Persentase"] = chart_data["Jumlah"] / chart_data["Jumlah"].sum()
    chart = (alt.Chart(chart_data)
        .mark_arc(innerRadius=70, outerRadius=125)
        .encode(
            theta=alt.Theta("Jumlah:Q", stack=True),
            color=alt.Color("Kategori:N", legend=alt.Legend(title="Kategori")),
            tooltip=[alt.Tooltip("Kategori:N"), alt.Tooltip("Jumlah:Q", format=",.0f"),
                     alt.Tooltip("Persentase:Q", format=".1%")],
        ).properties(height=310))
    st.altair_chart(chart, use_container_width=True, key=chart_key)
    st.dataframe(chart_data.assign(Persentase=chart_data["Persentase"].map(lambda v: f"{v:.1%}")),
                 hide_index=True, use_container_width=True)


def render_admin_analytics():
    st.markdown("## 📊 Market Attractiveness")
    st.caption("Analisis daya tarik pasar melalui demografi konsumen, performa tim, dan sebaran wilayah.")

    df_all_users = load_database()
    if not df_all_users.empty:
        df_all_users["Jumlah_Bungkus"] = pd.to_numeric(df_all_users["Jumlah_Bungkus"], errors="coerce").fillna(0)

        c1, c2 = st.columns(2)
        with c1:
            st.markdown("#### 👥 Demografi Konsumen (Gender)")
            gender_count = df_all_users["Gender"].value_counts()
            _render_market_donut(gender_count, "market_donut_gender")
        with c2:
            st.markdown("#### 📊 Sebaran Range Umur Konsumen")
            if "Range_Umur" in df_all_users.columns:
                age_count = df_all_users["Range_Umur"].value_counts()
                _render_market_donut(age_count, "market_donut_age")
            else:
                st.info("Data Range Umur belum tersedia.")

        st.markdown("---")
        st.markdown("#### 🏙️ Sebaran per Wilayah (Kota/Kab)")
        kota_count = df_all_users["Kota_Kab"].value_counts()
        _render_market_donut(kota_count, "market_donut_kota")

        st.markdown("---")
        st.markdown("#### 🗺️ Sebaran Kunjungan & Omset per Kecamatan")

        list_kota_analitik = ["Semua Wilayah"] + sorted(df_all_users["Kota_Kab"].dropna().unique().tolist())
        pilih_kota_kec = st.selectbox("Filter Kota/Kabupaten untuk Sebaran Kecamatan", list_kota_analitik)

        df_kec_analitik = df_all_users.copy()
        if pilih_kota_kec != "Semua Wilayah":
            df_kec_analitik = df_kec_analitik[df_kec_analitik["Kota_Kab"] == pilih_kota_kec]

        if not df_kec_analitik.empty:
            df_sebaran_kec = (
                df_kec_analitik.groupby(["Kota_Kab", "Kecamatan"])
                .agg(
                    Titik_Warkop=("Warkop_LKK", lambda x: x.nunique()),
                    Total_Konsumen=("Nama_Konsumen", "count"),
                    Total_Omset_Bungkus=("Jumlah_Bungkus", "sum"),
                )
                .reset_index()
                .sort_values(by="Total_Omset_Bungkus", ascending=False)
            )
            chart_kec = df_sebaran_kec.set_index("Kecamatan")["Total_Omset_Bungkus"]
            st.bar_chart(chart_kec)
            render_toggleable_dataframe(
                format_sales_table(df_sebaran_kec),
                state_key="view_tbl_analytics_sebaran_kec",
                title="Tabel Sebaran Wilayah & Kecamatan",
                width="stretch",
            )
        else:
            st.info("Tidak ada data pada wilayah yang dipilih.")
    else:
        st.info("Belum ada data untuk ditampilkan dalam grafik analitik.")

    st.markdown("---")
    if st.button("⬅️ Kembali ke Dashboard"):
        st.session_state["admin_view"] = "Dashboard"
        st.rerun()
    st.stop()
