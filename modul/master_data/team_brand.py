
# ====================================================
# ADMIN: MASTER TEAM DAN ALOKASI BRAND
# ====================================================
# Source: pages/admin/team_brands.py
def render_admin_team_brands():
    st.markdown("## 👥 Master Data: Team 1 - 20 & Alokasi Brand Rokok")
    st.caption(
        "Pilihan yang disimpan di sini menjadi brand yang diizinkan untuk tiap team. "
        "Pilihan kosong berarti tidak ada brand yang diizinkan; team yang belum pernah "
        "diatur mendapat saran awal berdasarkan nama team."
    )

    all_available_brands = load_master_brands()
    team_brands_dict = load_master_team_brands()
    team_name_mapping = load_master_team_names()
    active_team_slots = [
        (f"Team SPG {i}", team_name_mapping[f"Team SPG {i}"])
        for i in range(1, 21)
        if team_name_mapping[f"Team SPG {i}"]
    ]
    team_options = [team_name for _, team_name in active_team_slots]
    if not team_options:
        st.info("Belum ada nama team. Unggah jadwal SPG untuk mengisi daftar team.")
        if st.button("⬅️ Kembali ke Dashboard", key="btn_back_master_team_empty"):
            st.session_state["admin_view"] = "Dashboard"
            st.rerun()
        st.stop()

    selected_team_config = st.selectbox(
        "Pilih Team SPG untuk Konfigurasi Brand",
        options=team_options,
        key="sb_pilih_team_master",
    )

    normalized_selected_team = selected_team_config.casefold()
    is_event_team = (
        "event" in normalized_selected_team or "venue" in normalized_selected_team
    )
    current_assigned_brands = resolve_team_allowed_brands(
        team_name=selected_team_config,
        all_brands=all_available_brands,
        team_brands_map=team_brands_dict,
        team_names_map=team_name_mapping,
    )
    team_brand_options = list(all_available_brands)
    valid_defaults = [b for b in current_assigned_brands if b in team_brand_options]

    with st.form(key=f"form_config_{selected_team_config}"):
        st.markdown(f"#### Alokasi Merek untuk `{selected_team_config}`")
        if is_event_team:
            st.info(
                "Team Event/Venue mengikuti alokasi ini dan tidak otomatis "
                "mendapat seluruh brand aktif."
            )
        selected_brands_input = st.multiselect(
            "Pilih Brand Rokok yang Diizinkan",
            options=team_brand_options,
            default=valid_defaults,
            key=f"ms_brands_{selected_team_config}",
        )
        btn_save_team_brand = st.form_submit_button("💾 Simpan Alokasi Brand Team")

        if btn_save_team_brand:
            team_brands_dict[selected_team_config] = selected_brands_input
            if save_master_team_brands(team_brands_dict):
                st.success(f"✅ Alokasi brand rokok untuk **{selected_team_config}** berhasil disimpan!")
                st.rerun()

    st.markdown("---")
    st.markdown("#### 📋 Ringkasan Alokasi Brand Seluruh Team (1 - 20)")
    fresh_team_brands = load_master_team_brands()
    summary_list = []
    for t_key, t_name in active_team_slots:
        b_list = resolve_team_allowed_brands(
            team_name=t_name,
            all_brands=all_available_brands,
            team_brands_map=fresh_team_brands,
            team_names_map=team_name_mapping,
        )
        summary_list.append({
            "Team": t_name,
            "Brand Diizinkan": ", ".join(b_list) if b_list else "(Belum ada brand)",
        })

    st.dataframe(pd.DataFrame(summary_list), width="stretch")

    st.markdown("---")
    if st.button("⬅️ Kembali ke Dashboard", key="btn_back_master_team"):
        st.session_state["admin_view"] = "Dashboard"
        st.rerun()
    st.stop()
