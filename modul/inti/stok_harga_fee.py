

# ====================================================
# DEFINISI FILE DATABASE LOKAL & KONFIGURASI GOOGLE SHEET
# ====================================================

def _stok_sup_key(tanggal_str: str, team_name: str, brand_name: str) -> str:
    return "|".join([
        str(tanggal_str or "").strip(),
        str(team_name or "").strip().casefold(),
        str(brand_name or "").strip().casefold(),
    ])


def load_stok_supervisi() -> dict:
    data = _read_json_safe(STOK_SUPERVISI_FILE)
    return data if isinstance(data, dict) else {}


def save_stok_supervisi(stok_map: dict) -> bool:
    cleaned = {}
    for k, v in (stok_map or {}).items():
        try:
            cleaned[str(k)] = max(0, int(float(v)))
        except (ValueError, TypeError):
            cleaned[str(k)] = 0
    write_json_atomic(STOK_SUPERVISI_FILE, cleaned)
    return True


def get_stok_awal_supervisi(tanggal_str: str, team_name: str, brand_name: str, stok_map: dict | None = None) -> int:
    smap = stok_map if isinstance(stok_map, dict) else load_stok_supervisi()
    key = _stok_sup_key(tanggal_str, team_name, brand_name)
    val = smap.get(key, 0)
    try:
        return max(0, int(float(val)))
    except (ValueError, TypeError):
        return 0


def load_harga_konsumen() -> dict:
    data = _read_json_safe(MASTER_HARGA_FILE)
    if isinstance(data, dict) and data:
        cleaned = {}
        for k, v in data.items():
            label = str(k or "").strip()
            if label:
                try:
                    cleaned[label] = max(0, int(float(v)))
                except (ValueError, TypeError):
                    cleaned[label] = 0
        if cleaned:
            return cleaned
    return dict(DEFAULT_HARGA_KONSUMEN)


def _validate_master_fee(value, key: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"Nilai `{key}` harus berupa nominal Rupiah non-negatif.")
    try:
        numeric_value = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"Nilai `{key}` harus berupa nominal Rupiah non-negatif."
        ) from exc
    if (
        not math.isfinite(numeric_value)
        or numeric_value < 0
        or not numeric_value.is_integer()
    ):
        raise ValueError(f"Nilai `{key}` harus berupa bilangan bulat non-negatif.")
    return int(numeric_value)


def load_fee_master(path=None) -> dict[str, int]:
    master = load_fee_master_config(path)
    return dict(master[f"fee_{master['mode']}"])


def load_fee_master_config(path=None) -> dict:
    file_path = MASTER_FEE_FILE if path is None else path
    try:
        with open(file_path, encoding="utf-8") as fee_file:
            data = json.load(fee_file)
    except FileNotFoundError:
        return {
            "mode": FEE_MASTER_MODE_OLD,
            "fee_lama": dict(DEFAULT_FEE_MASTER),
            "fee_baru": dict(DEFAULT_FEE_MASTER_NEW),
        }
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"File master fee tidak dapat dibaca: {file_path}") from exc

    if not isinstance(data, dict):
        raise ValueError("Format master fee harus berupa object JSON.")

    if "fee_lama" not in data and "fee_baru" not in data:
        old_rates = {
            key: _validate_master_fee(data.get(key, default), key)
            for key, default in DEFAULT_FEE_MASTER.items()
        }
        return {
            "mode": FEE_MASTER_MODE_OLD,
            "fee_lama": old_rates,
            "fee_baru": dict(DEFAULT_FEE_MASTER_NEW),
        }

    mode = data.get("mode", FEE_MASTER_MODE_OLD)
    if not isinstance(mode, str) or mode not in {
        FEE_MASTER_MODE_OLD,
        FEE_MASTER_MODE_NEW,
    }:
        raise ValueError("Pilihan tarif Master Fee tidak dikenal.")

    defaults = {
        "fee_lama": DEFAULT_FEE_MASTER,
        "fee_baru": DEFAULT_FEE_MASTER_NEW,
    }
    cleaned = {"mode": mode}
    for fee_key, default_rates in defaults.items():
        rates = data.get(fee_key, default_rates)
        if not isinstance(rates, dict):
            raise ValueError(f"Data `{fee_key}` harus berupa object.")
        cleaned[fee_key] = {
            key: _validate_master_fee(rates.get(key, default), key)
            for key, default in default_rates.items()
        }
    return cleaned


def save_fee_master(fees: dict, path=None) -> dict[str, int]:
    if not isinstance(fees, dict):
        raise ValueError("Data master fee harus berupa object.")
    file_path = MASTER_FEE_FILE if path is None else path
    if "fee_lama" in fees or "fee_baru" in fees or "mode" in fees:
        current_master = load_fee_master_config(file_path)
        mode = fees.get("mode", current_master["mode"])
        if not isinstance(mode, str) or mode not in {
            FEE_MASTER_MODE_OLD,
            FEE_MASTER_MODE_NEW,
        }:
            raise ValueError("Pilihan tarif Master Fee tidak dikenal.")
        cleaned = {"mode": mode}
        defaults = {
            "fee_lama": DEFAULT_FEE_MASTER,
            "fee_baru": DEFAULT_FEE_MASTER_NEW,
        }
        for fee_key, default_rates in defaults.items():
            rates = fees.get(fee_key, current_master[fee_key])
            if not isinstance(rates, dict):
                raise ValueError(f"Data `{fee_key}` harus berupa object.")
            cleaned[fee_key] = {
                key: _validate_master_fee(rates.get(key, default), key)
                for key, default in default_rates.items()
            }
    else:
        old_rates = {
            key: _validate_master_fee(fees.get(key, default), key)
            for key, default in DEFAULT_FEE_MASTER.items()
        }
        current_master = load_fee_master_config(file_path)
        cleaned = {
            "mode": FEE_MASTER_MODE_OLD,
            "fee_lama": old_rates,
            "fee_baru": current_master["fee_baru"],
        }
    write_json_atomic(file_path, cleaned)
    return dict(cleaned[f"fee_{cleaned['mode']}"])


def load_management_fee_master(path=None) -> dict[str, str]:
    file_path = (
        MASTER_MANAGEMENT_FEE_FILE if path is None else path
    )
    try:
        with open(file_path, encoding="utf-8") as fee_file:
            data = json.load(fee_file)
    except FileNotFoundError:
        return dict(DEFAULT_MANAGEMENT_FEE_MASTER)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(
            f"File Master Management Fee tidak dapat dibaca: {file_path}"
        ) from exc

    if not isinstance(data, dict):
        raise ValueError("Format Master Management Fee harus berupa object JSON.")
    mode = data.get("mode", DEFAULT_MANAGEMENT_FEE_MASTER["mode"])
    if not isinstance(mode, str) or mode not in {
        MANAGEMENT_FEE_MODE_TARGET_BASED,
        MANAGEMENT_FEE_MODE_DEFAULT_10,
    }:
        raise ValueError("Skema Master Management Fee tidak dikenal.")
    return {"mode": mode}


def save_management_fee_master(master: dict, path=None) -> dict[str, str]:
    if not isinstance(master, dict):
        raise ValueError("Data Master Management Fee harus berupa object.")
    mode = master.get("mode", DEFAULT_MANAGEMENT_FEE_MASTER["mode"])
    if not isinstance(mode, str) or mode not in {
        MANAGEMENT_FEE_MODE_TARGET_BASED,
        MANAGEMENT_FEE_MODE_DEFAULT_10,
    }:
        raise ValueError("Skema Master Management Fee tidak dikenal.")
    cleaned = {"mode": mode}
    write_json_atomic(
        MASTER_MANAGEMENT_FEE_FILE if path is None else path,
        cleaned,
    )
    return cleaned


def save_harga_konsumen(harga_map: dict) -> bool:
    cleaned = {}
    for k, v in (harga_map or {}).items():
        label = str(k or "").strip()
        if label:
            try:
                cleaned[label] = max(0, int(float(v)))
            except (ValueError, TypeError):
                cleaned[label] = 0
    write_json_atomic(MASTER_HARGA_FILE, cleaned)
    trigger_auto_supabase_backup("Harga Konsumen")
    return True


def get_harga_konsumen_brand(brand: str, harga_map: dict | None = None) -> int:
    hmap = harga_map if isinstance(harga_map, dict) else load_harga_konsumen()
    b_key = normalize_brand_key(brand)
    if not b_key:
        return 0
    for k, v in hmap.items():
        if normalize_brand_key(k) == b_key:
            try:
                return max(0, int(float(v)))
            except (ValueError, TypeError):
                return 0
    return 0
