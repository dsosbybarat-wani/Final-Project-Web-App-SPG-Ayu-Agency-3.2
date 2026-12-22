

def _render_today_team_sales(today: date) -> None:
    st.markdown("---")
    st.markdown("### 📊 Hasil Penjualan Team Hari Ini")
    st.caption(
        "Ringkasan ini hanya mencakup team yang memiliki jadwal aktif hari ini."
    )

    scheduled_slots = get_scheduled_slots_for_date(today)
    scheduled_teams = {}
    for slot in scheduled_slots:
        team_name = str(slot.get("team", "") or "").strip()
        team_key = " ".join(team_name.casefold().split())
        if team_key and team_key not in {"-", "nan", "none"}:
            scheduled_teams.setdefault(team_key, team_name)
    team_names = sorted(scheduled_teams.values(), key=str.casefold)
    if not team_names:
        st.info("Tidak ada team yang terjadwal hari ini.")
        return

    sales = load_admin_dashboard_sales()
    if sales.empty:
        today_sales = sales.copy()
    else:
        today_sales = sales[sales["Tanggal_Date"] == today].copy()
        today_sales["_Team_Key"] = (
            today_sales["Promotor"]
            .fillna("")
            .astype(str)
            .map(lambda name: " ".join(name.casefold().split()))
        )
        today_sales = today_sales[
            today_sales["_Team_Key"].isin(scheduled_teams)
        ].copy()
        today_sales["Team_Hari_Ini"] = today_sales["_Team_Key"].map(
            scheduled_teams
        )

    total_packs = int(today_sales["Jumlah_Bungkus"].sum())
    target_total = 0
    if not today_sales.empty:
        target_groups = (
            today_sales.groupby(
                ["Team_Hari_Ini", "Kota_Kab", "Brand_Rokok"],
                dropna=False,
            )
            .size()
            .reset_index(name="Jumlah_Entry")
        )
        target_groups["Brand_Rokok_Clean"] = target_groups[
            "Brand_Rokok"
        ].apply(clean_brand_target_name)
        target_groups = target_groups.drop_duplicates(
            ["Team_Hari_Ini", "Kota_Kab", "Brand_Rokok_Clean"]
        )
        target_total = int(
            target_groups["Brand_Rokok_Clean"]
            .apply(lambda brand: get_target_for_brand(brand, "target_team", 50))
            .sum()
        )
    achievement = int(total_packs / target_total * 100) if target_total else 0
    range_label = today.strftime("%d-%m-%Y")

    metric_columns = st.columns(4)
    metrics = [
        (f"{total_packs:,} bks", "Omset Hari Ini"),
        (f"{target_total:,} bks", "Target Team Hari Ini"),
        (f"{achievement}%", "Pencapaian Hari Ini"),
        (f"{len(today_sales):,}", "Konsumen Beli Hari Ini"),
    ]
    for column, (value, label) in zip(metric_columns, metrics):
        with column:
            render_dashboard_card(
                f"""
                <div>
                    <div class="card-value">{value}</div>
                    <div class="card-subtext">{range_label}</div>
                </div>""",
                label,
            )

    team_totals = (
        today_sales.groupby("Team_Hari_Ini", as_index=False)
        .agg(
            Jumlah_Bungkus=("Jumlah_Bungkus", "sum"),
            Transaksi=("Jumlah_Bungkus", "size"),
        )
        if not today_sales.empty
        else pd.DataFrame(
            columns=["Team_Hari_Ini", "Jumlah_Bungkus", "Transaksi"]
        )
    )
    team_summary = pd.DataFrame({"Team": team_names}).merge(
        team_totals,
        left_on="Team",
        right_on="Team_Hari_Ini",
        how="left",
    )
    team_summary[["Jumlah_Bungkus", "Transaksi"]] = (
        team_summary[["Jumlah_Bungkus", "Transaksi"]]
        .fillna(0)
        .astype(int)
    )
    st.markdown("#### Ringkasan Penjualan per Team")
    st.dataframe(
        team_summary[["Team", "Jumlah_Bungkus", "Transaksi"]],
        width="stretch",
        hide_index=True,
    )

    st.markdown("#### Grafik Penjualan per Team dan Merek")
    if today_sales.empty:
        st.info("Belum ada transaksi penjualan dari team terjadwal hari ini.")
    else:
        _render_sales_grouped_bar_chart(
            today_sales,
            category_column="Team_Hari_Ini",
            category_label="Team",
            category_order=team_names,
        )


def watch_schedule_files_for_auto_backup() -> None:
    """Backup hanya bila ada perubahan yang belum tersimpan di Supabase."""
    backup_if_files_changed()


def render_admin_today_schedule():
    today = (datetime.utcnow() + timedelta(hours=7)).date()
    st.markdown("## 📅 Jadwal Hari Ini")
    st.caption(f"Jadwal team dan detail penugasan untuk {today.strftime('%d-%m-%Y')}.")
    st.caption(schedule_last_updated_label())
    watch_schedule_files_for_auto_backup()
    render_today_schedule_editor(today)
    watch_schedule_files_for_auto_backup()
    _render_today_team_sales(today)

    if st.button("⬅️ Kembali ke Dashboard", key="btn_back_admin_today"):
        st.session_state["admin_view"] = "Dashboard"
        st.rerun()
    st.stop()
