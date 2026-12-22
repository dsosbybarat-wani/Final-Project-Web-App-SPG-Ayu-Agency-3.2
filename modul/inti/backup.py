

def get_google_sheet_backup_token():
    try:
        token = st.secrets.get(
            "GOOGLE_SHEET_TOKEN",
            os.environ.get("GOOGLE_SHEET_TOKEN", ""),
        )
    except FileNotFoundError:
        token = os.environ.get("GOOGLE_SHEET_TOKEN", "")
    return str(token or "").strip()


def _snapshot_fingerprint(snapshot: dict) -> str:
    payload = {
        key: value for key, value in snapshot.items() if key != "snapshot_sha256"
    }
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=google_json_default,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def validate_supabase_snapshot(snapshot: dict) -> bool:
    if not isinstance(snapshot, dict) or snapshot.get("backup_version") != 1:
        raise RuntimeError("Versi backup Supabase tidak didukung.")
    fingerprint = snapshot.get("snapshot_sha256")
    if fingerprint is not None:
        if not isinstance(fingerprint, str) or not hmac.compare_digest(
            fingerprint, _snapshot_fingerprint(snapshot)
        ):
            raise RuntimeError(
                "Fingerprint backup Supabase tidak cocok; snapshot rusak."
            )
    return True


def _seal_supabase_snapshot(snapshot: dict) -> dict:
    sealed = {key: value for key, value in snapshot.items() if key != "snapshot_sha256"}
    sealed["snapshot_sha256"] = _snapshot_fingerprint(sealed)
    return sealed


def _read_geojson_snapshot_files() -> dict:
    directory = "geojson_by_kecamatan"
    if not os.path.isdir(directory):
        return {}
    files = {}
    for filename in sorted(os.listdir(directory)):
        if not filename.lower().endswith(".geojson"):
            continue
        path = os.path.join(directory, filename)
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as geojson_file:
                files[filename] = geojson_file.read()
    return files


def load_supabase_backup_data(include_warkop_data: bool = True):
    datasets = {
        "rekap_laporan": df_to_sheet_rows(load_database()),
        "rekap_supervisi": df_to_sheet_rows(load_supervisi_database()),
        "jadwal_spg": df_to_sheet_rows(load_jadwal_spg()),
    }
    if include_warkop_data:
        datasets["master_warkop"] = df_to_sheet_rows(load_master_lokasi_excel())

    master_bumo = None
    if os.path.exists(MASTER_BUMO_FILE):
        master_bumo = df_to_sheet_rows(
            _cached_read_excel(MASTER_BUMO_FILE, _file_mtime(MASTER_BUMO_FILE))
        )

    team_names = _read_json_safe(MASTER_TEAM_NAME_FILE)
    if not isinstance(team_names, dict):
        scheduled_teams = get_schedule_team_names()[:20]
        team_names = {
            f"Team SPG {index}": (
                scheduled_teams[index - 1]
                if index <= len(scheduled_teams)
                else f"Team SPG {index}"
            )
            for index in range(1, 21)
        }
    else:
        team_names = {
            f"Team SPG {index}": str(
                team_names.get(f"Team SPG {index}", f"Team SPG {index}")
            ).strip()
            for index in range(1, 21)
        }

    snapshot = {
        "backup_version": 1,
        # Waktu data dibaca; dipakai untuk memutar ulang transaksi yang lebih baru.
        "captured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "datasets": datasets,
        "master_data": {
            "nama_spg": load_master_spgs(),
            "foto_spg": _read_json_safe(MASTER_SPG_PHOTOS_FILE) or {},
            "spg_of_the_month": _read_json_safe(SPG_OF_MONTH_FILE),
            "nama_supervisi": load_master_supervisors(),
            "nama_team": team_names,
            "team_brand": load_master_team_brands(),
            "brand_rokok": load_master_brands(),
            "target_brand": load_target_rules(),
            "harga_konsumen": load_harga_konsumen(),
            "fee_master": load_fee_master_config(),
            "management_fee_master": load_management_fee_master(),
            "plat_kendaraan": load_master_plat_kendaraan(),
            "jadwal_detail": load_details(),
            "jadwal_audit": _read_json_safe(SCHEDULE_AUDIT_FILE) or [],
            "akses_user": _read_json_safe(MASTER_AKSES_FILE),
            "pengaturan_geotag": _read_json_safe(GEO_TAG_SETTINGS_FILE),
            "stok_supervisi": _read_json_safe(STOK_SUPERVISI_FILE),
            "titik_lkk_aktif": _read_json_safe(LOCKED_LKK_POINT_FILE),
            "master_bumo": master_bumo,
            "geojson_index": _read_json_safe(GEOJSON_INDEX_FILE),
            "geojson_files": _read_geojson_snapshot_files(),
            "data_event": _read_json_safe(EVENT_DATA_FILE),
        },
    }
    if include_warkop_data:
        snapshot["master_data"]["status_warkop"] = _read_json_safe(
            WARKOP_VISIT_STATUS_FILE
        )
    return _seal_supabase_snapshot(snapshot)


def df_to_sheet_rows(df: pd.DataFrame):
    if df is None:
        return []
    columns = [_normalize_schedule_date_header(column) for column in df.columns]
    if df.empty:
        return [columns] if columns else []

    rows = []
    for row in df.itertuples(index=False, name=None):
        serialized_row = []
        for column, value in zip(columns, row):
            if pd.isna(value):
                serialized_row.append("")
            elif column.strip().casefold() == "tanggal":
                serialized_row.append(_format_schedule_date(value))
            elif column.strip().casefold() == "waktu":
                serialized_row.append(_format_waktu_wib(value))
            elif isinstance(value, (datetime, pd.Timestamp)):
                serialized_row.append(_format_waktu_wib(value))
            elif isinstance(value, date):
                serialized_row.append(_format_waktu_wib(value))
            else:
                serialized_row.append(str(value))
        rows.append(serialized_row)

    return [columns] + rows


def google_json_default(value):
    if isinstance(value, (datetime, date)):
        return _format_waktu_wib(value)
    item = getattr(value, "item", None)
    if callable(item):
        return item()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def sheet_rows_to_df(rows, expected_columns=None):
    if not rows:
        return pd.DataFrame(columns=expected_columns)

    columns = [_normalize_schedule_date_header(column) for column in rows[0]]
    dataframe = pd.DataFrame(rows[1:], columns=columns)
    if expected_columns is not None:
        for column in expected_columns:
            if column not in dataframe.columns:
                dataframe[column] = ""
        dataframe = dataframe[expected_columns]
    if "Tanggal" in dataframe.columns:
        dataframe["Tanggal"] = dataframe["Tanggal"].map(_format_schedule_date)
    return dataframe


class GoogleSheetBackupUnverifiedError(RuntimeError):
    """Apps Script may have written the backup but returned no verifiable JSON."""


def post_google_sheet(payload):
    """Post backup to GAS; classify HTML/redirect failures without leaking payload/token."""
    if not isinstance(payload, dict):
        raise ValueError("Payload Google Sheet harus berupa object.")
    token = get_google_sheet_backup_token()
    if not token:
        raise RuntimeError("GOOGLE_SHEET_TOKEN belum diatur di Streamlit Secrets.")
    payload = dict(payload)
    payload["token"] = token
    payload_json = json.dumps(payload, ensure_ascii=False, default=google_json_default)
    if not str(WEB_APP_URL).startswith("https://script.google.com/macros/s/") or not str(WEB_APP_URL).endswith("/exec"):
        raise RuntimeError("WEB_APP_URL bukan URL deployment Google Apps Script /exec yang valid.")
    try:
        response = requests.post(
            WEB_APP_URL,
            data=payload_json.encode("utf-8"),
            headers={"Content-Type": "text/plain; charset=utf-8"},
            allow_redirects=True,
            timeout=(15, 180),
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise RuntimeError("Koneksi Google Apps Script gagal. Periksa deployment, izin, dan log Executions.") from exc
    try:
        result = response.json()
    except ValueError as exc:
        content_type = response.headers.get("Content-Type", "tidak diketahui")
        host = __import__("urllib.parse", fromlist=["urlparse"]).urlparse(response.url).hostname or "tidak diketahui"
        # Do not display response body: it may contain private account information.
        message = (
            f"Google Apps Script mengembalikan bukan JSON (HTTP {response.status_code}; "
            f"Content-Type {content_type}; host akhir {host}). "
            "Kemungkinan halaman login/izin, deployment usang, atau error Google. "
            "Periksa Apps Script > Executions dan deployment Web App. "
            "Jangan ulangi backup sebelum memastikan apakah sheet sudah terisi."
        )
        if payload.get("action") == "backup" and response.status_code == 200:
            raise GoogleSheetBackupUnverifiedError(
                "Backup mungkin sudah tersimpan, tetapi respons Google tidak dapat "
                "diverifikasi (HTTP 200). Periksa isi sheet sebelum mencoba lagi."
            ) from exc
        raise RuntimeError(message) from exc
    if not isinstance(result, dict):
        raise RuntimeError("Respons Apps Script harus berupa object JSON.")
    return result


def validate_google_sheet_backup_response(response):
    if not isinstance(response, dict) or response.get("status") != "success":
        message = response.get("message", "Backup Google Sheet gagal.") if isinstance(response, dict) else "Format respons Google Sheet tidak valid."
        raise RuntimeError(str(message))

    updated_sheets = response.get("updated_sheets")
    if not isinstance(updated_sheets, list):
        raise RuntimeError(
            "Apps Script belum mengonfirmasi tab yang diperbarui; deploy ulang Apps Script."
        )

    missing_sheets = set(GOOGLE_SHEET_BACKUP_TABS.values()) - {
        str(sheet) for sheet in updated_sheets
    }
    if missing_sheets:
        raise RuntimeError(
            "Backup Google Sheet belum memperbarui semua tab: "
            + ", ".join(sorted(missing_sheets))
            + ". Deploy ulang Apps Script."
        )
    return response


def validate_google_sheet_load_response(snapshot):
    if not isinstance(snapshot, dict) or snapshot.get("backup_version") != 1:
        raise RuntimeError("Format atau versi backup Google Sheet tidak didukung.")

    loaded_sheets = snapshot.get("loaded_sheets")
    if not isinstance(loaded_sheets, list):
        raise RuntimeError(
            "Google Apps Script belum mengonfirmasi tab yang dimuat; deploy ulang Apps Script."
        )
    missing_sheets = set(GOOGLE_SHEET_BACKUP_TABS.values()) - {
        str(sheet) for sheet in loaded_sheets
    }
    missing_sheets.discard(GOOGLE_SHEET_BACKUP_TABS["fee_master"])
    missing_sheets.discard(
        GOOGLE_SHEET_BACKUP_TABS["management_fee_master"]
    )
    if missing_sheets:
        raise RuntimeError(
            "Data Google Sheet tidak lengkap; tab berikut belum dimuat: "
            + ", ".join(sorted(missing_sheets))
            + ". Deploy ulang Apps Script."
        )

    datasets = snapshot.get("datasets")
    master_data = snapshot.get("master_data")
    required_datasets = {"rekap_laporan", "rekap_supervisi", "jadwal_spg", "master_warkop"}
    required_masters = {
        "nama_spg",
        "nama_supervisi",
        "nama_team",
        "team_brand",
        "brand_rokok",
        "target_brand",
        "harga_konsumen",
        "plat_kendaraan",
        "jadwal_detail",
        "akses_user",
        "status_warkop",
        "pengaturan_geotag",
    }
    if (
        not isinstance(datasets, dict)
        or not required_datasets.issubset(datasets)
        or not isinstance(master_data, dict)
        or not required_masters.issubset(master_data)
    ):
        raise RuntimeError("Struktur data backup Google Sheet tidak lengkap.")
    return snapshot


def _read_local_env_value(name):
    try:
        with open(LOCAL_ENV_FILE, "r", encoding="utf-8") as env_file:
            lines = env_file.readlines()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise RuntimeError("File konfigurasi lokal tidak dapat dibaca.") from exc

    for line in lines:
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        if entry.startswith("export "):
            entry = entry[len("export "):].strip()
        key, separator, value = entry.partition("=")
        if not separator or key.strip() != name:
            continue

        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        return value or None
    return None


def _get_streamlit_secret(name):
    try:
        return st.secrets.get(name)
    except FileNotFoundError:
        return None


def get_supabase_config():
    supabase_url = (
        _get_streamlit_secret("SUPABASE_URL") or os.environ.get("SUPABASE_URL")
    )
    supabase_key = (
        _get_streamlit_secret("SUPABASE_KEY") or os.environ.get("SUPABASE_KEY")
    )
    supabase_url = supabase_url or _read_local_env_value("SUPABASE_URL")
    supabase_key = supabase_key or _read_local_env_value("SUPABASE_KEY")

    if not supabase_url or not supabase_key:
        raise RuntimeError(
            "Konfigurasi SUPABASE_URL dan SUPABASE_KEY belum tersedia di Streamlit secrets, environment, atau config/.env."
        )

    return supabase_url.rstrip("/"), supabase_key


def get_latest_supabase_backup(timeout=(10, 120)):
    supabase_url, supabase_key = get_supabase_config()
    try:
        response = requests.get(
            f"{supabase_url}/rest/v1/app_backups",
            params={
                "select": "id,created_at,data",
                "order": "created_at.desc",
                "limit": "1",
            },
            headers={
                "apikey": supabase_key,
                "Authorization": f"Bearer {supabase_key}",
            },
            timeout=timeout,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        code = getattr(getattr(exc, "response", None), "status_code", None)
        hint = {
            401: "SUPABASE_KEY ditolak (salah, sudah diganti, atau dinonaktifkan)",
            403: "SUPABASE_KEY tidak punya izin; gunakan secret/service_role key",
            404: "tabel app_backups belum ada, atau SUPABASE_URL salah",
        }.get(code, type(exc).__name__)
        raise RuntimeError(
            f"Tidak dapat mengambil backup dari Supabase (HTTP {code or '-'}: {hint})."
        ) from exc

    try:
        backups = response.json()
    except ValueError as exc:
        raise RuntimeError("Respons backup Supabase bukan JSON yang valid.") from exc
    if not isinstance(backups, list):
        raise RuntimeError("Format daftar backup Supabase tidak valid.")
    if not backups:
        raise RuntimeError("Belum ada backup yang tersimpan di Supabase.")
    backup = backups[0]
    if not isinstance(backup, dict) or not isinstance(backup.get("data"), dict):
        raise RuntimeError("Format backup terbaru dari Supabase tidak valid.")
    validate_supabase_snapshot(backup["data"])
    return backup


def post_supabase_backup(snapshot, *, rolling=False):
    validate_supabase_snapshot(snapshot)
    snapshot = _seal_supabase_snapshot(snapshot)
    supabase_url, supabase_key = get_supabase_config()
    payload = {"data": snapshot}
    headers = {
        "apikey": supabase_key,
        "Authorization": f"Bearer {supabase_key}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }
    request_options = {}
    if rolling:
        payload.update(
            {
                "backup_key": _AUTO_BACKUP_KEY,
                "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
        )
        headers["Prefer"] = "resolution=merge-duplicates,return=minimal"
        request_options["params"] = {"on_conflict": "backup_key"}

    response = requests.post(
        f"{supabase_url}/rest/v1/app_backups",
        json=payload,
        headers=headers,
        timeout=(10, 120),
        **request_options,
    )

    response.raise_for_status()


_LAST_BACKUP_SIGNATURE_KEY = "AYU_LAST_BACKUP_SIGNATURE"
_LAST_BACKUP_CONTENT_KEY = "AYU_LAST_BACKUP_CONTENT_SHA256"
_AUTO_BACKUP_KEY = "automatic_current"


def _backup_file_signature() -> str:
    """Sidik jari semua file yang ikut di-backup (untuk mendeteksi perubahan)."""
    paths = [
        DB_FILE, DB_SUPERVISI_KONTAK_FILE, JADWAL_SPG_FILE, SCHEDULE_DETAIL_FILE,
        SCHEDULE_AUDIT_FILE, MASTER_LOKASI_FILE, WARKOP_VISIT_STATUS_FILE,
        MASTER_BUMO_FILE, EVENT_DATA_FILE, MASTER_SPG_FILE, MASTER_SPG_PHOTOS_FILE,
        SPG_OF_MONTH_FILE, MASTER_SUPERVISI_FILE, MASTER_TEAM_NAME_FILE,
        MASTER_TEAM_BRAND_FILE, MASTER_BRAND_FILE, MASTER_TARGET_FILE,
        MASTER_HARGA_FILE, MASTER_FEE_FILE, MASTER_MANAGEMENT_FEE_FILE,
        MASTER_PLAT_FILE, MASTER_AKSES_FILE, GEO_TAG_SETTINGS_FILE,
        STOK_SUPERVISI_FILE, LOCKED_LKK_POINT_FILE, GEOJSON_INDEX_FILE,
    ]
    if os.path.isdir("geojson_by_kecamatan"):
        paths.extend(
            os.path.join("geojson_by_kecamatan", filename)
            for filename in os.listdir("geojson_by_kecamatan")
            if filename.lower().endswith(".geojson")
        )
    parts = []
    for path in paths:
        try:
            info = os.stat(path)
        except OSError:
            continue
        parts.append(f"{path}:{info.st_mtime_ns}:{info.st_size}")
    return "|".join(parts)


def _auto_backup_blocked() -> bool:
    """True bila pemulihan awal gagal: data lokal mungkin masih versi lama dari repo."""
    try:
        status = json.loads(os.environ.get(_AUTO_RESTORE_ENV_KEY) or "{}").get("status")
    except (TypeError, ValueError, AttributeError):
        return False
    return status in {"error", "skipped", "running"}


def _snapshot_content_fingerprint(snapshot: dict) -> str:
    content = {key: value for key, value in snapshot.items() if key != "captured_at"}
    return _snapshot_fingerprint(content)


def _post_full_backup(*, automatic=False) -> bool:
    signature = _backup_file_signature()
    snapshot = load_supabase_backup_data()
    content_signature = _snapshot_content_fingerprint(snapshot)
    if automatic and os.environ.get(_LAST_BACKUP_CONTENT_KEY) == content_signature:
        os.environ[_LAST_BACKUP_SIGNATURE_KEY] = signature
        return False

    post_supabase_backup(snapshot, rolling=automatic)
    os.environ[_LAST_BACKUP_SIGNATURE_KEY] = signature
    os.environ[_LAST_BACKUP_CONTENT_KEY] = content_signature
    return True


def trigger_auto_supabase_backup(reason):
    if _auto_backup_blocked():
        st.warning(
            f"Auto-backup ({reason}) ditahan karena data belum dipulihkan dari Supabase. "
            "Pulihkan data di menu Backup lebih dulu agar backup yang baik tidak tertimpa."
        )
        return False
    try:
        _post_full_backup(automatic=True)
    except (OSError, RuntimeError, TypeError, ValueError, requests.RequestException) as exc:
        st.warning(f"Auto-backup Supabase ({reason}) tertunda: {exc}")
        return False
    return True


def backup_if_files_changed() -> None:
    """Backup perubahan admin yang belum ikut ter-backup (edit/hapus/upload data)."""
    if not st.session_state.get("admin_logged_in"):
        return
    last = os.environ.get(_LAST_BACKUP_SIGNATURE_KEY)
    if last is None:
        os.environ[_LAST_BACKUP_SIGNATURE_KEY] = _backup_file_signature()
    elif last != _backup_file_signature():
        trigger_auto_supabase_backup("Perubahan data")


_schedule_entry.set_schedule_backup_callback(trigger_auto_supabase_backup)


def validate_restore_csv_rows(rows, expected_columns, dataset_name):
    """Reject malformed snapshot CSV data before any local file is replaced."""
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], list):
        raise RuntimeError(f"Backup {dataset_name} tidak memiliki header CSV yang valid.")
    header = rows[0]
    if len(header) != len(set(map(str, header))):
        raise RuntimeError(f"Backup {dataset_name} memiliki kolom duplikat.")
    required = set(expected_columns)
    if dataset_name == "rekap_laporan":
        required -= set(SNAPSHOT_COLUMNS)
    required.discard("Transaction_ID")
    missing = required - set(header)
    if missing:
        raise RuntimeError(f"Backup {dataset_name} kehilangan kolom: {sorted(missing)}")
    for index, row in enumerate(rows[1:], start=2):
        if not isinstance(row, list) or len(row) != len(header):
            raise RuntimeError(f"Backup {dataset_name} rusak pada baris {index}.")
    return True


def restore_local_csv_backup_checked(backup_path, destination_path, expected_columns):
    """Validate a local pre-import CSV backup before atomic restoration."""
    try:
        with open(backup_path, "rb") as source:
            raw = source.read()
        if not raw:
            raise ValueError("File backup kosong.")
        dataframe = pd.read_csv(BytesIO(raw), encoding="utf-8", on_bad_lines="error")
        if list(dataframe.columns) != list(expected_columns):
            raise ValueError("Kolom backup tidak sesuai.")
        if dataframe.empty or ("Waktu" in dataframe and dataframe["Waktu"].isna().any()):
            raise ValueError("Isi backup tidak valid.")
    except (OSError, UnicodeError, ValueError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise RuntimeError(f"Restore dibatalkan: backup CSV rusak atau tidak valid: {exc}") from exc
    with _supabase_queue_guard(destination_path):
        write_dataframe_atomic(dataframe, destination_path)
    st.cache_data.clear()
    return len(dataframe)


def restore_files_with_rollback(file_contents):
    """Stage all replacements and restore previous bytes on ordinary write errors.

    A rollback failure is reported explicitly. This does not protect against
    sudden power loss or independent writers that ignore the restore lock.
    """
    import contextlib
    if not isinstance(file_contents, dict):
        raise ValueError("Daftar file restore tidak valid.")
    paths = [os.path.abspath(os.fspath(p)) for p in file_contents]
    if len(paths) != len(set(paths)):
        raise ValueError("Target restore duplikat.")
    staged = {}
    previous = {}
    committed = []
    with contextlib.ExitStack() as locks:
        for path in sorted(paths):
            locks.enter_context(_supabase_queue_guard(path))
        try:
            for original_path, path in zip(file_contents, paths):
                content = file_contents[original_path]
                if not isinstance(content, bytes):
                    raise ValueError(f"Isi restore bukan bytes: {path}")
                previous[path] = open(path, "rb").read() if os.path.exists(path) else None
                with tempfile.NamedTemporaryFile(
                    mode="wb", dir=os.path.dirname(path),
                    prefix=f".{os.path.basename(path)}.", suffix=".restore.tmp", delete=False
                ) as temp:
                    temp.write(content)
                    staged[path] = temp.name
            for path in paths:
                os.replace(staged[path], path)
                committed.append(path)
        except Exception as exc:
            failures = []
            for path in reversed(committed):
                try:
                    original = previous[path]
                    if original is None:
                        os.remove(path)
                    else:
                        with tempfile.NamedTemporaryFile(
                            mode="wb", dir=os.path.dirname(path),
                            prefix=f".{os.path.basename(path)}.", suffix=".rollback.tmp", delete=False
                        ) as temp:
                            temp.write(original)
                            rollback_tmp = temp.name
                        try:
                            os.replace(rollback_tmp, path)
                        finally:
                            if os.path.exists(rollback_tmp):
                                os.remove(rollback_tmp)
                except Exception as rollback_exc:
                    failures.append(f"{path}: {rollback_exc}")
            if failures:
                raise RuntimeError("Restore gagal dan rollback tidak lengkap: " + "; ".join(failures)) from exc
            raise RuntimeError("Restore multi-file gagal; perubahan yang berhasil telah dibatalkan.") from exc
        finally:
            for temp_path in staged.values():
                if os.path.exists(temp_path):
                    os.remove(temp_path)


def repair_swapped_schedule_dates(frame: pd.DataFrame, details) -> pd.DataFrame:
    """Backup lama menukar tanggal/bulan jadwal; kembalikan memakai jadwal_detail."""
    columns = {str(c).strip().casefold(): c for c in frame.columns}
    needed = [columns.get(n) for n in ("tanggal", "kota", "sektor", "nama team")]
    if not isinstance(details, dict) or any(c is None for c in needed):
        return frame
    date_col, city_col, district_col, team_col = needed
    frame = frame.copy()

    def matches(day, row):
        key = _schedule_entry.assignment_key(day, row[city_col], row[district_col])
        saved = details.get(key)
        return isinstance(saved, dict) and str(saved.get("team", "")).strip().casefold() == str(row[team_col]).strip().casefold()

    for index, row in frame.iterrows():
        day = _schedule_entry.parse_schedule_date(row[date_col])
        if day is None or day.day > 12 or day.day == day.month:
            continue
        swapped = date(day.year, day.day, day.month)
        if not matches(day, row) and matches(swapped, row):
            frame.at[index, date_col] = swapped.strftime("%Y-%m-%d")
    return frame


RESTORE_MODE_LABELS = {
    "full_replace": "Full replace — semua data aplikasi",
    "master_replace": "Master replace — master, konfigurasi, dan jadwal",
    "data_replace": "Data replace — laporan, rekap, dan transaksi",
    "merge": "Merge — gabungkan data lokal dan snapshot",
}
RESTORE_MASTER_KEYS = {
    "nama_spg", "foto_spg", "spg_of_the_month", "nama_supervisi", "nama_team",
    "team_brand", "brand_rokok", "target_brand", "harga_konsumen", "fee_master",
    "management_fee_master", "plat_kendaraan", "jadwal_detail", "jadwal_audit",
    "akses_user", "pengaturan_geotag", "master_bumo", "geojson_index",
    "geojson_files",
}
RESTORE_DATA_KEYS = {
    "data_event", "status_warkop", "stok_supervisi", "titik_lkk_aktif",
}
RESTORE_DATASETS = {"rekap_laporan", "rekap_supervisi"}
RESTORE_MASTER_DATASETS = {"jadwal_spg", "master_warkop"}


def _merge_snapshot_rows(local_rows, snapshot_rows, dataset_name):
    if not isinstance(snapshot_rows, list) or not snapshot_rows:
        return local_rows
    if not isinstance(local_rows, list) or not local_rows:
        return snapshot_rows
    local_df = sheet_rows_to_df(local_rows)
    snapshot_df = sheet_rows_to_df(snapshot_rows)
    columns = list(dict.fromkeys([*local_df.columns, *snapshot_df.columns]))
    local_df = local_df.reindex(columns=columns, fill_value="")
    snapshot_df = snapshot_df.reindex(columns=columns, fill_value="")
    key_columns = {
        "rekap_laporan": [
            "Waktu", "Nama_SPG", "Warkop_LKK", "Brand_Rokok",
            "Nama_Konsumen", "No_HP",
        ],
        "rekap_supervisi": [
            "Waktu", "Promotor", "Nama_Supervisi", "Warkop_LKK",
        ],
        "jadwal_spg": ["Tanggal", "Kota", "Kecamatan"],
        "master_warkop": ["Warkop_LKK", "Kecamatan", "Kota_Kab"],
    }.get(dataset_name, [])
    if not key_columns or not set(key_columns).issubset(columns):
        key_columns = columns

    def row_key(row):
        selected = key_columns
        if any(not _norm_entry_cell(row.get(column, "")) for column in selected):
            selected = columns
        return tuple(_norm_entry_cell(row.get(column, "")) for column in selected)

    # Preserve multiplicity: identical legacy rows can be separate real transactions.
    # Snapshot wins for the overlapping occurrences, but surplus local rows survive.
    from collections import Counter
    def fingerprint(row):
        return tuple(_norm_entry_cell(row.get(col, "")) for col in columns)
    local_records = local_df.to_dict("records")
    snapshot_records = snapshot_df.to_dict("records")
    snapshot_counts = Counter(fingerprint(row) for row in snapshot_records)
    seen_local = Counter()
    merged_records = list(snapshot_records)
    for row in local_records:
        identity = fingerprint(row)
        seen_local[identity] += 1
        if seen_local[identity] > snapshot_counts[identity]:
            merged_records.append(row)
    merged = pd.DataFrame(merged_records, columns=columns)
    return df_to_sheet_rows(merged)


def _merge_snapshot_value(local_value, snapshot_value):
    if isinstance(local_value, dict) and isinstance(snapshot_value, dict):
        merged = dict(local_value)
        for key, value in snapshot_value.items():
            merged[key] = (
                _merge_snapshot_value(local_value[key], value)
                if key in local_value
                else value
            )
        return merged
    if isinstance(local_value, list) and isinstance(snapshot_value, list):
        all_items_have_id = all(
            isinstance(item, dict) and item.get("id")
            for item in [*local_value, *snapshot_value]
        )
        if all_items_have_id:
            merged_by_id = {str(item["id"]): item for item in local_value}
            for item in snapshot_value:
                merged_by_id[str(item["id"])] = item
            return list(merged_by_id.values())
        merged = list(local_value)
        seen = {
            json.dumps(item, ensure_ascii=False, sort_keys=True, default=google_json_default)
            for item in merged
        }
        for item in snapshot_value:
            identity = json.dumps(
                item, ensure_ascii=False, sort_keys=True, default=google_json_default
            )
            if identity not in seen:
                merged.append(item)
                seen.add(identity)
        return merged
    return snapshot_value if snapshot_value is not None else local_value


def _snapshot_for_restore_mode(snapshot, mode):
    if mode not in RESTORE_MODE_LABELS:
        raise ValueError(f"Mode restore tidak dikenal: {mode}")
    if mode == "merge":
        local_snapshot = load_supabase_backup_data()
        datasets = dict(local_snapshot.get("datasets", {}))
        for name, rows in snapshot.get("datasets", {}).items():
            datasets[name] = _merge_snapshot_rows(
                datasets.get(name), rows, name
            )
        master_data = dict(local_snapshot.get("master_data", {}))
        for name, value in snapshot.get("master_data", {}).items():
            master_data[name] = _merge_snapshot_value(
                master_data.get(name), value
            )
    else:
        datasets = dict(snapshot.get("datasets", {}))
        master_data = dict(snapshot.get("master_data", {}))
        if mode == "master_replace":
            datasets = {
                name: value for name, value in datasets.items()
                if name in RESTORE_MASTER_DATASETS
            }
            master_data = {
                name: value for name, value in master_data.items()
                if name in RESTORE_MASTER_KEYS
            }
        elif mode == "data_replace":
            datasets = {
                name: value for name, value in datasets.items()
                if name in RESTORE_DATASETS
            }
            master_data = {
                name: value for name, value in master_data.items()
                if name in RESTORE_DATA_KEYS
            }
    return {**snapshot, "datasets": datasets, "master_data": master_data}


def _write_restore_safety_snapshot() -> str:
    snapshot = load_supabase_backup_data()
    from restore_crash_recovery import restore_files_durable
    restore_files_durable({
        RESTORE_SAFETY_SNAPSHOT_FILE: json.dumps(
            snapshot, ensure_ascii=False, indent=2, default=google_json_default
        ).encode("utf-8")
    })
    return RESTORE_SAFETY_SNAPSHOT_FILE


def restore_supabase_backup(
    snapshot,
    include_warkop_data: bool = True,
    skip_datasets=(),
    mode: str = "full_replace",
):
    if not isinstance(snapshot, dict):
        raise RuntimeError("Format backup Supabase tidak valid.")

    validate_supabase_snapshot(snapshot)
    if not isinstance(snapshot.get("datasets"), dict) or not isinstance(
        snapshot.get("master_data"), dict
    ):
        raise RuntimeError("Struktur data backup Supabase tidak lengkap.")
    snapshot = _snapshot_for_restore_mode(snapshot, mode)

    datasets = snapshot.get("datasets")
    master_data = snapshot.get("master_data")

    dataset_specs = {
        "rekap_laporan": (DB_FILE, EXPECTED_COLUMNS, "csv"),
        "rekap_supervisi": (DB_SUPERVISI_KONTAK_FILE, EXPECTED_SUPERVISI_COLUMNS, "csv"),
        "jadwal_spg": (JADWAL_SPG_FILE, None, "excel"),
    }
    if mode == "master_replace":
        dataset_specs = {
            name: spec for name, spec in dataset_specs.items()
            if name in RESTORE_MASTER_DATASETS
        }
    elif mode == "data_replace":
        dataset_specs = {
            name: spec for name, spec in dataset_specs.items()
            if name in RESTORE_DATASETS
        }
    if include_warkop_data and mode in {"full_replace", "master_replace", "merge"}:
        dataset_specs["master_warkop"] = (MASTER_LOKASI_FILE, None, "excel")

    master_file_paths = {
        "nama_spg": MASTER_SPG_FILE,
        "foto_spg": MASTER_SPG_PHOTOS_FILE,
        "spg_of_the_month": SPG_OF_MONTH_FILE,
        "nama_supervisi": MASTER_SUPERVISI_FILE,
        "nama_team": MASTER_TEAM_NAME_FILE,
        "team_brand": MASTER_TEAM_BRAND_FILE,
        "brand_rokok": MASTER_BRAND_FILE,
        "target_brand": MASTER_TARGET_FILE,
        "harga_konsumen": MASTER_HARGA_FILE,
        "fee_master": MASTER_FEE_FILE,
        "management_fee_master": MASTER_MANAGEMENT_FEE_FILE,
        "plat_kendaraan": MASTER_PLAT_FILE,
        "jadwal_detail": SCHEDULE_DETAIL_FILE,
        "jadwal_audit": SCHEDULE_AUDIT_FILE,
        "akses_user": MASTER_AKSES_FILE,
        "pengaturan_geotag": GEO_TAG_SETTINGS_FILE,
        "stok_supervisi": STOK_SUPERVISI_FILE,
        "titik_lkk_aktif": LOCKED_LKK_POINT_FILE,
        "geojson_index": GEOJSON_INDEX_FILE,
        "geojson_files": None,
        "data_event": EVENT_DATA_FILE,
    }
    if include_warkop_data and mode in {"full_replace", "data_replace", "merge"}:
        master_file_paths["status_warkop"] = WARKOP_VISIT_STATUS_FILE
    required_masters = {
        "nama_spg",
        "nama_supervisi",
        "nama_team",
        "team_brand",
        "brand_rokok",
        "target_brand",
        "harga_konsumen",
        "plat_kendaraan",
        "jadwal_detail",
    }
    if mode == "data_replace":
        required_masters = set()
    required_datasets = set(dataset_specs) - {"master_warkop"}

    file_contents = {}
    dataset_counts = {}

    for dataset_name, (file_path, expected_columns, file_type) in dataset_specs.items():
        if dataset_name in skip_datasets:
            continue
        rows = datasets.get(dataset_name)
        # Backup lama belum memuat master Warkop: pertahankan file lokal.
        if dataset_name == "master_warkop" and (
            not isinstance(rows, list)
            or (not rows and not snapshot.get("snapshot_sha256"))
        ):
            continue
        if not isinstance(rows, list):
            if dataset_name not in required_datasets:
                continue
            raise RuntimeError(
                f"Data `{dataset_name}` tidak ditemukan pada backup Supabase."
            )

        if file_type == "csv":
            validate_restore_csv_rows(rows, expected_columns, dataset_name)
        dataframe = sheet_rows_to_df(rows, expected_columns)
        if dataset_name == "rekap_laporan":
            for col in SNAPSHOT_COLUMNS:
                if col not in dataframe.columns:
                    dataframe[col] = pd.NA
            dataframe = dataframe.reindex(columns=EXPECTED_COLUMNS)
        if dataset_name == "jadwal_spg" and not snapshot.get("captured_at"):
            dataframe = repair_swapped_schedule_dates(dataframe, master_data.get("jadwal_detail"))
        if file_type == "csv":
            file_contents[file_path] = dataframe.to_csv(index=False).encode("utf-8")
        else:
            excel_buffer = BytesIO()
            dataframe.to_excel(excel_buffer, index=False)
            file_contents[file_path] = excel_buffer.getvalue()
        dataset_counts[dataset_name] = len(dataframe)

    # Missing optional fields in legacy snapshots leave local values untouched.
    for master_name, file_path in master_file_paths.items():
        if master_name not in master_data:
            if master_name in required_masters:
                raise RuntimeError(
                    f"Data master `{master_name}` tidak ditemukan pada backup Supabase."
                )
            continue
        master_value = master_data[master_name]
        if master_name == "geojson_files" and master_value is None:
            if snapshot.get("snapshot_sha256"):
                master_value = {}
            else:
                continue
        if master_value is None:
            if snapshot.get("snapshot_sha256"):
                file_contents[file_path] = None
            continue
        if master_name == "geojson_files":
            if not isinstance(master_value, dict):
                raise RuntimeError("Format file GeoJSON pada backup tidak valid.")
            included = set()
            for filename, content in master_value.items():
                if (
                    not isinstance(filename, str)
                    or os.path.basename(filename) != filename
                    or not filename.lower().endswith(".geojson")
                    or not isinstance(content, str)
                ):
                    raise RuntimeError("Path atau isi GeoJSON pada backup tidak valid.")
                try:
                    json.loads(content)
                except ValueError as exc:
                    raise RuntimeError(
                        f"GeoJSON `{filename}` pada backup tidak valid."
                    ) from exc
                target = os.path.join("geojson_by_kecamatan", filename)
                file_contents[target] = content.encode("utf-8")
                included.add(os.path.abspath(target))
            if mode != "merge":
                for filename in os.listdir("geojson_by_kecamatan") if os.path.isdir("geojson_by_kecamatan") else []:
                    target = os.path.join("geojson_by_kecamatan", filename)
                    if filename.lower().endswith(".geojson") and os.path.abspath(target) not in included:
                        file_contents[target] = None
            continue
        file_contents[file_path] = json.dumps(
            master_value, ensure_ascii=False, indent=2
        ).encode("utf-8")

    if "master_bumo" in master_data:
        master_bumo = master_data["master_bumo"]
        if master_bumo is None:
            if snapshot.get("snapshot_sha256"):
                file_contents[MASTER_BUMO_FILE] = None
        else:
            if not isinstance(master_bumo, list):
                raise RuntimeError("Format data master `master_bumo` tidak valid.")
            bumo_buffer = BytesIO()
            sheet_rows_to_df(master_bumo).to_excel(bumo_buffer, index=False)
            file_contents[MASTER_BUMO_FILE] = bumo_buffer.getvalue()

    if not file_contents:
        raise RuntimeError("Tidak ada data yang cocok dengan mode restore ini.")
    safety_snapshot = _write_restore_safety_snapshot()
    from restore_crash_recovery import restore_files_durable
    restore_files_durable(file_contents)
    recover_transaction_journal()
    st.cache_data.clear()
    st.cache_resource.clear()
    refresh_target_rules()
    return {
        "mode": mode,
        "datasets": dataset_counts,
        "files_written": len(file_contents),
        "safety_snapshot": safety_snapshot,
    }


_AUTO_RESTORE_ENV_KEY = "AYU_AUTO_RESTORE_RESULT"


def restore_newer_event_backup(snapshot_created_at: str) -> bool:
    """Data Event punya tabel backup sendiri; pakai bila lebih baru dari snapshot."""
    from event_mode import get_latest_event_backup
    try:
        event_backup = get_latest_event_backup()
        newer = pd.Timestamp(event_backup.get("created_at")) > pd.Timestamp(snapshot_created_at)
    except (RuntimeError, TypeError, ValueError):
        return False
    if newer:
        from restore_crash_recovery import restore_files_durable
        restore_files_durable({
            EVENT_DATA_FILE: json.dumps(
                event_backup["data"], ensure_ascii=False, indent=2
            ).encode("utf-8")
        })
    return bool(newer)


def list_supabase_backups(limit: int = 30) -> list[dict]:
    supabase_url, supabase_key = get_supabase_config()
    try:
        response = requests.get(
            f"{supabase_url}/rest/v1/app_backups",
            params={"select": "id,created_at", "order": "created_at.desc", "limit": str(limit)},
            headers={"apikey": supabase_key, "Authorization": f"Bearer {supabase_key}"},
            timeout=(5, 20),
        )
        response.raise_for_status()
        backups = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise RuntimeError("Tidak dapat mengambil daftar backup dari Supabase.") from exc
    return [item for item in backups if isinstance(item, dict)] if isinstance(backups, list) else []


def get_supabase_backup_by_id(backup_id) -> dict:
    supabase_url, supabase_key = get_supabase_config()
    try:
        response = requests.get(
            f"{supabase_url}/rest/v1/app_backups",
            params={"select": "id,created_at,data", "id": f"eq.{backup_id}", "limit": "1"},
            headers={"apikey": supabase_key, "Authorization": f"Bearer {supabase_key}"},
            timeout=(10, 120),
        )
        response.raise_for_status()
        backups = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise RuntimeError("Tidak dapat mengambil backup dari Supabase.") from exc
    if not backups or not isinstance(backups[0].get("data"), dict):
        raise RuntimeError("Backup yang dipilih tidak ditemukan atau tidak valid.")
    return backups[0]


def auto_restore_from_supabase_on_startup() -> dict:
    """Jalankan auto-restore tepat SEKALI per proses server.

    Sebelumnya memakai st.cache_resource, tetapi restore_supabase_backup memanggil
    st.cache_resource.clear() sehingga cache fungsi ini ikut terhapus dan restore
    berjalan lagi di setiap rerun (menimpa titik LKK terkunci dengan snapshot lama).
    os.environ bertahan selama proses hidup dan tidak ikut terhapus.
    """
    from restore_crash_recovery import recover_pending_restores
    recover_pending_restores()
    saved = os.environ.get(_AUTO_RESTORE_ENV_KEY)
    if saved:
        try:
            return json.loads(saved)
        except (TypeError, ValueError):
            pass
    # Tandai "sedang berjalan" dulu agar sesi lain tidak ikut restore bersamaan.
    os.environ[_AUTO_RESTORE_ENV_KEY] = json.dumps({"status": "running"})
    result = _auto_restore_from_supabase_impl()
    # Setelah snapshot master dipulihkan, putar ulang entry transaksi terbaru dari app_entries.
    if result.get("status") == "restored":
        try:
            result["replay"] = replay_supabase_entries_into_local(
                result.get("captured_at")
            )
        except Exception as exc:
            result["replay_error"] = str(exc)
    try:
        if result.get("replay_error"):
            raise RuntimeError("Replay gagal; sinkronisasi jurnal ditunda demi keamanan.")
        recover_transaction_journal()
        flush_transaction_journal()
    except Exception as exc:
        result["transaction_journal_warning"] = str(exc)
    os.environ[_AUTO_RESTORE_ENV_KEY] = json.dumps(result)
    return result


def _auto_restore_from_supabase_impl() -> dict:
    try:
        backup = get_latest_supabase_backup(timeout=(5, 60))
        snapshot = backup.get("data")
        if not isinstance(snapshot, dict):
            return {"status": "skipped", "message": "Format backup Supabase tidak valid."}
        validate_supabase_snapshot(snapshot)
        restore_summary = restore_supabase_backup(snapshot)
        restore_newer_event_backup(backup.get("created_at", ""))
        st.cache_data.clear()

        with open(RESTORE_BOOT_FLAG_FILE, "w", encoding="utf-8") as flag_file:
            flag_file.write(
                f"restored_at={datetime.utcnow().isoformat()}Z\n"
                f"backup_created_at={backup.get('created_at', '')}\n"
            )

        return {
            "status": "restored",
            "created_at": backup.get("created_at", ""),
            "captured_at": snapshot.get("captured_at") or backup.get("created_at", ""),
            "restore": restore_summary,
        }
    except Exception as exc:
        return {"status": "error", "message": str(exc)}
