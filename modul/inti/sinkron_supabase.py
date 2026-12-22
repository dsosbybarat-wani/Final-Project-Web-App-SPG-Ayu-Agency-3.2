

@contextmanager
def _supabase_queue_guard(queue_path):
    with _QUEUE_LOCK:
        lock_path = os.path.abspath(queue_path) + ".lock"
        with open(lock_path, "a+b") as lock_file:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _read_queue(queue_path):
    if not os.path.exists(queue_path):
        return []
    try:
        with open(queue_path, "r", encoding="utf-8") as file:
            queue = json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("Antrean sinkronisasi Supabase tidak dapat dibaca.") from exc

    if not isinstance(queue, list) or any(
        not isinstance(entry, dict)
        or not {"id", "entry_type", "data"}.issubset(entry)
        for entry in queue
    ):
        raise RuntimeError("Format antrean sinkronisasi Supabase tidak valid.")
    return queue


def _entry_key_columns(entry_type):
    return {
        "spg_sale": [
            "Waktu", "Nama_SPG", "Warkop_LKK", "Brand_Rokok",
            "Nama_Konsumen", "No_HP",
        ],
        "supervisor_report": [
            "Waktu", "Promotor", "Nama_Supervisi", "Warkop_LKK",
        ],
    }[entry_type]


def _stable_entry_record_id(entry_type, data):
    key = _entry_dedupe_key(data, _entry_key_columns(entry_type))
    payload = json.dumps([entry_type, key], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def enqueue_supabase_entry(
    entry_type,
    data,
    queue_path=SUPABASE_ENTRY_QUEUE_FILE,
    operation="insert",
    record_id=None,
    previous_data=None,
):
    if entry_type not in _ENTRY_TYPES:
        raise ValueError(f"Tipe entry Supabase tidak dikenal: {entry_type}")
    if not isinstance(data, dict):
        raise ValueError("Data entry Supabase harus berupa object.")
    if operation not in _ENTRY_OPERATIONS:
        raise ValueError(f"Operasi entry Supabase tidak dikenal: {operation}")
    if previous_data is not None and not isinstance(previous_data, dict):
        raise ValueError("Data sebelumnya harus berupa object.")
    identity_data = previous_data if previous_data is not None else data
    if operation in ("update", "delete"):
        candidate = str(identity_data.get("Transaction_ID") or "").strip()
        try:
            uuid.UUID(candidate)
        except (ValueError, TypeError, AttributeError):
            raise ValueError("UPDATE/DELETE memerlukan Transaction_ID UUID valid; data historis harus dimigrasikan secara aman.")
    identity = str(record_id or identity_data.get("Transaction_ID") or _stable_entry_record_id(entry_type, identity_data))

    entry = {
        "id": str(uuid.uuid4()),
        "entry_type": entry_type,
        "operation": operation,
        "record_id": identity,
        "data": data,
    }
    if previous_data is not None:
        entry["previous_data"] = previous_data
    with _supabase_queue_guard(queue_path):
        queue = _read_queue(queue_path)
        queue.append(entry)
        write_json_atomic(queue_path, queue)
    return entry["id"]


def _post_supabase_entry(entry):
    supabase_url, supabase_key = get_supabase_config()
    try:
        response = requests.post(
            f"{supabase_url}/rest/v1/app_entries",
            params={"on_conflict": "id"},
            json=[entry],
            headers={
                "apikey": supabase_key,
                "Authorization": f"Bearer {supabase_key}",
                "Content-Type": "application/json",
                "Prefer": "resolution=ignore-duplicates,return=minimal",
            },
            timeout=(10, 30),
        )
        response.raise_for_status()
    except requests.HTTPError as exc:
        raise RuntimeError(
            f"Supabase entry sync mengembalikan HTTP {response.status_code}: "
            f"{response.text[:300]}"
        ) from exc
    except requests.RequestException as exc:
        raise RuntimeError("Tidak dapat menghubungi Supabase untuk menyinkronkan entry.") from exc


def flush_supabase_entry_queue(queue_path=SUPABASE_ENTRY_QUEUE_FILE):
    synced_count = 0
    with _supabase_queue_guard(queue_path):
        queue = _read_queue(queue_path)
        while queue:
            _post_supabase_entry(queue[0])
            queue = queue[1:]
            write_json_atomic(queue_path, queue)
            synced_count += 1
    return synced_count


def pending_supabase_entry_count(queue_path=SUPABASE_ENTRY_QUEUE_FILE):
    with _supabase_queue_guard(queue_path):
        return len(_read_queue(queue_path))

def _norm_entry_cell(value) -> str:
    text = str(value if value is not None else "").strip()
    text = re.sub(r"\s*\(WIB\)\s*$", "", text, flags=re.IGNORECASE)
    if re.fullmatch(r"-?\d+\.0+", text):
        text = text.split(".")[0]
    return text.casefold()


def _entry_dedupe_key(row: dict, key_columns) -> tuple:
    values = []
    for column in key_columns:
        cell = _norm_entry_cell(row.get(column, ""))
        if column == "Waktu":
            cell = cell[:19]
        values.append(cell)
    return tuple(values)


def _normalize_entry_data(data, columns):
    return {
        column: "" if data.get(column) is None else str(data.get(column))
        for column in columns
    }


def replay_supabase_entries_into_local(since: str | None = None) -> dict:
    """Replay journal insert/update/delete secara idempoten ke dua dataset transaksi."""
    supabase_url, supabase_key = get_supabase_config()
    headers = {
        "apikey": supabase_key,
        "Authorization": f"Bearer {supabase_key}",
    }
    page_size = 1000
    offset = 0
    entries = []
    # Entry lama sudah ada di snapshot (atau sengaja dihapus admin): jangan dihidupkan lagi.
    since_filter = {}
    if since:
        since_filter = {"created_at": f"gte.{pd.Timestamp(since).isoformat()}"}
    while True:
        response = requests.get(
            f"{supabase_url}/rest/v1/app_entries",
            params={
                "select": "id,entry_type,operation,record_id,previous_data,data,created_at",
                "order": "created_at.asc,id.asc",
                "limit": str(page_size),
                "offset": str(offset),
                **since_filter,
            },
            headers=headers,
            timeout=(10, 60),
        )
        if not response.ok:
            # Tampilkan pesan asli PostgREST (mis. kolom tidak ada) agar penyebab 400 terlihat.
            raise RuntimeError(
                f"Supabase app_entries menolak permintaan ({response.status_code}): "
                f"{response.text[:500]}"
            )
        page = response.json()
        if not isinstance(page, list):
            raise RuntimeError("Format respons app_entries tidak valid.")
        entries.extend(item for item in page if isinstance(item, dict))
        if len(page) < page_size:
            break
        offset += page_size

    targets = {
        "spg_sale": (
            DB_FILE,
            EXPECTED_COLUMNS,
            _entry_key_columns("spg_sale"),
        ),
        "supervisor_report": (
            DB_SUPERVISI_KONTAK_FILE,
            EXPECTED_SUPERVISI_COLUMNS,
            _entry_key_columns("supervisor_report"),
        ),
    }
    summary = {"fetched": len(entries), "inserted": {}, "updated": {}, "deleted": {}}
    replacements = {}
    for entry_type, (path, columns, key_columns) in targets.items():
        if os.path.exists(path):
            local_df = pd.read_csv(path, dtype=str, keep_default_na=False)
        else:
            local_df = pd.DataFrame(columns=columns)
        for column in columns:
            if column not in local_df.columns:
                local_df[column] = ""
        local_df = local_df[columns]
        records = local_df.to_dict("records")
        for operation in ("insert", "update", "delete"):
            summary[{"insert": "inserted", "update": "updated", "delete": "deleted"}[operation]][entry_type] = 0
        relevant = [
            item for item in entries
            if item.get("entry_type") == entry_type
            and isinstance(item.get("data"), dict)
        ]
        for item in relevant:
            operation = item.get("operation") or "insert"
            if operation not in _ENTRY_OPERATIONS:
                raise RuntimeError(f"Operasi entry Supabase tidak valid: {operation}")
            data = _normalize_entry_data(item["data"], columns)
            previous = item.get("previous_data")
            lookup = _normalize_entry_data(
                previous if isinstance(previous, dict) else item["data"], columns
            )
            target_key = _entry_dedupe_key(lookup, key_columns)
            # Fail closed: legacy placeholder IDs are not stable identities.
            import uuid
            def valid_uuid(value):
                try:
                    uuid.UUID(str(value).strip())
                    return True
                except (ValueError, TypeError, AttributeError):
                    return False

            identity = lookup.get("Transaction_ID")
            new_identity = data.get("Transaction_ID")
            record_identity = item.get("record_id")
            if valid_uuid(identity):
                tx_id = str(identity).strip()
            elif valid_uuid(record_identity):
                tx_id = str(record_identity).strip()
            elif valid_uuid(new_identity):
                tx_id = str(new_identity).strip()
            else:
                tx_id = None

            if tx_id:
                matches = [i for i, row in enumerate(records)
                           if valid_uuid(row.get("Transaction_ID"))
                           and str(row.get("Transaction_ID")).strip() == tx_id]
            else:
                # Only legacy rows may be compared by composite key.
                matches = [i for i, row in enumerate(records)
                           if not valid_uuid(row.get("Transaction_ID"))
                           and _entry_dedupe_key(row, key_columns) == target_key]

            if len(matches) > 1:
                raise RuntimeError(
                    f"Replay dihentikan: identitas ambigu pada {entry_type}, "
                    f"operasi {operation}; {len(matches)} baris cocok."
                )
            match_index = matches[0] if matches else None
            if operation == "delete":
                if match_index is None:
                    raise RuntimeError(f"Replay DELETE tanpa target: {entry_type}")
                records.pop(match_index)
                summary["deleted"][entry_type] += 1
            elif operation == "update":
                if match_index is None:
                    raise RuntimeError(f"Replay UPDATE tanpa target: {entry_type}")
                if tx_id and valid_uuid(data.get("Transaction_ID")) and str(data["Transaction_ID"]).strip() != tx_id:
                    raise RuntimeError(f"Replay UPDATE mengubah identitas: {entry_type}")
                records[match_index] = data
                summary["updated"][entry_type] += 1
            elif match_index is None:
                records.append(data)
                summary["inserted"][entry_type] += 1
        merged = pd.DataFrame(records, columns=columns)
        replacements[path] = merged.to_csv(index=False).encode("utf-8")
    if replacements:
        from restore_crash_recovery import restore_files_durable
        restore_files_durable(replacements)
        st.cache_data.clear()
    return summary
