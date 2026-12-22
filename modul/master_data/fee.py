

# ====================================================
# ADMIN: MASTER FEE SPG & SUPERVISI
# ====================================================
def render_admin_fee_master():
    st.markdown("## 💸 Master Data: Fee SPG & Supervisi")
    st.caption(
        "Pilih tarif yang digunakan untuk perhitungan Budget dan tagihan. "
        "Tarif baru adalah contoh awal dan dapat diubah di master ini. "
        "Rumus Supervisi tetap 1 unit untuk setiap 2 SPG."
    )

    try:
        current_master = load_fee_master_config()
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        st.error(f"Gagal membaca master fee: {exc}")
        return

    fee_modes = [FEE_MASTER_MODE_OLD, FEE_MASTER_MODE_NEW]
    fee_mode_labels = {
        FEE_MASTER_MODE_OLD: "Fee Lama",
        FEE_MASTER_MODE_NEW: "Fee Baru",
    }
    with st.form("form_master_fee"):
        selected_mode = st.radio(
            "Pilih tarif yang digunakan",
            options=fee_modes,
            index=fee_modes.index(current_master["mode"]),
            format_func=lambda mode: fee_mode_labels[mode],
            key="master_fee_mode",
        )
        old_col, new_col = st.columns(2)
        with old_col:
            st.markdown("**Fee Lama**")
            old_fee_spg = st.number_input(
                "Fee SPG Lama (Rp/orang/hari)",
                min_value=0,
                step=10_000,
                value=current_master["fee_lama"]["fee_spg_per_hari"],
                key="master_fee_lama_spg",
            )
            old_fee_supervisi = st.number_input(
                "Fee Supervisi Lama (Rp/unit/hari)",
                min_value=0,
                step=10_000,
                value=current_master["fee_lama"]["fee_supervisi_per_hari"],
                key="master_fee_lama_supervisi",
            )
        with new_col:
            st.markdown("**Fee Baru**")
            new_fee_spg = st.number_input(
                "Fee SPG Baru (Rp/orang/hari)",
                min_value=0,
                step=10_000,
                value=current_master["fee_baru"]["fee_spg_per_hari"],
                key="master_fee_baru_spg",
            )
            new_fee_supervisi = st.number_input(
                "Fee Supervisi Baru (Rp/unit/hari)",
                min_value=0,
                step=10_000,
                value=current_master["fee_baru"]["fee_supervisi_per_hari"],
                key="master_fee_baru_supervisi",
            )
        save_clicked = st.form_submit_button("💾 Simpan Master Fee", type="primary")

    if save_clicked:
        try:
            save_fee_master(
                {
                    "mode": selected_mode,
                    "fee_lama": {
                        "fee_spg_per_hari": int(old_fee_spg),
                        "fee_supervisi_per_hari": int(old_fee_supervisi),
                    },
                    "fee_baru": {
                        "fee_spg_per_hari": int(new_fee_spg),
                        "fee_supervisi_per_hari": int(new_fee_supervisi),
                    },
                }
            )
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            st.error(f"Gagal menyimpan master fee: {exc}")
        else:
            trigger_auto_supabase_backup("Master Fee SPG & Supervisi")
            st.success("Master Fee SPG & Supervisi berhasil disimpan.")
            st.rerun()

    st.markdown("---")
    if st.button("⬅️ Kembali ke Dashboard", key="btn_back_master_fee"):
        st.session_state["admin_view"] = "Dashboard"
        st.rerun()
    st.stop()


def render_admin_management_fee_master():
    st.markdown("## 💼 Master Data: Management Fee")
    st.caption(
        "Pilih satu skema. Skema yang tersimpan digunakan pada perhitungan "
        "tagihan dan tetap berlaku setelah refresh atau aplikasi reboot."
    )

    try:
        current_master = load_management_fee_master()
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        st.error(f"Gagal membaca Master Management Fee: {exc}")
        return

    fee_modes = [
        MANAGEMENT_FEE_MODE_TARGET_BASED,
        MANAGEMENT_FEE_MODE_DEFAULT_10,
    ]
    mode_labels = {
        MANAGEMENT_FEE_MODE_TARGET_BASED:
            "Capai target 15% • Tidak capai target 10%",
        MANAGEMENT_FEE_MODE_DEFAULT_10:
            "Default Management Fee 10% (semua kondisi)",
    }
    with st.form("form_master_management_fee"):
        selected_mode = st.radio(
            "Pilih skema Management Fee",
            options=fee_modes,
            index=fee_modes.index(current_master["mode"]),
            format_func=lambda mode: mode_labels[mode],
            key="master_management_fee_mode",
        )
        save_clicked = st.form_submit_button(
            "💾 Simpan Master Management Fee",
            type="primary",
        )

    if save_clicked:
        try:
            save_management_fee_master({"mode": selected_mode})
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            st.error(f"Gagal menyimpan Master Management Fee: {exc}")
        else:
            trigger_auto_supabase_backup("Master Management Fee")
            st.success("Master Management Fee berhasil disimpan.")
            st.rerun()

    st.markdown("---")
    if st.button(
        "⬅️ Kembali ke Dashboard",
        key="btn_back_master_management_fee",
    ):
        st.session_state["admin_view"] = "Dashboard"
        st.rerun()
    st.stop()
