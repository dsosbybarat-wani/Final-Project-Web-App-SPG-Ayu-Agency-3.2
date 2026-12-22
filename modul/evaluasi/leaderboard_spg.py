

def _is_excluded_evaluation_team(team_name) -> bool:
    """Team yang dikeluarkan dari leaderboard & penilaian SPG (omset maupun target)."""
    label = str(team_name or "").casefold()
    return any(keyword in label for keyword in EXCLUDED_EVALUATION_TEAM_KEYWORDS)


def _custom_week_ending(value):
    parsed = pd.to_datetime(value, errors="coerce")
    if pd.isna(parsed):
        return None
    from operational_calendar import operational_week
    return operational_week(parsed)[1]


def _get_spg_schedule_data():
    shift_days = {}
    shift_targets = {}
    for key, record in load_details().items():
        if not isinstance(record, dict):
            continue
        if _is_excluded_evaluation_team(record.get("team", "")):
            continue
        date_value = record.get("tanggal") or str(key).split("|", 1)[0]
        parsed_date = pd.to_datetime(date_value, errors="coerce")
        if pd.isna(parsed_date):
            continue
        work_date = parsed_date.date()
        week_ending = _custom_week_ending(work_date)
        if week_ending is None:
            continue
        brands = record.get("brands")
        if not isinstance(brands, list) or not brands:
            brands = brands_for_team(record.get("team", ""))
        brand_names = []
        for raw_brand in brands:
            if pd.isna(raw_brand):
                continue
            brand = str(raw_brand).strip()
            if brand and brand.casefold() not in {"-", "nan", "none"}:
                brand_names.append(brand)

        for field in ("spg_1", "spg_2"):
            raw_name = record.get(field, "")
            if pd.isna(raw_name):
                continue
            name = str(raw_name).strip()
            if name.casefold() in {"", "-", "nan", "none"}:
                continue
            spg_key = " ".join(name.casefold().split())
            day_key = (spg_key, work_date)
            shift_days.setdefault(
                day_key,
                {
                    "SPG_Key": spg_key,
                    "Nama_SPG": name,
                    "Minggu_Akhir": week_ending,
                    "Tanggal": work_date,
                },
            )
            for brand in brand_names:
                brand_key = normalize_brand_key(brand)
                target_group = get_brand_target_rule(brand).get("group")
                if target_group == "Black_Siro_Kuro":
                    target_group = "Black_Matcha"
                # Apel & Apel Royal digabung 1 grup (target 50 SPG/hari).
                target_label_key = (
                    f"GRP::{target_group}"
                    if target_group
                    else f"BRD::{brand_key}"
                )
                target_key = (spg_key, work_date, target_label_key)
                try:
                    target_spg = max(
                        0,
                        float(
                            _get_spg_target_for_brand(brand, default_val=25)
                        ),
                    )
                except (TypeError, ValueError):
                    target_spg = 0
                shift_targets[target_key] = max(
                    shift_targets.get(target_key, 0),
                    target_spg,
                )

    shift_day_columns = [
        "SPG_Key",
        "Nama_SPG",
        "Minggu_Akhir",
        "Tanggal",
    ]
    target_columns = ["SPG_Key", "Tanggal", "Target_SPG"]
    if not shift_days:
        scheduled_days = pd.DataFrame(
            columns=[*shift_day_columns, "Target_SPG", "Target_Per_Group"]
        )
        weekly_shifts = pd.DataFrame(
            columns=["Minggu_Akhir", "SPG_Key", "Nama_SPG", "Jumlah_Shift"]
        )
        return scheduled_days, weekly_shifts

    scheduled_days = pd.DataFrame(shift_days.values())
    target_rows = [
        {
            "SPG_Key": spg_key,
            "Tanggal": work_date,
            "Target_Group_Key": target_group_key,
            "Target_SPG": target,
        }
        for (spg_key, work_date, target_group_key), target in shift_targets.items()
    ]
    target_by_day = pd.DataFrame(target_rows, columns=target_columns)
    target_per_group = {}
    target_per_brand = {}
    for row in target_rows:
        day_key = (row["SPG_Key"], row["Tanggal"])
        target_per_group.setdefault(day_key, {})[row["Target_Group_Key"]] = row[
            "Target_SPG"
        ]
        target_key = row["Target_Group_Key"]
        if target_key.startswith("BRD::"):
            target_per_brand.setdefault(day_key, {})[
                target_key.removeprefix("BRD::")
            ] = row["Target_SPG"]
    if not target_by_day.empty:
        target_by_day = target_by_day.groupby(
            ["SPG_Key", "Tanggal"], as_index=False
        )["Target_SPG"].sum()
        scheduled_days = scheduled_days.merge(
            target_by_day,
            on=["SPG_Key", "Tanggal"],
            how="left",
        )
    else:
        scheduled_days["Target_SPG"] = 0
    scheduled_days["Target_SPG"] = scheduled_days["Target_SPG"].fillna(0)
    scheduled_days["Target_Per_Group"] = [
        target_per_group.get((row["SPG_Key"], row["Tanggal"]), {})
        for _, row in scheduled_days.iterrows()
    ]
    scheduled_days["Target_Per_Brand"] = [
        target_per_brand.get((row["SPG_Key"], row["Tanggal"]), {})
        for _, row in scheduled_days.iterrows()
    ]

    weekly_shifts = (
        scheduled_days.groupby(
            ["Minggu_Akhir", "SPG_Key"], as_index=False
        )
        .agg(
            Nama_SPG=("Nama_SPG", "first"),
            Jumlah_Shift=("Tanggal", "nunique"),
        )[["Minggu_Akhir", "SPG_Key", "Nama_SPG", "Jumlah_Shift"]]
    )
    return scheduled_days, weekly_shifts


# Bobot penilaian leaderboard per kata kunci nama team (target kecil -> bobot setengah).
LEADERBOARD_TEAM_WEIGHTS = {"shamrock": 0.5}


def _leaderboard_team_weight(team_name) -> float:
    label = str(team_name or "").casefold()
    for keyword, weight in LEADERBOARD_TEAM_WEIGHTS.items():
        if keyword in label:
            return weight
    return 1.0


def _compute_spg_date_range_leaderboard(
    sales,
    scheduled_days,
    start_date,
    end_date,
    selected_spg_keys=None,
):
    """Leaderboard SPG dengan aturan yang sama seperti Evaluasi Personal › Target per SPG.

    - Berbasis penjualan: hari dihitung hanya bila SPG punya penjualan pada hari itu
      (sampai hari ini; tanggal mendatang tidak dihitung).
    - Target per hari = jumlah target_spg dari grup/brand unik yang dijual hari itu
      (brand satu grup dihitung sekali); brand tanpa aturan memakai default 40.
    - Realisasi = total bungkus SPG pada rentang tanggal (team Forte sudah dikeluarkan).
    Jadwal hanya dipakai untuk tabel "Jumlah Shift SPG per Minggu".
    """
    empty_weekly = pd.DataFrame(
        columns=["Minggu_Akhir", "SPG_Key", "Nama_SPG", "Jumlah_Shift"]
    )
    today = (datetime.utcnow() + timedelta(hours=7)).date()
    if selected_spg_keys is not None:
        selected_spg_keys = set(selected_spg_keys)

    # --- tabel shift per minggu (berbasis jadwal, sampai hari ini) ---
    weekly_shifts = empty_weekly
    if scheduled_days is not None and not scheduled_days.empty:
        selected_days = scheduled_days[
            scheduled_days["Tanggal"].between(start_date, end_date)
            & (scheduled_days["Tanggal"] <= today)
        ].copy()
        if selected_spg_keys is not None:
            selected_days = selected_days[
                selected_days["SPG_Key"].isin(selected_spg_keys)
            ]
        # Jadwal tanpa omset positif diabaikan dalam hitungan shift leaderboard.
        if sales is not None and not sales.empty:
            active = sales.loc[pd.to_numeric(sales["Jumlah_Bungkus"], errors="coerce").fillna(0) > 0,
                               ["SPG_Key", "Tanggal"]].drop_duplicates()
            selected_days = selected_days.merge(active, on=["SPG_Key", "Tanggal"], how="inner")
        else:
            selected_days = selected_days.iloc[0:0]
        if not selected_days.empty:
            weekly_shifts = (
                selected_days.groupby(["Minggu_Akhir", "SPG_Key"], as_index=False)
                .agg(
                    Nama_SPG=("Nama_SPG", "first"),
                    Jumlah_Shift=("Tanggal", "nunique"),
                )[["Minggu_Akhir", "SPG_Key", "Nama_SPG", "Jumlah_Shift"]]
            )

    # --- penilaian berbasis penjualan ---
    if sales is None or sales.empty:
        return pd.DataFrame(), weekly_shifts, pd.DataFrame()
    period_sales = sales[
        sales["Tanggal"].notna()
        & (sales["Tanggal"] >= start_date)
        & (sales["Tanggal"] <= end_date)
        & (sales["Tanggal"] <= today)
    ].copy()
    if selected_spg_keys is not None:
        period_sales = period_sales[period_sales["SPG_Key"].isin(selected_spg_keys)]
    # Hari dihitung hanya jika total bungkus SPG pada hari tersebut positif.
    if not period_sales.empty:
        totals = period_sales.groupby(["SPG_Key", "Tanggal"], as_index=False)["Jumlah_Bungkus"].sum()
        valid = totals.loc[totals["Jumlah_Bungkus"] > 0, ["SPG_Key", "Tanggal"]]
        period_sales = period_sales.merge(valid, on=["SPG_Key", "Tanggal"], how="inner")
    if period_sales.empty:
        return pd.DataFrame(), weekly_shifts, pd.DataFrame()

    if "Promotor" in period_sales.columns:
        period_sales["_Bobot"] = period_sales["Promotor"].map(_leaderboard_team_weight)
    else:
        period_sales["_Bobot"] = 1.0
    period_sales["_Bungkus_W"] = period_sales["Jumlah_Bungkus"] * period_sales["_Bobot"]
    period_sales["_Omset_W"] = period_sales["Omset_Rp"] * period_sales["_Bobot"]

    target_lookup = {}
    for brand in period_sales["Brand_Rokok"].dropna().astype(str).str.strip().unique():
        rule = get_brand_target_rule(brand)
        group = rule.get("group")
        if group == "Black_Siro_Kuro":
            group = "Black_Matcha"
        key = f"GRP::{group}" if group else f"BRD::{normalize_brand_key(brand)}"
        try:
            target = max(0.0, float(_get_spg_target_for_brand(brand, default_val=40)))
        except (TypeError, ValueError):
            target = 0.0
        target_lookup[brand] = (key, target)
    brand_clean = period_sales["Brand_Rokok"].astype(str).str.strip()
    period_sales["_Target_Key"] = brand_clean.map(
        lambda b: target_lookup.get(b, (f"BRD::{b.casefold()}", 0.0))[0]
    )
    period_sales["_Target_Value"] = brand_clean.map(
        lambda b: target_lookup.get(b, ("", 0.0))[1]
    )
    period_sales["_Target_Weighted"] = period_sales["_Target_Value"] * period_sales["_Bobot"]

    per_day_group = (
        period_sales.groupby(["SPG_Key", "Tanggal", "_Target_Key"], as_index=False)[
            ["_Target_Value", "_Target_Weighted"]
        ].max()
    )
    per_day = per_day_group.groupby(["SPG_Key", "Tanggal"], as_index=False)[
        ["_Target_Value", "_Target_Weighted"]
    ].sum()
    scheduled_targets = per_day.groupby("SPG_Key", as_index=False).agg(
        Target_SPG=("_Target_Value", "sum"),
        Target_Dinilai=("_Target_Weighted", "sum"),
        Hari_Berjadwal=("Tanggal", "nunique"),
    )
    sales_totals = period_sales.groupby("SPG_Key", as_index=False).agg(
        Nama_SPG=("Nama_SPG", "first"),
        Minggu_Berjadwal=("Minggu_Akhir", "nunique"),
        Omset_Bungkus=("Jumlah_Bungkus", "sum"),
        Bungkus_Dinilai=("_Bungkus_W", "sum"),
        Omset_Rp=("Omset_Rp", "sum"),
        Konsumen_Beli=("Nama_Konsumen", "count"),
    )
    performance = sales_totals.merge(scheduled_targets, on="SPG_Key", how="left")
    performance["Target_Pencapaian"] = performance["Target_SPG"].fillna(0)
    for column in ("Hari_Berjadwal", "Target_SPG", "Omset_Bungkus", "Omset_Rp", "Konsumen_Beli"):
        performance[column] = performance[column].fillna(0)
    performance["Target_Dinilai"] = performance["Target_Dinilai"].fillna(0)
    # Nilai capaian memakai bobot (Shamrock 0,5); angka target & bungkus yang ditampilkan tetap aktual.
    performance["Pencapaian_Target_Persen"] = (
        performance["Bungkus_Dinilai"]
        .div(performance["Target_Dinilai"].where(performance["Target_Dinilai"] > 0))
        .mul(100)
        .fillna(0)
    )

    # Skor target 40, produktivitas 20, konsistensi 20, kualitas 20.
    ratio = performance["Pencapaian_Target_Persen"].clip(lower=0).div(100).clip(upper=1)
    performance["Poin_Target"] = (40 * ratio).round(2)
    # Produktivitas murni = total bungkus / jumlah hari beromset positif.
    # Pembanding = rata-rata bungkus/hari semua SPG beromset pada periode yang sama.
    # Tidak memakai pencapaian target lagi; nilai maksimal 20.
    performance["Bungkus_Per_Hari"] = (
        pd.to_numeric(performance["Omset_Bungkus"], errors="coerce")
        .div(pd.to_numeric(performance["Hari_Berjadwal"], errors="coerce").where(
            pd.to_numeric(performance["Hari_Berjadwal"], errors="coerce") > 0
        ))).fillna(0)
    produktivitas_rata2 = float(performance.loc[
        performance["Bungkus_Per_Hari"] > 0, "Bungkus_Per_Hari"
    ].mean()) if (performance["Bungkus_Per_Hari"] > 0).any() else 0.0
    performance["Poin_Produktivitas"] = (
        20 * performance["Bungkus_Per_Hari"].div(produktivitas_rata2).clip(upper=1)
        if produktivitas_rata2 > 0 else pd.Series(0.0, index=performance.index)
    ).round(2)
    actual_days = period_sales.groupby(["SPG_Key", "Tanggal"], as_index=False)["Jumlah_Bungkus"].sum()
    day_scores = actual_days.merge(per_day[["SPG_Key", "Tanggal", "_Target_Value"]], on=["SPG_Key", "Tanggal"], how="left")
    day_scores["_Lolos"] = ((day_scores["_Target_Value"] > 0) &
        (day_scores["Jumlah_Bungkus"] >= 0.8 * day_scores["_Target_Value"]))
    consistency = day_scores.groupby("SPG_Key")["_Lolos"].mean()
    performance["Poin_Konsistensi"] = (20 * performance["SPG_Key"].map(consistency).fillna(0)).round(2)
    # Validitas per transaksi: 10 poin data wajib (Range_Umur dan BUMO),
    # 10 poin jarak GPS transaksi ke koordinat MASTER LKK yang tepat.
    # Jika master hilang/ambigu atau koordinat tidak tersedia, GPS belum terverifikasi (0).
    def _present(value):
        return pd.notna(value) and str(value).strip().casefold() not in {
            "", "nan", "none", "null", "-", "belum diisi", "tidak ada", "n/a"
        }

    def _coordinate(value, limit):
        try:
            v = float(str(value).strip().replace(",", "."))
            return v if math.isfinite(v) and -limit <= v <= limit else None
        except (TypeError, ValueError):
            return None

    def _haversine_m(lat1, lon1, lat2, lon2):
        r1, r2 = math.radians(lat1), math.radians(lat2)
        dr = r2 - r1
        dl = math.radians(lon2 - lon1)
        a = math.sin(dr / 2) ** 2 + math.cos(r1) * math.cos(r2) * math.sin(dl / 2) ** 2
        return 6371000.0 * 2 * math.asin(min(1.0, math.sqrt(a)))

    def _key(value):
        return " ".join(str(value).strip().casefold().split()) if _present(value) else ""

    master = load_master_lokasi_excel()
    master_lookup = {}
    if not master.empty and {"Nama Warkop / LKK", "Kecamatan", "Latitude", "Longitude"}.issubset(master.columns):
        for _, m in master.iterrows():
            lat_m = _coordinate(m.get("Latitude"), 90)
            lon_m = _coordinate(m.get("Longitude"), 180)
            if lat_m is None or lon_m is None or (lat_m == 0 and lon_m == 0):
                continue
            k = (_key(m.get("Nama Warkop / LKK")), _key(m.get("Kecamatan")))
            if all(k):
                master_lookup.setdefault(k, set()).add((lat_m, lon_m))

    try:
        pending_lkk = _lkk_pending_lookup()
    except Exception:
        pending_lkk = {}  # no unverified override when Supabase unavailable
    quality_values = []
    for _, tx in period_sales.iterrows():
        age = tx.get("Range_Umur", tx.get("Usia"))
        bumo = tx.get("Rokok_Asal_BUMO")
        required_score = 5.0 * _present(age) + 5.0 * _present(bumo)
        gps_score = 0.0
        tx_lat = _coordinate(tx.get("Latitude"), 90)
        tx_lon = _coordinate(tx.get("Longitude"), 180)
        k = (_key(tx.get("Warkop_LKK")), _key(tx.get("Kecamatan")))
        coords = master_lookup.get(k, set())
        if (tx_lat is not None and tx_lon is not None and
                (tx_lat != 0 or tx_lon != 0) and len(coords) == 1):
            lat_m, lon_m = next(iter(coords))
            distance = _haversine_m(tx_lat, tx_lon, lat_m, lon_m)
            # <=100m penuh; 100-200m turun linear; >200m nol.
            gps_score = 10.0 if distance <= 100 else max(0.0, 10.0 * (200.0 - distance) / 100.0)
        if k in pending_lkk and tx_lat is not None and tx_lon is not None:
            # GPS pending: compare with captured operational point, not possibly incorrect master.
            pending = pending_lkk[k]
            d_pending = _haversine_m(tx_lat, tx_lon, float(pending["latitude"]), float(pending["longitude"]))
            gps_score = 10.0 if d_pending <= 100 else max(0.0, 10.0 * (200.0-d_pending)/100.0)
        quality_values.append(required_score + gps_score)
    quality = pd.Series(quality_values, index=period_sales.index, dtype=float)
    quality_spg = pd.DataFrame({"SPG_Key": period_sales["SPG_Key"], "quality": quality}).groupby("SPG_Key")["quality"].mean()
    performance["Poin_Validitas"] = performance["SPG_Key"].map(quality_spg).fillna(0).round(2)
    performance["Skor_Total"] = performance[["Poin_Target", "Poin_Produktivitas", "Poin_Konsistensi", "Poin_Validitas"]].sum(axis=1).round(2)
    ranking = performance.sort_values(
        ["Skor_Total", "Pencapaian_Target_Persen", "Omset_Bungkus", "Nama_SPG"],
        ascending=[False, False, False, True],
    ).reset_index(drop=True)
    ranking.insert(0, "Peringkat", range(1, len(ranking) + 1))

    # Rincian per SPG per hari (untuk audit target): brand dijual, target hari, bungkus.
    detail = (
        period_sales.groupby(["SPG_Key", "Tanggal"], as_index=False)
        .agg(
            Nama_SPG=("Nama_SPG", "first"),
            Brand_Dijual=(
                "Brand_Rokok",
                lambda v: ", ".join(sorted({str(x).strip() for x in v if str(x).strip()})),
            ),
            Bungkus=("Jumlah_Bungkus", "sum"),
            Bobot=("_Bobot", "min"),
        )
        .merge(
            per_day[["SPG_Key", "Tanggal", "_Target_Value"]].rename(
                columns={"_Target_Value": "Target_Hari"}
            ),
            on=["SPG_Key", "Tanggal"],
            how="left",
        )
        .sort_values(["Nama_SPG", "Tanggal"])
        .reset_index(drop=True)
    )
    return ranking, weekly_shifts, detail


def _build_spg_date_range_leaderboard(
    sales,
    scheduled_days,
    start_date,
    end_date,
    selected_spg_keys=None,
):
    ranking, weekly_shifts, _ = _compute_spg_date_range_leaderboard(
        sales, scheduled_days, start_date, end_date, selected_spg_keys
    )
    return ranking, weekly_shifts


def _build_spg_sales_schedule_crosscheck(
    sales: pd.DataFrame,
    schedule_details: dict,
    schedule_slots: list[dict],
    harga_map: dict | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    sales_columns = [
        "Tanggal",
        "Team",
        "Nama SPG",
        "SPG Terjadwal",
        "Omset (bungkus)",
        "Omset (Rp)",
        "Jumlah Transaksi",
        "Keterangan",
    ]
    scheduled_columns = [
        "Tanggal",
        "Team",
        "Nama SPG",
        "Omset (bungkus)",
        "Omset (Rp)",
        "Jumlah Transaksi",
        "Keterangan",
    ]
    if sales is None or sales.empty:
        sales_work = pd.DataFrame(
            columns=["Tanggal_Date", "Promotor", "Nama_SPG", "Jumlah_Bungkus"]
        )
    else:
        sales_work = sales.copy()

    details_by_assignment = {}
    for assignment_key_value, record in (schedule_details or {}).items():
        if not isinstance(record, dict):
            continue
        date_key = _map_date_key(
            record.get("tanggal") or str(assignment_key_value).split("|", 1)[0]
        )
        key_parts = str(assignment_key_value).split("|")
        city = normalize_text(record.get("kota", ""))
        district = normalize_text(record.get("kecamatan", ""))
        if len(key_parts) >= 3:
            city = city or key_parts[1]
            district = district or key_parts[2]
        if not date_key:
            continue
        details_by_assignment.setdefault(
            (
                date_key,
                _normalize_district_key(city),
                _normalize_district_key(district),
            ),
            record,
        )

    today_key = (datetime.utcnow() + timedelta(hours=7)).strftime("%Y-%m-%d")
    scheduled_roster = {}
    scheduled_team_labels = {}
    for slot in schedule_slots:
        if not isinstance(slot, dict):
            continue
        date_key = _map_date_key(slot.get("tanggal"))
        team = normalize_text(slot.get("team", ""))
        team_key = " ".join(team.casefold().split())
        if not date_key or date_key > today_key or not team_key:
            continue
        roster_key = (team_key, date_key)
        scheduled_team_labels.setdefault(roster_key, team)
        roster_names = scheduled_roster.setdefault(roster_key, {})
        detail = details_by_assignment.get(
            (
                date_key,
                _normalize_district_key(slot.get("kota", "")),
                _normalize_district_key(
                    normalize_text(slot.get("kecamatan", ""))
                ),
            ),
            {},
        )
        for field in ("spg_1", "spg_2"):
            name = normalize_text(detail.get(field, ""))
            name_key = " ".join(name.casefold().split())
            if name_key and name_key not in {"-", "nan", "none"}:
                roster_names.setdefault(name_key, name)

    if "Tanggal_Date" in sales_work.columns:
        sales_work["_Crosscheck_Date"] = sales_work["Tanggal_Date"].map(_map_date_key)
    elif "Tanggal" in sales_work.columns:
        sales_work["_Crosscheck_Date"] = sales_work["Tanggal"].map(_map_date_key)
    elif "Waktu" in sales_work.columns:
        sales_work["_Crosscheck_Date"] = sales_work["Waktu"].map(_map_date_key)
    else:
        sales_work["_Crosscheck_Date"] = ""

    required_columns = {"Promotor", "Nama_SPG", "Jumlah_Bungkus"}
    if not required_columns.issubset(sales_work.columns):
        sales_work = pd.DataFrame(
            columns=[
                "_Crosscheck_Date",
                "Promotor",
                "Nama_SPG",
                "Jumlah_Bungkus",
            ]
        )
    if not sales_work.empty:
        work = sales_work.copy()
    else:
        work = pd.DataFrame(
            columns=[
                "_Crosscheck_Date",
                "Promotor",
                "Nama_SPG",
                "Jumlah_Bungkus",
            ]
        )
    work["_Crosscheck_Team"] = work["Promotor"].map(normalize_text)
    work["_Crosscheck_Team_Key"] = work["_Crosscheck_Team"].map(
        lambda value: " ".join(value.casefold().split())
    )
    spg_source = (
        work["_Nama_SPG_Clean"]
        if "_Nama_SPG_Clean" in work.columns
        else work["Nama_SPG"]
    )
    work["_Crosscheck_SPG"] = spg_source.map(normalize_text)
    work["_Crosscheck_SPG_Key"] = work["_Crosscheck_SPG"].map(
        lambda value: " ".join(value.casefold().split())
    )
    work["_Crosscheck_Bundles"] = pd.to_numeric(
        work.get("Jumlah_Bungkus", 0), errors="coerce"
    ).fillna(0)
    if "Omset_Rp" in work.columns:
        work["_Crosscheck_Revenue"] = pd.to_numeric(
            work["Omset_Rp"], errors="coerce"
        ).fillna(0)
    else:
        active_prices = harga_map if isinstance(harga_map, dict) else load_harga_konsumen()
        work["_Crosscheck_Revenue"] = work.apply(
            lambda row: row["_Crosscheck_Bundles"]
            * get_harga_konsumen_brand(row.get("Brand_Rokok", ""), active_prices),
            axis=1,
        )

    work = work.loc[
        work["_Crosscheck_Date"].ne("")
        & work["_Crosscheck_Team_Key"].ne("")
        & work["_Crosscheck_Bundles"].gt(0)
    ].copy()

    sales_totals = {}
    grouped = work.groupby(
        ["_Crosscheck_Date", "_Crosscheck_Team_Key", "_Crosscheck_SPG_Key"],
        dropna=False,
        sort=False,
    )
    for (date_key, team_key, spg_key), group in grouped:
        sales_totals[(team_key, date_key, spg_key)] = {
            "team": group["_Crosscheck_Team"].iloc[0] or "-",
            "name": group["_Crosscheck_SPG"].iloc[0] or "-",
            "bundles": float(group["_Crosscheck_Bundles"].sum()),
            "revenue": float(group["_Crosscheck_Revenue"].sum()),
            "transactions": int(len(group)),
        }

    sales_mismatch_rows = []
    for (team_key, date_key, spg_key), totals in sales_totals.items():
        roster_key = (team_key, date_key)
        roster = scheduled_roster.get(roster_key)
        if roster is not None and spg_key in roster:
            continue
        sales_mismatch_rows.append(
            {
                "Tanggal": date_key,
                "Team": scheduled_team_labels.get(roster_key, totals["team"]),
                "Nama SPG": totals["name"],
                "SPG Terjadwal": (
                    ", ".join(sorted(roster.values(), key=str.casefold))
                    if roster
                    else "-"
                ),
                "Omset (bungkus)": totals["bundles"],
                "Omset (Rp)": totals["revenue"],
                "Jumlah Transaksi": totals["transactions"],
                "Keterangan": (
                    "Tidak ada jadwal team pada tanggal ini"
                    if roster is None
                    else "Nama SPG penjualan berbeda dari jadwal"
                ),
            }
        )

    scheduled_without_sales_rows = []
    for (team_key, date_key), roster in scheduled_roster.items():
        if date_key >= today_key:
            continue
        for spg_key, name in roster.items():
            if (team_key, date_key, spg_key) in sales_totals:
                continue
            scheduled_without_sales_rows.append(
                {
                    "Tanggal": date_key,
                    "Team": scheduled_team_labels[(team_key, date_key)],
                    "Nama SPG": name,
                    "Omset (bungkus)": 0,
                    "Omset (Rp)": 0,
                    "Jumlah Transaksi": 0,
                    "Keterangan": "Ada di jadwal, belum ada omset",
                }
            )

    def _sorted_result(rows: list[dict], columns: list[str]) -> pd.DataFrame:
        if not rows:
            return pd.DataFrame(columns=columns)
        return (
            pd.DataFrame(rows, columns=columns)
            .sort_values(
                ["Tanggal", "Team", "Nama SPG"],
                ascending=[False, True, True],
            )
            .reset_index(drop=True)
        )

    return (
        _sorted_result(sales_mismatch_rows, sales_columns),
        _sorted_result(scheduled_without_sales_rows, scheduled_columns),
    )


def render_admin_spg_sales_schedule_crosscheck() -> None:
    st.markdown("## 🔎 Cross-check Omset SPG vs Jadwal")
    st.caption(
        "Bandingkan nama SPG yang memiliki omset dengan jadwal team pada tanggal "
        "yang sama, dan temukan SPG terjadwal yang belum memiliki omset."
    )
    try:
        sales_mismatches, scheduled_without_sales = (
            _build_spg_sales_schedule_crosscheck(
                load_admin_dashboard_sales(),
                load_details(),
                get_scheduled_slots_for_date(None),
                load_harga_konsumen(),
            )
        )
    except (OSError, RuntimeError, TypeError, ValueError, KeyError) as exc:
        st.error(f"Gagal melakukan cross-check omset dan jadwal SPG: {exc}")
        return

    if sales_mismatches.empty and scheduled_without_sales.empty:
        st.success("Semua data SPG dan Jadwal nya sudah sesuai")
        return

    if not sales_mismatches.empty:
        st.markdown("### SPG Beromset yang Tidak Cocok dengan Jadwal")
        sales_display = sales_mismatches.copy()
        sales_display["Omset (bungkus)"] = sales_display["Omset (bungkus)"].map(
            format_indonesian_number
        )
        sales_display["Omset (Rp)"] = sales_display["Omset (Rp)"].map(
            lambda value: f"Rp {format_indonesian_number(value)}"
        )
        sales_display["Tanggal"] = sales_display["Tanggal"].map(_map_date_label)
        st.dataframe(sales_display, width="stretch", hide_index=True)
    else:
        st.markdown("### SPG Beromset yang Tidak Cocok dengan Jadwal")
        st.success("Tidak ada SPG beromset yang berbeda dari jadwal.")

    if not scheduled_without_sales.empty:
        st.markdown("### SPG Terjadwal Tanpa Omset")
        schedule_display = scheduled_without_sales.copy()
        schedule_display["Omset (bungkus)"] = schedule_display[
            "Omset (bungkus)"
        ].map(format_indonesian_number)
        schedule_display["Omset (Rp)"] = schedule_display["Omset (Rp)"].map(
            lambda value: f"Rp {format_indonesian_number(value)}"
        )
        schedule_display["Tanggal"] = schedule_display["Tanggal"].map(
            _map_date_label
        )
        st.dataframe(schedule_display, width="stretch", hide_index=True)
    else:
        st.markdown("### SPG Terjadwal Tanpa Omset")
        st.success("Semua SPG terjadwal memiliki omset.")

    revision_dates = sorted(
        set(sales_mismatches["Tanggal"].tolist())
        | set(scheduled_without_sales["Tanggal"].tolist()),
        reverse=True,
    )
    if not revision_dates:
        st.success("Semua data SPG dan Jadwal nya sudah sesuai")
        return

    st.markdown("### Revisi Jadwal Aktif")
    st.caption(
        "Perubahan di bawah ini disimpan ke jadwal aktif dan detail penugasan yang "
        "digunakan menu Jadwal & Shift."
    )
    revision_key = "admin_crosscheck_schedule_revision_date"
    if st.session_state.get(revision_key) not in revision_dates:
        st.session_state[revision_key] = revision_dates[0]
    revision_date_key = st.selectbox(
        "Tanggal jadwal yang akan direvisi",
        options=revision_dates,
        format_func=_map_date_label,
        key=revision_key,
    )
    render_today_schedule_editor(
        date.fromisoformat(revision_date_key),
        show_add_form=False,
        allow_historical_revision=True,
    )


def _build_spg_podium_entries(ranking, photos: dict | None = None) -> list[dict]:
    if ranking is None or ranking.empty:
        return []
    photo_map = photos if isinstance(photos, dict) else load_spg_photos()
    entries = []
    for position, (_, row) in enumerate(ranking.head(3).iterrows(), start=1):
        name = str(row.get("Nama_SPG", "") or "").strip()
        entries.append(
            {
                "position": position,
                "name": name,
                "photo": get_spg_photo_bytes(name, photo_map),
            }
        )
    return entries


def _qualify_spgs_by_shift_average(ranking: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    """Podium: hari beromset harus > rata-rata seluruh SPG dengan omset positif."""
    if ranking is None or ranking.empty:
        return pd.DataFrame() if ranking is None else ranking.copy(), 0.0
    positive = ranking.loc[pd.to_numeric(ranking["Omset_Bungkus"], errors="coerce").fillna(0) > 0].copy()
    if positive.empty:
        return positive, 0.0
    days = pd.to_numeric(positive["Hari_Berjadwal"], errors="coerce").fillna(0)
    avg = float(days.mean())
    result = positive.loc[days > avg].copy().reset_index(drop=True)
    result["Peringkat"] = range(1, len(result) + 1)
    return result, avg


def _spg_score_text(value):
    """Format display only; ranking keeps full-precision scores."""
    try:
        number = float(value)
        return f"{number:.2f}".replace(".", ",") if pd.notna(number) else "-"
    except (TypeError, ValueError):
        return "-"


def _render_all_spg_score_cards(full_ranking, podium_ranking):
    """Hidden by default, all evaluated SPGs including non-podium-eligible."""
    if full_ranking.empty:
        return
    st.markdown("### 🏅 Detail Poin Seluruh SPG")
    with st.expander("👁️ View / Unview Kartu Penilaian Seluruh SPG", expanded=False):
        st.caption("Setiap kartu menampilkan bobot maksimal dan poin aktual. Syarat podium: hari beromset di atas rata-rata seluruh SPG beromset.")
        eligible = set(podium_ranking["SPG_Key"].astype(str)) if not podium_ranking.empty else set()
        count = len(full_ranking)
        page_size = 12
        pages = (count + page_size - 1) // page_size
        page = st.selectbox("Halaman kartu SPG", range(1, pages + 1), format_func=lambda x: f"Halaman {x} dari {pages}", key="spg_score_card_page") if pages > 1 else 1
        subset = full_ranking.iloc[(page - 1) * page_size:page * page_size]
        for offset in range(0, len(subset), 3):
            columns = st.columns(3)
            for col, (_, row) in zip(columns, subset.iloc[offset:offset + 3].iterrows()):
                name = escape(str(row.get("Nama_SPG", "-")))
                allowed = str(row.get("SPG_Key", "")) in eligible
                status = "✅ Memenuhi syarat podium" if allowed else "ℹ️ Belum memenuhi syarat podium"
                items = [("Target", "Poin_Target", 40), ("Produktivitas", "Poin_Produktivitas", 20),
                         ("Konsistensi", "Poin_Konsistensi", 20), ("Validitas", "Poin_Validitas", 20)]
                lines = "".join(f"<div style='display:flex;justify-content:space-between;padding:5px 0;border-bottom:1px solid #e5e7eb'><span>{label} / {maximum}</span><b>{_spg_score_text(row.get(key))}</b></div>" for label, key, maximum in items)
                html = ("<div style='border:1px solid #d0d5dd;border-radius:16px;padding:16px;background:#fff;margin:6px 0 14px'>"
                        f"<div style='font-size:1.1rem;font-weight:750;color:#172033'>{name}</div>"
                        f"<div style='color:#667085;font-size:.82rem;margin:4px 0'>{status}</div>"
                        f"<div style='font-size:1.4rem;font-weight:800;color:#175cd3;margin:10px 0'>Skor {_spg_score_text(row.get('Skor_Total'))} / 100</div>"
                        f"{lines}</div>")
                with col:
                    st.markdown(html, unsafe_allow_html=True)


def _render_spg_leaderboard_podium(ranking):
    st.markdown(
        """
        <style>
        .spg-podium-card {
            min-height: 100%;
            padding: 0.75rem;
            border: 1px solid;
            border-radius: 17px;
            box-shadow: 0 8px 20px rgba(22, 34, 51, 0.07);
        }
        .spg-podium-card.rank-1 {
            border-color: #d7bd55;
            background: linear-gradient(145deg, #fffbea, #fff3c9);
        }
        .spg-podium-card.rank-2 {
            border-color: #c8d0dc;
            background: linear-gradient(145deg, #fbfcfe, #edf1f7);
        }
        .spg-podium-card.rank-3 {
            border-color: #e2a06b;
            background: linear-gradient(145deg, #fff8f1, #ffead8);
        }
        .spg-podium-badge {
            display: inline-block;
            margin-bottom: 0.45rem;
            padding: 0.2rem 0.5rem;
            border-radius: 999px;
            background: #182033;
            color: #fff;
            font-size: 0.65rem;
            font-weight: 750;
        }
        .spg-podium-name {
            margin: 0 0 0.55rem;
            color: #172033;
            font-size: 0.9rem;
            font-weight: 750;
            overflow-wrap: anywhere;
        }
        .spg-podium-metrics {
            display: grid;
            grid-template-columns: minmax(0, 1fr);
            gap: 0.45rem;
        }
        .spg-podium-metric span {
            display: block;
            color: #667085;
            font-size: 0.65rem;
            line-height: 1.25;
        }
        .spg-podium-metric strong {
            display: block;
            margin-top: 0.1rem;
            color: #101828;
            font-size: 0.82rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    medals = ["🥇", "🥈", "🥉"]
    podium_entries = _build_spg_podium_entries(ranking)
    rank_columns = st.columns(3)
    for position, (rank_column, podium_entry) in enumerate(
        zip(rank_columns, podium_entries)
    ):
        entry = ranking.iloc[position]
        name = escape(podium_entry["name"])
        metrics = [("Skor Total (maks. 100)", _spg_score_text(entry.get("Skor_Total"))),
                   ("Poin Target (maks. 40)", _spg_score_text(entry.get("Poin_Target"))),
                   ("Poin Produktivitas (maks. 20)", _spg_score_text(entry.get("Poin_Produktivitas"))),
                   ("Poin Konsistensi (maks. 20)", _spg_score_text(entry.get("Poin_Konsistensi"))),
                   ("Poin Validitas (maks. 20)", _spg_score_text(entry.get("Poin_Validitas")))]
        metric_markup = "".join(
            "<div class='spg-podium-metric'>"
            f"<span>{label}</span><strong>{value}</strong></div>"
            for label, value in metrics
        )
        card = (
            f"<div class='spg-podium-card rank-{position + 1}'>"
            f"<div class='spg-podium-badge'>{medals[position]} JUARA {position + 1}</div>"
            f"<div class='spg-podium-name'>{name}</div>"
            f"<div class='spg-podium-metrics'>{metric_markup}</div>"
            "</div>"
        )
        with rank_column:
            photo_column, details_column = st.columns([0.65, 1.35])
            with photo_column:
                if podium_entry["photo"]:
                    st.image(
                        podium_entry["photo"],
                        width=95,
                    )
                else:
                    st.markdown("👤 **Foto belum diunggah**")
            with details_column:
                st.markdown(card, unsafe_allow_html=True)


def _prepare_spg_leaderboard_sales(sales: pd.DataFrame) -> pd.DataFrame:
    if sales is None or sales.empty:
        return pd.DataFrame(
            columns=[
                "Minggu_Akhir",
                "Tanggal",
                "Nama_SPG",
                "SPG_Key",
                "Jumlah_Bungkus",
                "Omset_Rp",
                "Nama_Konsumen",
            ]
        )
    prepared = sales.copy()
    if "Promotor" in prepared.columns:
        prepared = prepared[
            ~prepared["Promotor"].map(_is_excluded_evaluation_team)
        ].copy()
    prepared["Nama_SPG"] = prepared["_Nama_SPG_Clean"]
    prepared["Tanggal"] = prepared["Tanggal_Date"]
    prepared = _apply_historical_price(prepared)
    return prepared[
        prepared["Minggu_Akhir"].notna()
        & ~prepared["SPG_Key"].isin({"", "-", "nan", "none"})
    ].copy()


def _previous_calendar_month_range(reference_date: date) -> tuple[date, date]:
    this_month_start = reference_date.replace(day=1)
    previous_month_end = this_month_start - timedelta(days=1)
    previous_month_start = previous_month_end.replace(day=1)
    return previous_month_start, previous_month_end


def _spg_of_month_performance_label(reference_date: date) -> str:
    period_start, _ = _previous_calendar_month_range(reference_date)
    return f"{BUDGET_MONTH_NAMES[period_start.month - 1]} {period_start.year}"


def _derive_spg_of_the_month_winner(
    sales: pd.DataFrame,
    scheduled_days: pd.DataFrame,
    reference_date: date,
) -> dict | None:
    period_start, period_end = _previous_calendar_month_range(reference_date)
    ranking, _ = _build_spg_date_range_leaderboard(
        sales,
        scheduled_days,
        period_start,
        period_end,
    )
    qualified, average_shifts = _qualify_spgs_by_shift_average(ranking)
    if qualified.empty:
        return None
    winner = qualified.iloc[0]
    return {
        "name": str(winner["Nama_SPG"]),
        "spg_key": str(winner["SPG_Key"]),
        "rank": 1,
        "previous_period_start": period_start.isoformat(),
        "previous_period_end": period_end.isoformat(),
        "shift_days": int(winner["Hari_Berjadwal"]),
        "average_shift_days": average_shifts,
        "achievement_percent": float(winner["Pencapaian_Target_Persen"]),
        "omset_bungkus": float(winner["Omset_Bungkus"]),
        "consumer_count": int(winner["Konsumen_Beli"]),
    }


def get_spg_of_the_month_winner(reference_date: date | None = None) -> dict | None:
    today = reference_date or (datetime.utcnow() + timedelta(hours=7)).date()
    current_month = today.strftime("%Y-%m")
    saved = _read_json_safe(SPG_OF_MONTH_FILE)
    if isinstance(saved, dict) and saved.get("month") == current_month:
        winner = saved.get("winner")
        return winner if isinstance(winner, dict) else None

    sales = _prepare_spg_leaderboard_sales(load_admin_dashboard_sales())
    scheduled_days, _ = _get_spg_schedule_data()
    winner = _derive_spg_of_the_month_winner(sales, scheduled_days, today)
    if winner is None:
        return None
    write_json_atomic(
        SPG_OF_MONTH_FILE,
        {"month": current_month, "winner": winner},
    )
    trigger_auto_supabase_backup("SPG of The Month")
    return winner


def render_spg_of_the_month_banner() -> None:
    today = (datetime.utcnow() + timedelta(hours=7)).date()
    winner = get_spg_of_the_month_winner(today)
    if not winner:
        st.info(
            "SPG of The Month belum tersedia: belum ada hasil leaderboard "
            "yang memenuhi syarat untuk bulan sebelumnya."
        )
        return

    month_label = _spg_of_month_performance_label(today)
    image = get_spg_photo_bytes(winner["name"])
    with st.container(border=True):
        image_column, detail_column = st.columns([0.25, 0.75])
        with image_column:
            if image:
                st.image(image, width=180)
            else:
                st.markdown("## 👤")
                st.caption("Foto belum diunggah")
        with detail_column:
            st.markdown(f"### 🏆 SPG of The Month · {month_label}")
            st.markdown(f"## {escape(winner['name'])}")
            st.caption(
                f"Peringkat berdasarkan leaderboard {month_label} "
                f"({winner['previous_period_start']} s.d. "
                f"{winner['previous_period_end']}); hanya SPG dengan hari "
                f"berjadwal di atas rata-rata {winner['average_shift_days']:.2f} "
                f"hari yang memenuhi syarat. Juara terpilih: "
                f"{winner['shift_days']} hari."
            )


def render_admin_spg_leaderboard():
    st.markdown("## 🏆 Leaderboard SPG")
    st.caption(
        "Pencapaian dihitung dari total bungkus terjual ÷ total target SPG "
        "pada hari SPG berjualan sampai hari ini (sama dengan Evaluasi Personal › "
        "Target per SPG). Hari tanpa penjualan dan tanggal mendatang tidak dihitung. "
        "Target per hari = jumlah target brand/grup yang dijual; grup merek yang "
        "sama dihitung satu kali per SPG per hari. Team Forte tidak dinilai."
    )

    sales = _prepare_spg_leaderboard_sales(load_admin_dashboard_sales())

    scheduled_days, _ = _get_spg_schedule_data()
    available_dates = pd.concat(
        [
            sales["Tanggal"],
            scheduled_days["Tanggal"],
        ],
        ignore_index=True,
    ).dropna()
    today = (datetime.utcnow() + timedelta(hours=7)).date()
    default_start = available_dates.min() if not available_dates.empty else today
    default_end = available_dates.max() if not available_dates.empty else today
    st.markdown("### Filter Tanggal")
    selected_start, selected_end, _ = _render_admin_date_range_filter(
        "admin_spg_leaderboard",
        default_start=default_start,
        default_end=default_end,
    )
    selected_spg_keys = _render_spg_name_filter(sales, scheduled_days)
    st.caption(
        f"Periode leaderboard: {selected_start.strftime('%d-%m-%Y')} – "
        f"{selected_end.strftime('%d-%m-%Y')}."
    )

    all_ranking, all_weekly_shifts, detail_harian = _compute_spg_date_range_leaderboard(
        sales,
        scheduled_days,
        selected_start,
        selected_end,
    )
    ranking, average_shift_days = _qualify_spgs_by_shift_average(all_ranking)
    if selected_spg_keys is not None:
        ranking = ranking[ranking["SPG_Key"].isin(selected_spg_keys)].reset_index(
            drop=True
        )
        weekly_shifts = all_weekly_shifts[
            all_weekly_shifts["SPG_Key"].isin(selected_spg_keys)
        ].copy()
    else:
        weekly_shifts = all_weekly_shifts
    st.caption(
        "Podium peringkat 1-3 hanya untuk SPG dengan hari beromset DI ATAS "
        f"rata-rata seluruh SPG beromset ({average_shift_days:.2f} hari). "
        "Jadwal tanpa omset diabaikan. Bobot: target 40%, produktivitas 20%, "
        "konsistensi 20%, validitas laporan 20%."
    )

    if ranking.empty:
        if selected_start == today and selected_end == today:
            st.info("Belum ada data untuk hari ini.")
        else:
            st.info(
                "Belum ada SPG dengan hari beromset di atas rata-rata seluruh SPG pada periode ini."
            )
    else:
        st.markdown("### 🏆 Peringkat SPG")
        if selected_spg_keys is None:
            _render_spg_leaderboard_podium(ranking)
        else:
            st.caption("Podium foto ditampilkan saat filter SPG adalah Semua SPG.")

        st.markdown("### Capaian Teratas")
        summary_metrics = [
            (
                "Pencapaian Tertinggi",
                "Pencapaian_Target_Persen",
                "percent",
            ),
            (
                "Total Omset Tertinggi",
                "Omset_Rp",
                "currency",
            ),
            (
                "Total Konsumen Beli Terbanyak",
                "Konsumen_Beli",
                "number",
            ),
        ]
        summary_columns = st.columns(3)
        for column, (label, metric, value_type) in zip(
            summary_columns, summary_metrics
        ):
            leader = ranking.loc[ranking[metric].idxmax()]
            value = format_indonesian_number(leader[metric])
            if value_type == "percent":
                value = f"{value}%"
            elif value_type == "currency":
                value = f"Rp {value}"
            card_content = (
                f"<div><div class='card-value'>{value}</div>"
                f"<div class='card-subtext'>👑 {escape(str(leader['Nama_SPG']))}"
                "</div></div>"
            )
            with column:
                render_dashboard_card(card_content, label)

    # Daftar lengkap menampilkan SEMUA SPG berjadwal (bukan hanya yang lolos syarat
    # rata-rata hari untuk podium/peringkat), agar sama dengan rekap omset & hari kerja.
    full_ranking = all_ranking.copy()
    if selected_spg_keys is not None and not full_ranking.empty:
        full_ranking = full_ranking[
            full_ranking["SPG_Key"].isin(selected_spg_keys)
        ].reset_index(drop=True)
    if not full_ranking.empty:
        full_ranking["Selisih_Target"] = (
            full_ranking["Omset_Bungkus"] - full_ranking["Target_Pencapaian"]
        )
        full_ranking["Rata2_Bungkus_Per_Hari"] = (
            full_ranking["Omset_Bungkus"]
            .div(full_ranking["Hari_Berjadwal"].where(full_ranking["Hari_Berjadwal"] > 0))
            .round(0)
            .fillna(0)
            .astype(int)
        )

    if not full_ranking.empty:
        st.markdown("### Daftar Lengkap Penilaian SPG")
        st.caption(
            "Pencapaian = total bungkus terjual ÷ total target SPG pada rentang "
            "tanggal terpilih, dengan aturan yang sama seperti Evaluasi Personal › "
            "Target per SPG: hanya hari SPG berjualan (sampai hari ini) yang "
            "dihitung; target grup brand yang sama tidak digandakan dalam satu hari. "
            "Hari Berjadwal = jumlah hari SPG berjualan. Team LA Bold Shamrock "
            "dinilai berbobot 0,5 hanya pada nilai Pencapaian; target dan bungkus "
            "tetap ditampilkan apa adanya."
        )
        complete_ranking = full_ranking[
            [
                "Peringkat",
                "Nama_SPG",
                "Skor_Total",
                "Poin_Target",
                "Poin_Produktivitas",
                "Poin_Konsistensi",
                "Poin_Validitas",
                "Omset_Bungkus",
                "Target_Pencapaian",
                "Selisih_Target",
                "Omset_Rp",
                "Konsumen_Beli",
                "Hari_Berjadwal",
                "Rata2_Bungkus_Per_Hari",
                "Pencapaian_Target_Persen",
            ]
        ].rename(
            columns={
                "Nama_SPG": "Nama SPG",
                "Skor_Total": "Skor Total",
                "Poin_Target": "Poin Target",
                "Poin_Produktivitas": "Poin Produktivitas",
                "Poin_Konsistensi": "Poin Konsistensi",
                "Poin_Validitas": "Poin Validitas",
                "Selisih_Target": "Selisih Target",
                "Rata2_Bungkus_Per_Hari": "Rata2 Bungkus / Hari",
                "Omset_Bungkus": "Total Bungkus",
                "Target_Pencapaian": "Total Target SPG",
                "Omset_Rp": "Total Omset",
                "Konsumen_Beli": "Total Konsumen Beli",
                "Hari_Berjadwal": "Hari Berjadwal",
                "Pencapaian_Target_Persen": "Pencapaian",
            }
        )
        # Hanya format tabel: nilai asli tetap dipakai untuk sorting/podium.
        for score_column in (
            "Skor Total", "Poin Target", "Poin Produktivitas",
            "Poin Konsistensi", "Poin Validitas",
        ):
            complete_ranking[score_column] = pd.to_numeric(
                complete_ranking[score_column], errors="coerce"
            ).map(lambda value: f"{value:.2f}".replace(".", ",") if pd.notna(value) else "-")
        complete_ranking["Pencapaian"] = complete_ranking["Pencapaian"].apply(
            lambda value: f"{format_indonesian_number(value)}%"
        )
        complete_ranking["Total Omset"] = complete_ranking["Total Omset"].apply(
            lambda value: f"Rp {format_indonesian_number(value)}"
        )
        render_toggleable_dataframe(
            format_sales_table(
                complete_ranking,
                columns=[
                    "Total Bungkus",
                    "Total Target SPG",
                    "Selisih Target",
                    "Total Konsumen Beli",
                    "Hari Berjadwal",
                ],
            ),
            state_key="view_tbl_lb_spg_ranking",
            title="Tabel Peringkat Leaderboard SPG",
            width="stretch",
            hide_index=True,
        )

    _render_all_spg_score_cards(full_ranking, ranking)

    if isinstance(detail_harian, pd.DataFrame) and not detail_harian.empty:
        if selected_spg_keys is not None:
            detail_harian = detail_harian[
                detail_harian["SPG_Key"].isin(selected_spg_keys)
            ]
        with st.expander("🔎 Rincian Target & Hari per SPG (untuk cek angka)"):
            st.caption(
                "Setiap baris = 1 hari SPG berjualan. Target hari = jumlah target grup/brand "
                "yang dijual hari itu. Total per SPG = jumlah baris di sini."
            )
            detail_view = detail_harian.copy()
            detail_view["Tanggal"] = detail_view["Tanggal"].apply(
                lambda d: d.strftime("%d-%m-%Y") if hasattr(d, "strftime") else d
            )
            st.dataframe(
                detail_view[["Nama_SPG", "Tanggal", "Brand_Dijual", "Bobot", "Target_Hari", "Bungkus"]],
                width="stretch",
                hide_index=True,
            )

    st.markdown("### Jumlah Shift SPG per Minggu")
    st.caption(
        "Satu shift dihitung satu kali per SPG per tanggal jadwal, meskipun "
        "SPG tercatat di beberapa sektor atau merek."
    )
    if weekly_shifts.empty:
        st.info("Belum ada shift SPG yang tercatat pada periode ini.")
    else:
        weekly_shifts = weekly_shifts.copy()
        weekly_shifts["Periode_Minggu"] = weekly_shifts["Minggu_Akhir"].apply(
            lambda week_end: (
                f"{(week_end - timedelta(days=6)).strftime('%d-%m-%Y')} – "
                f"{week_end.strftime('%d-%m-%Y')}"
            )
        )
        weekly_shifts = weekly_shifts.sort_values(
            ["Minggu_Akhir", "Jumlah_Shift", "Nama_SPG"],
            ascending=[False, False, True],
        ).reset_index(drop=True)
        render_toggleable_dataframe(
            format_sales_table(
                weekly_shifts[
                    ["Periode_Minggu", "Nama_SPG", "Jumlah_Shift"]
                ],
                columns=["Jumlah_Shift"],
            ),
            state_key="view_tbl_lb_spg_weekly_shifts",
            title="Tabel Jumlah Shift SPG per Minggu",
            width="stretch",
            hide_index=True,
        )

    if st.button("⬅️ Kembali ke Dashboard", key="btn_back_admin_spg_leaderboard"):
        st.session_state["admin_view"] = "Dashboard"
        st.rerun()
