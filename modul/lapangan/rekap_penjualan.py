

# ====================================================
# JADWAL SPG
# ====================================================


# ====================================================
# TARGET BRAND PER SPG / TEAM
# ====================================================


# ====================================================
# FUNGSI REPORT REKAPITULASI PENJUALAN & KONTROL STOK ROKOK
# ====================================================
def render_rekapitulasi_penjualan_report(team_name: str, target_date_str: str, allow_edit_stok: bool = True):
    """Menampilkan komponen laporan:
    1. Rekap Penjualan 2 SPG & Kontrol Stok Rokok
    2. Breakdown Penjualan Per Nama SPG Hari Ini
    3. Rekap Stok Dibawa, Terjual 2 SPG & Sisa Stok Per Merk
    4. Rekap Kunjungan Warkop / LKK Hari Ini (4A Wajib Kunjung Belum Dikunjungi & 4B Semua Warkop Dikunjungi)
    """
    df_all_db = load_database()
    df_all_sup_db = load_supervisi_database()
    harga_konsumen_map = load_harga_konsumen()
    stok_sup_map = load_stok_supervisi()
    status_map_report = load_warkop_visit_status_map()
    df_warkop_master = build_warkop_status_dataframe(load_master_lokasi_excel(), status_map_report)

    df_team_spg_today = pd.DataFrame()
    if not df_all_db.empty and "Promotor" in df_all_db.columns:
        df_team_spg_today = df_all_db[
            (df_all_db["Promotor"].astype(str).str.strip().str.casefold() == str(team_name).strip().casefold())
            & (df_all_db["Waktu"].astype(str).str.startswith(str(target_date_str).strip()))
        ].copy()

    if not df_team_spg_today.empty:
        df_team_spg_today["Jumlah_Bungkus"] = pd.to_numeric(
            df_team_spg_today["Jumlah_Bungkus"], errors="coerce"
        ).fillna(0)
        df_team_spg_today = _apply_historical_price(df_team_spg_today)
        df_team_spg_today["Total_Uang_Rp"] = (
            df_team_spg_today["Jumlah_Bungkus"] * df_team_spg_today["Harga_Konsumen"]
        ).astype(int)

    df_team_sup_today = pd.DataFrame()
    if not df_all_sup_db.empty and "Promotor" in df_all_sup_db.columns:
        df_team_sup_today = df_all_sup_db[
            (df_all_sup_db["Promotor"].astype(str).str.strip().str.casefold() == str(team_name).strip().casefold())
            & (df_all_sup_db["Waktu"].astype(str).str.startswith(str(target_date_str).strip()))
        ].copy()
        if not df_team_sup_today.empty:
            df_team_sup_today["Jumlah_Kontak_Manual"] = pd.to_numeric(
                df_team_sup_today["Jumlah_Kontak_Manual"], errors="coerce"
            ).fillna(0).astype(int)

    all_brands_sup = load_master_brands()
    team_brands_sup_map = load_master_team_brands()
    team_names_sup_map = load_master_team_names()
    allowed_brands_sup = resolve_team_allowed_brands(
        team_name=team_name,
        all_brands=all_brands_sup,
        team_brands_map=team_brands_sup_map,
        team_names_map=team_names_sup_map,
        prefer_keyword_match=True,
    )

    sold_brands_today = (
        df_team_spg_today["Brand_Rokok"].dropna().astype(str).str.strip().unique().tolist()
        if not df_team_spg_today.empty
        else []
    )
    brand_list_sup_stok = list(
        dict.fromkeys([b for b in allowed_brands_sup if b] + [b for b in sold_brands_today if b])
    )

    try:
        parsed_target_date = datetime.strptime(str(target_date_str).strip(), "%Y-%m-%d").date()
    except ValueError:
        parsed_target_date = (datetime.utcnow() + timedelta(hours=7)).date()

    locked_point_today = get_active_locked_lkk_point_today(team_name=team_name)
    sched_spg_today = get_scheduled_personnel_for_team(
        team_name,
        parsed_target_date,
        selected_kecamatan=locked_point_today["kecamatan"] if locked_point_today else "",
    ).get("spg_all", [])
    tx_spg_today = (
        df_team_spg_today["Nama_SPG"].dropna().astype(str).str.strip().unique().tolist()
        if not df_team_spg_today.empty
        else []
    )
    spg_2_list = list(dict.fromkeys([s for s in sched_spg_today if s] + [s for s in tx_spg_today if s]))
    if not spg_2_list:
        spg_2_list = ["SPG 1", "SPG 2"]

    total_bks_2spg_today = int(df_team_spg_today["Jumlah_Bungkus"].sum()) if not df_team_spg_today.empty else 0
    total_uang_2spg_today = int(df_team_spg_today["Total_Uang_Rp"].sum()) if not df_team_spg_today.empty else 0

    # --- 1. REKAP PENJUALAN 2 SPG & KONTROL STOK ROKOK ---
    st.markdown(f"### 1️⃣ Rekap Penjualan 2 SPG & Kontrol Stok Rokok ({team_name})")
    st.caption("Dashboard Monitoring")

    st.info(
        f"💵 **Jumlah Uang Terkumpul ({target_date_str}) — Penjualan 2 SPG:** "
        f"**Rp {total_uang_2spg_today:,}** ({total_bks_2spg_today:,} bungkus • "
        f"SPG: {', '.join(tx_spg_today) if tx_spg_today else 'Belum ada penjualan'})"
    )

    today_wib_str = (datetime.utcnow() + timedelta(hours=7)).strftime("%Y-%m-%d")
    is_today_for_stok = (str(target_date_str).strip() == today_wib_str)

    if allow_edit_stok and is_today_for_stok:
        stok_sudah_diisi = any(
            get_stok_awal_supervisi(target_date_str, team_name, b, stok_sup_map) > 0
            for b in brand_list_sup_stok
        )
        edit_mode_key = f"edit_stok_mode_{team_name}_{target_date_str}"
        if edit_mode_key not in st.session_state:
            st.session_state[edit_mode_key] = False

        if not stok_sudah_diisi:
            # Mode input awal (sekali isi)
            with st.form(f"form_input_stok_supervisi_{team_name}_{target_date_str}"):
                st.markdown("#### 📥 Input Jumlah Stok Rokok yang Dibawa (Per Merk)")
                st.caption(
                    f"Tanggal: **{target_date_str}** • Team: **{team_name}** — "
                    "diisi satu kali per hari. Gunakan tombol koreksi jika ada kesalahan."
                )
                stok_input_dict = {}
                if not brand_list_sup_stok:
                    st.info("Belum ada daftar merk rokok untuk tim ini.")
                else:
                    for idx_b, b_name in enumerate(brand_list_sup_stok):
                        existing_stok = get_stok_awal_supervisi(target_date_str, team_name, b_name, stok_sup_map)
                        col_sb1, col_sb2 = st.columns([0.6, 0.4])
                        with col_sb1:
                            st.markdown(f"**🚬 {b_name}**")
                            st.caption(f"Harga konsumen: Rp {get_harga_konsumen_brand(b_name, harga_konsumen_map):,} / bks")
                        with col_sb2:
                            stok_input_dict[b_name] = st.number_input(
                                f"Stok dibawa {b_name}",
                                min_value=0,
                                step=1,
                                value=int(existing_stok),
                                label_visibility="collapsed",
                                key=f"inp_stok_sup_{team_name}_{target_date_str}_{idx_b}_{b_name}",
                            )
                btn_save_stok_sup = st.form_submit_button("💾 Simpan Stok Dibawa Supervisi", type="primary", width="stretch")
                if btn_save_stok_sup:
                    for b_name, qty_val in stok_input_dict.items():
                        k_stok = _stok_sup_key(target_date_str, team_name, b_name)
                        stok_sup_map[k_stok] = int(qty_val)
                    if save_stok_supervisi(stok_sup_map):
                        st.success("✅ Jumlah stok rokok yang dibawa Supervisi berhasil disimpan!")
                        st.rerun()
        else:
            if not st.session_state[edit_mode_key]:
                # Mode tampilan + tombol koreksi
                st.markdown("#### 📥 Stok Rokok yang Dibawa (Sudah Diisi)")
                st.caption(
                    f"Tanggal: **{target_date_str}** • Team: **{team_name}** — "
                    "stok sudah disimpan. Klik **✏️ Koreksi Stok** jika ada kesalahan input."
                )
                ringkasan_stok = [
                    {
                        "Merk_Rokok": b,
                        "Stok_Dibawa": get_stok_awal_supervisi(target_date_str, team_name, b, stok_sup_map),
                    }
                    for b in brand_list_sup_stok
                ]
                if ringkasan_stok:
                    render_toggleable_dataframe(
                        pd.DataFrame(ringkasan_stok),
                        state_key="view_tbl_stok_ringkas_sup",
                        title="Ringkasan Stok Dibawa",
                        width="stretch",
                        hide_index=True,
                    )
                if st.button(
                    "✏️ Koreksi Stok",
                    key=f"btn_edit_stok_{team_name}_{target_date_str}",
                    width="stretch",
                ):
                    st.session_state[edit_mode_key] = True
                    st.rerun()
            else:
                # Mode edit / koreksi
                with st.form(f"form_edit_stok_supervisi_{team_name}_{target_date_str}"):
                    st.markdown("#### ✏️ Koreksi Stok Rokok yang Dibawa")
                    st.caption(
                        f"Tanggal: **{target_date_str}** • Team: **{team_name}** — "
                        "ubah nilai yang salah, lalu simpan."
                    )
                    stok_input_dict = {}
                    for idx_b, b_name in enumerate(brand_list_sup_stok):
                        existing_stok = get_stok_awal_supervisi(target_date_str, team_name, b_name, stok_sup_map)
                        col_sb1, col_sb2 = st.columns([0.6, 0.4])
                        with col_sb1:
                            st.markdown(f"**🚬 {b_name}**")
                            st.caption(f"Harga konsumen: Rp {get_harga_konsumen_brand(b_name, harga_konsumen_map):,} / bks")
                        with col_sb2:
                            stok_input_dict[b_name] = st.number_input(
                                f"Stok dibawa {b_name}",
                                min_value=0,
                                step=1,
                                value=int(existing_stok),
                                label_visibility="collapsed",
                                key=f"inp_edit_stok_sup_{team_name}_{target_date_str}_{idx_b}_{b_name}",
                            )
                    col_btn_save, col_btn_cancel = st.columns(2)
                    with col_btn_save:
                        btn_save_edit = st.form_submit_button("💾 Simpan Koreksi Stok", type="primary", width="stretch")
                    with col_btn_cancel:
                        btn_cancel_edit = st.form_submit_button("↩️ Batal Koreksi", width="stretch")
                    if btn_save_edit:
                        for b_name, qty_val in stok_input_dict.items():
                            k_stok = _stok_sup_key(target_date_str, team_name, b_name)
                            stok_sup_map[k_stok] = int(qty_val)
                        if save_stok_supervisi(stok_sup_map):
                            st.session_state[edit_mode_key] = False
                            st.success("✅ Koreksi stok berhasil disimpan!")
                            st.rerun()
                    if btn_cancel_edit:
                        st.session_state[edit_mode_key] = False
                        st.rerun()

    st.markdown("---")
    # --- 2. BREAKDOWN PENJUALAN PER NAMA SPG HARI INI ---
    st.markdown("### 2️⃣ Breakdown Penjualan Per Nama SPG Hari Ini")
    spg_cols = st.columns(min(2, len(spg_2_list)) if spg_2_list else 1)
    for idx_s, spg_nm in enumerate(spg_2_list[:2]):
        df_s = (
            df_team_spg_today[
                df_team_spg_today["Nama_SPG"].astype(str).str.strip().str.casefold() == spg_nm.strip().casefold()
            ]
            if not df_team_spg_today.empty
            else pd.DataFrame()
        )
        bks_s = int(df_s["Jumlah_Bungkus"].sum()) if not df_s.empty else 0
        uang_s = int(df_s["Total_Uang_Rp"].sum()) if not df_s.empty else 0
        trx_s = int(len(df_s)) if not df_s.empty else 0
        with spg_cols[idx_s % len(spg_cols)]:
            render_dashboard_card(
                f"""
                <div>
                    <div class="card-person-name" style="font-size:0.85rem;font-weight:700;">👩‍💼 {spg_nm}</div>
                    <div class="card-value" style="margin-top:6px;">{bks_s:,} bks</div>
                    <div class="card-subtext">Rp {uang_s:,} • {trx_s} transaksi</div>
                </div>
                """,
                f"Penjualan SPG #{idx_s + 1} Hari Ini",
            )

    if not df_team_spg_today.empty:
        df_breakdown_spg_merk = (
            df_team_spg_today.groupby(["Nama_SPG", "Brand_Rokok"])
            .agg(
                Transaksi=("Nama_Konsumen", "count"),
                Terjual_Bungkus=("Jumlah_Bungkus", "sum"),
                Total_Uang_Rp=("Total_Uang_Rp", "sum"),
            )
            .reset_index()
        )
        df_breakdown_spg_merk["Terjual_Bungkus"] = df_breakdown_spg_merk["Terjual_Bungkus"].astype(int)
        df_breakdown_spg_merk["Total_Uang_Rp"] = df_breakdown_spg_merk["Total_Uang_Rp"].astype(int)
        render_toggleable_dataframe(
            format_sales_table(df_breakdown_spg_merk),
            state_key="view_tbl_rep_breakdown_spg_merk",
            title="Tabel Breakdown Penjualan Per SPG & Merk",
            width="stretch",
            hide_index=True,
        )
    else:
        st.info("Belum ada penjualan SPG tercatat pada tanggal ini.")

    st.markdown("---")
    # --- 3. REKAP STOK DIBAWA, TERJUAL 2 SPG & SISA STOK PER MERK ---
    st.markdown("### 3️⃣ Rekap Stok Dibawa, Terjual 2 SPG & Sisa Stok Per Merk")
    rows_stok_rekap = []
    for b_name in brand_list_sup_stok:
        stok_dibawa = get_stok_awal_supervisi(target_date_str, team_name, b_name, stok_sup_map)
        df_b = (
            df_team_spg_today[
                df_team_spg_today["Brand_Rokok"].astype(str).str.strip().str.casefold() == b_name.strip().casefold()
            ]
            if not df_team_spg_today.empty
            else pd.DataFrame()
        )
        terjual_spg_b = int(df_b["Jumlah_Bungkus"].sum()) if not df_b.empty else 0
        sisa_stok_b = stok_dibawa - terjual_spg_b
        uang_b = int(df_b["Total_Uang_Rp"].sum()) if not df_b.empty else 0

        r_detail = {"Merk_Rokok": b_name, "Stok_Dibawa": stok_dibawa}
        for spg_nm in spg_2_list[:2]:
            col_key = f"Terjual_{spg_nm}"
            if not df_b.empty:
                val_spg_b = int(
                    df_b[df_b["Nama_SPG"].astype(str).str.strip().str.casefold() == spg_nm.strip().casefold()][
                        "Jumlah_Bungkus"
                    ].sum()
                )
            else:
                val_spg_b = 0
            r_detail[col_key] = val_spg_b

        r_detail["Total_Terjual_SPG"] = terjual_spg_b
        r_detail["Sisa_Stok"] = sisa_stok_b
        r_detail["Uang_Merk_Rp"] = uang_b
        rows_stok_rekap.append(r_detail)

    df_stok_rekap = pd.DataFrame(rows_stok_rekap) if rows_stok_rekap else pd.DataFrame()

    if not df_stok_rekap.empty:
        render_toggleable_dataframe(
            format_sales_table(df_stok_rekap),
            state_key="view_tbl_rep_stok_rekap",
            title="Tabel Rekap Stok Dibawa, Terjual & Sisa Stok",
            width="stretch",
            hide_index=True,
        )

        total_stok_dibawa_all = int(df_stok_rekap["Stok_Dibawa"].sum())
        total_terjual_all = int(df_stok_rekap["Total_Terjual_SPG"].sum())
        total_sisa_stok_all = int(df_stok_rekap["Sisa_Stok"].sum())
        st.info(
            f"📦 **Ringkasan Stok ({target_date_str}):** Stok Dibawa: **{total_stok_dibawa_all:,} bks** • "
            f"Terjual 2 SPG: **{total_terjual_all:,} bks** • "
            f"**Sisa Stok: {total_sisa_stok_all:,} bks**"
        )
    else:
        st.info("Belum ada data stok atau merk untuk direkap.")

# --- TOMBOL REVIEW VERTIKAL (MOBILE-FRIENDLY) + GRAND TOTAL UANG ---
    review_vert_key = f"review_vert_stok_{team_name}_{target_date_str}"
    is_vert_open = bool(st.session_state.get(review_vert_key, False))
    btn_vert_label = (
        "🙈 Tutup Review Vertikal"
        if is_vert_open
        else "📱 Review Hasil Vertikal & Grand Total Uang"
    )
    if st.button(
        btn_vert_label,
        key=f"btn_{review_vert_key}",
        width="stretch",
    ):
        st.session_state[review_vert_key] = not is_vert_open
        st.rerun()

    if st.session_state.get(review_vert_key, False):
        grand_total_uang = (
            int(df_stok_rekap["Uang_Merk_Rp"].sum())
            if not df_stok_rekap.empty and "Uang_Merk_Rp" in df_stok_rekap.columns
            else 0
        )
        st.success(
            f"**{escape(str(team_name))}** • 💵 **GRAND TOTAL UANG ({target_date_str}):** "
            f"**Rp {format_indonesian_number(grand_total_uang)}**"
        )
        if rows_stok_rekap:
            for r_item in rows_stok_rekap:
                with st.container(border=True):
                    st.markdown(
                        f"• **Merk Rokok:** {escape(str(r_item['Merk_Rokok']))}<br/>"
                        f"• **Stok Dibawa:** {format_indonesian_number(r_item['Stok_Dibawa'])}<br/>"
                        f"• **Total Terjual:** {format_indonesian_number(r_item['Total_Terjual_SPG'])}<br/>"
                        f"• **Sisa Stok:** {format_indonesian_number(r_item['Sisa_Stok'])}",
                        unsafe_allow_html=True,
                    )
        else:
            st.caption("Belum ada data rekap untuk ditampilkan.")

    st.markdown("---")
    # --- 4. REKAP KUNJUNGAN WARKOP / LKK HARI INI ---
    st.markdown(f"### 4️⃣ Rekap Kunjungan Warkop / LKK ({target_date_str})")

    # Kumpulkan data kunjungan dari log Supervisi dan transaksi SPG pada tanggal tersebut
    visited_records_map = {}

    if not df_team_sup_today.empty:
        for _, r_sup in df_team_sup_today.iterrows():
            w_nm = str(r_sup.get("Warkop_LKK", "") or "").strip()
            if not w_nm:
                continue
            kc_nm = str(r_sup.get("Kecamatan", "") or "").strip()
            kt_nm = str(r_sup.get("Kota_Kab", "Surabaya") or "Surabaya").strip()
            alm_nm = str(r_sup.get("Alamat_Warkop", "-") or "-").strip() or "-"
            wkt_nm = str(r_sup.get("Waktu", "") or "").strip()
            knt_val = int(pd.to_numeric(r_sup.get("Jumlah_Kontak_Manual", 0), errors="coerce") or 0)
            key_pair = (kc_nm.casefold(), w_nm.casefold())
            if key_pair not in visited_records_map:
                visited_records_map[key_pair] = {
                    "Kota": kt_nm,
                    "Kecamatan": kc_nm,
                    "Warkop_LKK": w_nm,
                    "Alamat_Warkop": alm_nm,
                    "Status_Kunjungan": get_warkop_visit_status(kt_nm, kc_nm, w_nm, status_map_report),
                    "Waktu_Kunjungan": wkt_nm,
                    "Jumlah_Kontak_Tim": knt_val,
                    "Jumlah_Konsumen_Beli": 0,
                    "Total_Bungkus_Terjual": 0,
                }
            else:
                visited_records_map[key_pair]["Jumlah_Kontak_Tim"] += knt_val
                if wkt_nm and (
                    not visited_records_map[key_pair]["Waktu_Kunjungan"]
                    or wkt_nm > visited_records_map[key_pair]["Waktu_Kunjungan"]
                ):
                    visited_records_map[key_pair]["Waktu_Kunjungan"] = wkt_nm

    if not df_team_spg_today.empty:
        for _, r_spg in df_team_spg_today.iterrows():
            w_nm = str(r_spg.get("Warkop_LKK", "") or "").strip()
            if not w_nm:
                continue
            kc_nm = str(r_spg.get("Kecamatan", "") or "").strip()
            kt_nm = str(r_spg.get("Kota_Kab", "Surabaya") or "Surabaya").strip()
            alm_nm = str(r_spg.get("Alamat_Warkop", "-") or "-").strip() or "-"
            wkt_nm = str(r_spg.get("Waktu", "") or "").strip()
            bks_val = int(pd.to_numeric(r_spg.get("Jumlah_Bungkus", 0), errors="coerce") or 0)
            key_pair = (kc_nm.casefold(), w_nm.casefold())
            if key_pair not in visited_records_map:
                visited_records_map[key_pair] = {
                    "Kota": kt_nm,
                    "Kecamatan": kc_nm,
                    "Warkop_LKK": w_nm,
                    "Alamat_Warkop": alm_nm,
                    "Status_Kunjungan": get_warkop_visit_status(kt_nm, kc_nm, w_nm, status_map_report),
                    "Waktu_Kunjungan": wkt_nm,
                    "Jumlah_Kontak_Tim": 0,
                    "Jumlah_Konsumen_Beli": 1,
                    "Total_Bungkus_Terjual": bks_val,
                }
            else:
                visited_records_map[key_pair]["Jumlah_Konsumen_Beli"] += 1
                visited_records_map[key_pair]["Total_Bungkus_Terjual"] += bks_val
                if wkt_nm and (
                    not visited_records_map[key_pair]["Waktu_Kunjungan"]
                    or wkt_nm > visited_records_map[key_pair]["Waktu_Kunjungan"]
                ):
                    visited_records_map[key_pair]["Waktu_Kunjungan"] = wkt_nm

    visited_keys_set = set(visited_records_map.keys())
    visited_warkop_names_only = {w for _, w in visited_keys_set}

    # Tentukan kecamatan yang relevan pada tanggal tersebut (jadwal tanggal tsb + warkop yang sudah dikunjungi)
    slots_for_date = get_scheduled_slots_for_date(parsed_target_date)
    active_kec_set = {
        str(s.get("kecamatan", "") or "").strip().casefold()
        for s in slots_for_date
        if str(s.get("team", "") or "").strip().casefold() == str(team_name or "").strip().casefold()
        and str(s.get("kecamatan", "") or "").strip()
    }
    for kc_k, _ in visited_keys_set:
        if kc_k:
            active_kec_set.add(kc_k)

    # --- 4A. DAFTAR WARKOP WAJIB KUNJUNG YANG BELUM DIKUNJUNGI ---
    st.markdown("#### 4A. Daftar Warkop Wajib Kunjung yang Belum Dikunjungi")
    unvisited_wajib_rows = []
    if not df_warkop_master.empty:
        wajib_df = df_warkop_master[df_warkop_master["Status Kunjungan"] == VISIT_STATUS_WAJIB].copy()
        if active_kec_set:
            wajib_df = wajib_df[
                wajib_df["Kecamatan"].astype(str).str.strip().str.casefold().isin(active_kec_set)
            ]
        for _, rw in wajib_df.iterrows():
            kt_w = str(rw.get("Kota", "") or "").strip()
            kc_w = str(rw.get("Kecamatan", "") or "").strip()
            nm_w = str(rw.get("Nama Warkop / LKK", "") or "").strip()
            alm_w = str(rw.get("Alamat Warkop / LKK", "-") or "-").strip() or "-"
            pair_w = (kc_w.casefold(), nm_w.casefold())
            if pair_w not in visited_keys_set and nm_w.casefold() not in visited_warkop_names_only:
                unvisited_wajib_rows.append({
                    "Kota": kt_w,
                    "Kecamatan": kc_w,
                    "Nama Warkop / LKK": nm_w,
                    "Alamat Warkop / LKK": alm_w,
                    "Status Kunjungan": VISIT_STATUS_WAJIB,
                })

    if unvisited_wajib_rows:
        df_4a = pd.DataFrame(unvisited_wajib_rows).sort_values(
            by=["Kecamatan", "Nama Warkop / LKK"]
        ).reset_index(drop=True)
        render_toggleable_dataframe(
            df_4a,
            state_key="view_tbl_rep_unvisited_wajib",
            title="Tabel Warkop Wajib Kunjung Belum Dikunjungi",
            width="stretch",
            hide_index=True,
        )
        st.warning(f"⚠️ Terdapat **{len(df_4a)}** warkop **Wajib Kunjung** yang belum dikunjungi pada {target_date_str}.")
    else:
        st.success(f"✅ Seluruh warkop **Wajib Kunjung** pada wilayah aktif ({target_date_str}) sudah dikunjungi!")

    # --- 4B. SEMUA WARKOP YANG DIKUNJUNGI HARI INI ---
    st.markdown("#### 4B. Semua Warkop yang Dikunjungi Hari Ini")
    if visited_records_map:
        df_4b = pd.DataFrame(list(visited_records_map.values())).sort_values(
            by=["Waktu_Kunjungan", "Kecamatan", "Warkop_LKK"],
            ascending=[False, True, True],
        ).reset_index(drop=True)
        render_toggleable_dataframe(
            format_sales_table(df_4b),
            state_key="view_tbl_rep_visited_warkop",
            title="Tabel Semua Warkop Dikunjungi Hari Ini",
            width="stretch",
            hide_index=True,
        )
        st.info(
            f"📍 **Ringkasan Kunjungan ({target_date_str}):** **{len(df_4b)}** warkop dikunjungi • "
            f"Total Kontak Tim: **{int(df_4b['Jumlah_Kontak_Tim'].sum()):,}** • "
            f"Konsumen Beli: **{int(df_4b['Jumlah_Konsumen_Beli'].sum()):,}** • "
            f"Terjual: **{int(df_4b['Total_Bungkus_Terjual'].sum()):,} bks**"
        )
    else:
        st.info(f"Belum ada warkop yang tercatat dikunjungi pada tanggal {target_date_str}.")
