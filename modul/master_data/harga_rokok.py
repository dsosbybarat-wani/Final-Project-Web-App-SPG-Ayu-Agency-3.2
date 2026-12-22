

# ====================================================
# ADMIN: MASTER HARGA KONSUMEN
# ====================================================
def render_admin_prices():
    st.markdown("## 💰 Master Data: Harga Konsumen")
    st.caption("Atur harga konsumen per bungkus untuk setiap merek rokok.")

    brands = [
        str(brand).strip()
        for brand in load_master_brands()
        if str(brand or "").strip()
    ]
    if not brands:
        st.info("Belum ada merek rokok. Tambahkan merek melalui menu Master Brand terlebih dahulu.")
    else:
        current_prices = load_harga_konsumen()
        edited_prices = {}
        with st.form("form_harga_konsumen"):
            for index, brand in enumerate(brands):
                edited_prices[brand] = st.number_input(
                    f"Harga {brand} (Rp/bungkus)",
                    min_value=0,
                    value=get_harga_konsumen_brand(brand, current_prices),
                    step=500,
                    key=f"harga_konsumen_{index}",
                )
            if st.form_submit_button("💾 Simpan Harga", type="primary"):
                updated_prices = dict(current_prices)
                updated_prices.update(
                    {brand: int(price) for brand, price in edited_prices.items()}
                )
                try:
                    save_harga_konsumen(updated_prices)
                except (OSError, RuntimeError, TypeError, ValueError) as exc:
                    st.error(f"Gagal menyimpan harga konsumen: {exc}")
                else:
                    st.success("Harga konsumen berhasil disimpan.")
                    st.rerun()

    st.markdown("---")
    if st.button("⬅️ Kembali ke Dashboard", key="btn_back_master_prices"):
        st.session_state["admin_view"] = "Dashboard"
        st.rerun()
    st.stop()
