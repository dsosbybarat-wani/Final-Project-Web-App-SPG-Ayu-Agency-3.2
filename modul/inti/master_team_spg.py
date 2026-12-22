

# ====================================================
# MASTER WILAYAH / GEOJSON (ON-DEMAND PER KECAMATAN)
# ====================================================


# ====================================================
# MASTER BRAND / TARGET / TEAM / PLAT / NAMA TEAM (CACHED)
# ====================================================


def load_master_team_names():
    default_teams = {f"Team SPG {i}": f"Team SPG {i}" for i in range(1, 21)}
    data = _read_json_safe(MASTER_TEAM_NAME_FILE)
    uses_placeholder_names = not isinstance(data, dict) or all(
        str(data.get(key, key)).strip() == key for key in default_teams
    )
    scheduled_teams = get_schedule_team_names()[:20] if uses_placeholder_names else []
    if uses_placeholder_names and scheduled_teams:
        data = {
            f"Team SPG {i}": scheduled_teams[i - 1] if i <= len(scheduled_teams) else ""
            for i in range(1, 21)
        }
        save_master_team_names(data)
        return data
    if not isinstance(data, dict):
        save_master_team_names(default_teams)
        return default_teams
    for i in range(1, 21):
        key = f"Team SPG {i}"
        if key not in data:
            data[key] = key
        else:
            data[key] = str(data[key]).strip()
    return data


def save_master_team_names(team_names_dict):
    active_names = [str(name).strip() for name in team_names_dict.values() if str(name).strip()]
    if not active_names:
        st.error("Minimal satu nama team harus diisi. Unggah jadwal SPG untuk mengatur nama team otomatis.")
        return False
    if len({name.casefold() for name in active_names}) != len(active_names):
        st.error("Nama team tidak boleh duplikat.")
        return False
    try:
        write_json_atomic(
            MASTER_TEAM_NAME_FILE,
            {
                f"Team SPG {i}": str(team_names_dict.get(f"Team SPG {i}", "")).strip()
                for i in range(1, 21)
            },
        )
        trigger_auto_supabase_backup("Nama Team")
        return True
    except Exception as e:
        st.error(f"Gagal menyimpan master nama team: {e}")
        return False


def load_master_brands():
    data = _read_json_safe(MASTER_BRAND_FILE)
    return data if isinstance(data, list) else DEFAULT_BRANDS


def save_master_brands(brands):
    try:
        write_json_atomic(MASTER_BRAND_FILE, brands)
        return True
    except Exception as e:
        st.error(f"Gagal menyimpan file master_brand_rokok.json: {e}")
        return False


def load_master_team_brands():
    data = _read_json_safe(MASTER_TEAM_BRAND_FILE)
    return data if isinstance(data, dict) else {}


def save_master_team_brands(team_brands):
    try:
        cleaned_data = {
            str(team): [str(b).strip() for b in brands]
            for team, brands in team_brands.items()
        }
        write_json_atomic(MASTER_TEAM_BRAND_FILE, cleaned_data)
        trigger_auto_supabase_backup("Alokasi Brand Team")
        return True
    except Exception as e:
        st.error(f"❌ Gagal menyimpan ke `{MASTER_TEAM_BRAND_FILE}`: {e}")
        return False


def load_master_plat_kendaraan():
    data = _read_json_safe(MASTER_PLAT_FILE)
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return list(data.values())
    return DEFAULT_PLATS


def save_master_plat_kendaraan(plat_list):
    write_json_atomic(MASTER_PLAT_FILE, plat_list)
    trigger_auto_supabase_backup("Plat Kendaraan")


def load_master_spgs():
    data = _read_json_safe(MASTER_SPG_FILE)
    return data if isinstance(data, list) else get_scheduled_spg_names() or DEFAULT_SPGS


def save_master_spgs(spgs):
    write_json_atomic(MASTER_SPG_FILE, spgs)
    persist_master_spg_names(spgs)
    trigger_auto_supabase_backup("Master Nama SPG")


def _spg_name_key(name: str) -> str:
    return " ".join(str(name or "").strip().casefold().split())


def load_spg_photos() -> dict:
    photos = _read_json_safe(MASTER_SPG_PHOTOS_FILE)
    if not isinstance(photos, dict):
        return {}
    return {
        _spg_name_key(name): photo
        for name, photo in photos.items()
        if _spg_name_key(name) and isinstance(photo, dict)
    }


def get_spg_photo_bytes(name: str, photos: dict | None = None) -> bytes | None:
    photo_map = photos if isinstance(photos, dict) else load_spg_photos()
    photo = photo_map.get(_spg_name_key(name))
    if not isinstance(photo, dict):
        return None
    encoded = photo.get("data")
    if not isinstance(encoded, str) or not encoded:
        return None
    try:
        return base64.b64decode(encoded, validate=True)
    except (ValueError, base64.binascii.Error):
        return None


def prepare_spg_photo(uploaded_file) -> dict:
    photo_bytes = uploaded_file.getvalue()
    if not photo_bytes:
        raise ValueError("File foto kosong.")
    if len(photo_bytes) > 8 * 1024 * 1024:
        raise ValueError("Ukuran foto maksimal 8 MB.")

    from PIL import Image, ImageOps

    try:
        with Image.open(BytesIO(photo_bytes)) as source_image:
            if source_image.format not in {"JPEG", "PNG", "WEBP"}:
                raise ValueError("Format foto harus JPEG, PNG, atau WebP.")
            if source_image.width * source_image.height > 25_000_000:
                raise ValueError("Resolusi foto terlalu besar.")
            image = ImageOps.exif_transpose(source_image).convert("RGB")
            image.thumbnail((600, 600))
            output = BytesIO()
            image.save(output, format="JPEG", quality=82, optimize=True)
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError("File foto tidak dapat dibaca sebagai gambar.") from exc

    return {
        "mime_type": "image/jpeg",
        "data": base64.b64encode(output.getvalue()).decode("ascii"),
    }


def save_spg_photo(name: str, uploaded_file) -> None:
    clean_name = str(name or "").strip()
    if not clean_name:
        raise ValueError("Pilih nama SPG terlebih dahulu.")
    photos = load_spg_photos()
    photos[_spg_name_key(clean_name)] = {
        "name": clean_name,
        **prepare_spg_photo(uploaded_file),
    }
    write_json_atomic(MASTER_SPG_PHOTOS_FILE, photos)
    trigger_auto_supabase_backup("Foto SPG")


def delete_spg_photo(name: str) -> None:
    photos = load_spg_photos()
    photos.pop(_spg_name_key(name), None)
    write_json_atomic(MASTER_SPG_PHOTOS_FILE, photos)
    trigger_auto_supabase_backup("Foto SPG")


def persist_master_spg_names(spgs):
    details = _read_json_safe(SCHEDULE_DETAIL_FILE)
    details = details if isinstance(details, dict) else {}
    details["master_spg_names"] = list(spgs) if isinstance(spgs, list) else []
    write_json_atomic(SCHEDULE_DETAIL_FILE, details)


def load_master_supervisors():
    data = _read_json_safe(MASTER_SUPERVISI_FILE)
    if not isinstance(data, list):
        access_data = _read_json_safe(MASTER_AKSES_FILE)
        supervisor_pins = (
            access_data.get("supervisi_pins", {})
            if isinstance(access_data, dict)
            else {}
        )
        data = list(supervisor_pins) if isinstance(supervisor_pins, dict) else []

    names = []
    seen = set()
    for value in data:
        name = str(value or "").strip()
        if name and name.casefold() not in seen:
            names.append(name)
            seen.add(name.casefold())
    return names


def save_master_supervisors(names):
    cleaned = []
    seen = set()
    for value in names if isinstance(names, list) else []:
        name = str(value or "").strip()
        if name and name.casefold() not in seen:
            cleaned.append(name)
            seen.add(name.casefold())
    write_json_atomic(MASTER_SUPERVISI_FILE, cleaned)
    trigger_auto_supabase_backup("Master Supervisi")


def load_master_bumo() -> list[str]:
    """Membaca daftar Merk / Brand dari Master_Bumo.xlsx untuk quick search BUMO."""
    if not os.path.exists(MASTER_BUMO_FILE):
        return []
    try:
        df_bumo = _cached_read_excel(MASTER_BUMO_FILE, _file_mtime(MASTER_BUMO_FILE))
        if df_bumo is None or df_bumo.empty:
            return []

        col_merk = next(
            (
                c
                for c in df_bumo.columns
                if "merk" in str(c).casefold() or "brand" in str(c).casefold()
            ),
            df_bumo.columns[1] if len(df_bumo.columns) > 1 else df_bumo.columns[0],
        )

        items = []
        seen = set()
        for val in df_bumo[col_merk].dropna().astype(str):
            clean_val = val.strip()
            if clean_val and clean_val.casefold() not in {"nan", "none", "-"}:
                if clean_val.casefold() not in seen:
                    seen.add(clean_val.casefold())
                    items.append(clean_val)
        return items
    except Exception:
        return []
