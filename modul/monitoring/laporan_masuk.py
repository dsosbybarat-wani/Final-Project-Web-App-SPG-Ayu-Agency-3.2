
# ====================================================
# ADMIN: PEMERIKSAAN DAN PENGELOLAAN LAPORAN MASUK
# ====================================================
# Source: pages/admin/records.py
def _row_snapshot(row):
    return tuple("" if pd.isna(value) else str(value) for value in row.tolist())


def _apply_record_edit(dataframe, row_index, edited_row):
    updated = dataframe.copy()
    for column in dataframe.columns:
        updated.at[row_index, column] = edited_row[column]
    return updated


def _delete_record(dataframe, row_index, expected_snapshot):
    if row_index not in dataframe.index:
        return None
    if _row_snapshot(dataframe.loc[row_index]) != expected_snapshot:
        return None
    return dataframe.drop(index=row_index).reset_index(drop=True)


def _record_label(dataframe, row_index, columns):
    row = dataframe.loc[row_index]
    details = [
        str(row.get(column, "")).strip()
        for column in columns
        if str(row.get(column, "")).strip()
    ]
    return f"Baris {row_index + 1} · {' · '.join(details)}"


def _filter_sales_records(
    dataframe,
    selected_date=None,
    selected_team=None,
    recent_days=None,
    today=None,
):
    filtered = dataframe
    if recent_days is not None:
        if "Waktu" not in filtered.columns:
            return filtered.iloc[0:0]
        current_date = today or (datetime.utcnow() + timedelta(hours=7)).date()
        first_date = current_date - timedelta(days=max(int(recent_days), 1) - 1)
        timestamps = _parse_waktu_series(filtered["Waktu"])
        transaction_dates = timestamps.dt.date
        filtered = filtered.loc[
            transaction_dates.between(first_date, current_date)
        ]
    if selected_date and selected_date != "Semua tanggal" and "Waktu" in filtered.columns:
        timestamps = _parse_waktu_series(filtered["Waktu"])
        filtered = filtered.loc[
            timestamps.dt.strftime("%Y-%m-%d") == selected_date
        ]
    if selected_team and selected_team != "Semua team" and "Promotor" in filtered.columns:
        filtered = filtered.loc[
            filtered["Promotor"].fillna("").astype(str).str.strip() == selected_team
        ]
    return filtered


def _render_record_manager(
    title,
    key,
    load_records,
    save_records,
    label_columns,
    filter_sales=False,
):
    records = load_records().reset_index(drop=True)
    if records.empty:
        st.info("Belum ada data untuk dikelola.")
        return

    filtered_records = records
    if filter_sales:
        filtered_records = _filter_sales_records(records, recent_days=7)
        if filtered_records.empty:
            st.info("Tidak ada transaksi SPG dalam 7 hari terakhir.")
            return

        date_options = []
        if "Waktu" in filtered_records.columns:
            timestamps = _parse_waktu_series(filtered_records["Waktu"])
            date_options = sorted(
                timestamps.dropna().dt.strftime("%Y-%m-%d").unique().tolist(),
                reverse=True,
            )
        team_options = (
            sorted(
                filtered_records["Promotor"]
                .dropna()
                .astype(str)
                .str.strip()
                .loc[lambda values: values.ne("")]
                .unique()
                .tolist(),
                key=str.casefold,
            )
            if "Promotor" in records.columns
            else []
        )
        date_filter_key = f"{key}_date_filter"
        team_filter_key = f"{key}_team_filter"
        if st.session_state.get(date_filter_key) not in [
            "Semua tanggal",
            *date_options,
        ]:
            st.session_state.pop(date_filter_key, None)
        if st.session_state.get(team_filter_key) not in [
            "Semua team",
            *team_options,
        ]:
            st.session_state.pop(team_filter_key, None)
        date_col, team_col = st.columns(2)
        with date_col:
            selected_date = st.selectbox(
                "Filter tanggal transaksi",
                options=["Semua tanggal", *date_options],
                format_func=lambda value: (
                    value
                    if value == "Semua tanggal"
                    else date.fromisoformat(value).strftime("%d-%m-%Y")
                ),
                key=date_filter_key,
            )
        with team_col:
            selected_team = st.selectbox(
                "Filter team",
                options=["Semua team", *team_options],
                key=team_filter_key,
            )
        filtered_records = _filter_sales_records(
            records,
            selected_date=selected_date,
            selected_team=selected_team,
            recent_days=7,
        )

    search = st.text_input(
        "Cari data",
        key=f"{key}_search",
        placeholder="Cari tanggal, team, SPG, merek, atau informasi lainnya",
    )
    if search.strip():
        matches = records.astype(str).apply(
            lambda column: column.str.contains(search.strip(), case=False, regex=False)
        )
        search_records = records[matches.any(axis=1)]
        filtered_records = filtered_records.loc[
            filtered_records.index.intersection(search_records.index)
        ]

    if filtered_records.empty:
        st.info("Tidak ada data yang cocok dengan pencarian.")
        return

    st.caption(f"{len(filtered_records)} data ditemukan. Pilih satu data untuk diedit atau dihapus.")
    paged_records = paginate_dataframe(filtered_records, f"{key}_records")
    selection_key = f"{key}_selected"
    if st.session_state.get(selection_key) not in paged_records.index:
        st.session_state.pop(selection_key, None)
    selected_index = st.selectbox(
        "Pilih data",
        options=paged_records.index.tolist(),
        format_func=lambda index: _record_label(records, index, label_columns),
        key=selection_key,
    )
    st.dataframe(paged_records, width="stretch", hide_index=True)

    pending_key = f"{key}_pending_delete"
    selected_row = records.loc[selected_index]
    selected_snapshot = _row_snapshot(selected_row)
    with st.form(key=f"{key}_edit_form_{selected_index}"):
        edited = st.data_editor(
            records.loc[[selected_index], records.columns],
            hide_index=True,
            num_rows="fixed",
            width="stretch",
            key=f"{key}_editor_{selected_index}",
        )
        save_clicked = st.form_submit_button("💾 Simpan perubahan", type="primary")

    if save_clicked:
        if len(edited) != 1:
            st.error("Perubahan tidak disimpan karena baris yang diedit tidak valid.")
        else:
            updated = _apply_record_edit(records, selected_index, edited.iloc[0])
            save_records(updated)
            st.success(f"Perubahan pada {title.lower()} berhasil disimpan.")
            st.rerun()

    if st.button("🗑️ Hapus data terpilih", key=f"{key}_delete_{selected_index}"):
        st.session_state[pending_key] = {
            "row_index": selected_index,
            "snapshot": selected_snapshot,
            "label": _record_label(records, selected_index, label_columns),
        }

    pending_delete = st.session_state.get(pending_key)
    if pending_delete:
        st.warning(f"Yakin ingin menghapus permanen: **{pending_delete['label']}**?")
        confirm_col, cancel_col = st.columns(2)
        with confirm_col:
            confirm_delete = st.button(
                "Ya, hapus permanen",
                type="primary",
                key=f"{key}_confirm_delete",
            )
        with cancel_col:
            cancel_delete = st.button("Batalkan", key=f"{key}_cancel_delete")

        if cancel_delete:
            del st.session_state[pending_key]
            st.rerun()
        if confirm_delete:
            latest_records = load_records().reset_index(drop=True)
            reduced_records = _delete_record(
                latest_records,
                pending_delete["row_index"],
                pending_delete["snapshot"],
            )
            if reduced_records is None:
                del st.session_state[pending_key]
                st.error("Data sudah berubah sejak dipilih. Muat ulang lalu pilih kembali.")
            else:
                save_records(reduced_records)
                del st.session_state[pending_key]
                st.success(f"{title} berhasil dihapus.")
                st.rerun()


def render_admin_records():
    st.markdown("## 🧾 Edit & Hapus Transaksi dan Laporan")
    st.caption("Pilih data untuk memperbarui isinya atau menghapusnya secara permanen.")

    spg_tab, supervisi_tab = st.tabs(["Transaksi Penjualan SPG", "Laporan Supervisi"])
    with spg_tab:
        st.markdown("#### Transaksi Penjualan SPG")
        st.caption("Daftar edit hanya menampilkan transaksi dari 7 hari terakhir.")
        _render_record_manager(
            "transaksi penjualan SPG",
            "admin_spg_records",
            load_database,
            save_database,
            ["Waktu", "Promotor", "Nama_SPG", "Brand_Rokok", "Nama_Konsumen"],
            filter_sales=True,
        )

    with supervisi_tab:
        st.markdown("#### Laporan Supervisi")
        _render_record_manager(
            "laporan supervisi",
            "admin_supervisi_records",
            load_supervisi_database,
            save_supervisi_database,
            ["Waktu", "Promotor", "Kecamatan", "Warkop_LKK"],
        )

    st.stop()
