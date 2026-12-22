
# ====================================================
# ADMIN: MASTER NAMA SPG DAN SUPERVISI
# ====================================================
# Source: pages/admin/spgs.py
def render_admin_spgs():
    st.markdown("## 👥 Master Data: Nama SPG & Supervisi")
    st.caption("Kelola daftar personel yang dapat dipilih pada entry dan upload jadwal.")

    current_spgs = load_master_spgs()
    current_supervisors = load_master_supervisors()

    spg_tab, photo_tab, supervisor_tab = st.tabs(
        ["Master Nama SPG", "Foto SPG", "Master Supervisi"]
    )
    with spg_tab:
        with st.form("form_tambah_spg"):
            new_spg_name = st.text_input("Nama SPG Baru", placeholder="Contoh: Siska")
            btn_add_spg = st.form_submit_button("➕ Tambah Nama SPG")
            if btn_add_spg:
                spg_clean = new_spg_name.strip()
                if spg_clean:
                    if spg_clean.casefold() not in {
                        name.casefold() for name in current_spgs
                    }:
                        current_spgs.append(spg_clean)
                        save_master_spgs(current_spgs)
                        st.success(f"✅ Nama SPG '{spg_clean}' berhasil ditambahkan!")
                        st.rerun()
                    else:
                        st.warning("Nama SPG tersebut sudah ada dalam daftar.")
                else:
                    st.warning("Mohon masukkan nama SPG.")

        st.markdown("#### 📋 Daftar Nama SPG Terdaftar")
        for idx, name in enumerate(current_spgs):
            col_name, col_delete = st.columns([0.8, 0.2])
            with col_name:
                st.write(f"**{idx + 1}.** {name}")
            with col_delete:
                if st.button("🗑️ Hapus", key=f"del_spg_{idx}"):
                    current_spgs.pop(idx)
                    save_master_spgs(current_spgs)
                    st.success("Nama SPG berhasil dihapus!")
                    st.rerun()

    with photo_tab:
        st.caption(
            "Unggah foto JPEG, PNG, atau WebP. Foto disimpan untuk podium "
            "leaderboard dan kartu SPG of The Month."
        )
        if not current_spgs:
            st.info("Tambahkan nama SPG terlebih dahulu.")
        else:
            selected_spg = st.selectbox(
                "Pilih nama SPG",
                options=current_spgs,
                key="master_spg_photo_name",
            )
            current_photo = get_spg_photo_bytes(selected_spg)
            if current_photo:
                st.image(current_photo, caption=selected_spg, width=220)
            else:
                st.info("Belum ada foto untuk SPG ini.")

            with st.form("form_master_spg_photo"):
                uploaded_photo = st.file_uploader(
                    "Pilih foto SPG",
                    type=["jpg", "jpeg", "png", "webp"],
                    key="master_spg_photo_upload",
                )
                save_photo_clicked = st.form_submit_button(
                    "💾 Simpan Foto SPG",
                    type="primary",
                )
            if save_photo_clicked:
                if uploaded_photo is None:
                    st.warning("Pilih file foto terlebih dahulu.")
                else:
                    try:
                        save_spg_photo(selected_spg, uploaded_photo)
                    except (OSError, ValueError) as exc:
                        st.error(f"Gagal menyimpan foto SPG: {exc}")
                    else:
                        st.success(f"Foto {selected_spg} berhasil disimpan.")
                        st.rerun()

            if current_photo and st.button(
                "🗑️ Hapus Foto SPG",
                key="delete_master_spg_photo",
            ):
                delete_spg_photo(selected_spg)
                st.success(f"Foto {selected_spg} berhasil dihapus.")
                st.rerun()

    with supervisor_tab:
        with st.form("form_tambah_supervisi"):
            new_supervisor_name = st.text_input(
                "Nama Supervisi Baru", placeholder="Contoh: Andi"
            )
            btn_add_supervisor = st.form_submit_button(
                "➕ Tambah Nama Supervisi"
            )
            if btn_add_supervisor:
                supervisor_clean = new_supervisor_name.strip()
                if supervisor_clean:
                    if supervisor_clean.casefold() not in {
                        name.casefold() for name in current_supervisors
                    }:
                        current_supervisors.append(supervisor_clean)
                        save_master_supervisors(current_supervisors)
                        st.success(
                            f"✅ Nama Supervisi '{supervisor_clean}' berhasil ditambahkan!"
                        )
                        st.rerun()
                    else:
                        st.warning("Nama Supervisi tersebut sudah ada dalam daftar.")
                else:
                    st.warning("Mohon masukkan nama Supervisi.")

        st.markdown("#### 📋 Daftar Nama Supervisi Terdaftar")
        for idx, name in enumerate(current_supervisors):
            col_name, col_delete = st.columns([0.8, 0.2])
            with col_name:
                st.write(f"**{idx + 1}.** {name}")
            with col_delete:
                if st.button("🗑️ Hapus", key=f"del_supervisor_{idx}"):
                    current_supervisors.pop(idx)
                    save_master_supervisors(current_supervisors)
                    st.success("Nama Supervisi berhasil dihapus!")
                    st.rerun()

    st.markdown("---")
    if st.button("⬅️ Kembali ke Dashboard"):
        st.session_state["admin_view"] = "Dashboard"
        st.rerun()
    st.stop()
