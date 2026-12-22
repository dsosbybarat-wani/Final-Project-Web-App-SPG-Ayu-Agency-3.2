

def _sanitize_json_payload(value):
    if isinstance(value, dict):
        return {str(k): _sanitize_json_payload(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize_json_payload(v) for v in value]
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if hasattr(value, "item"):
        try:
            return _sanitize_json_payload(value.item())
        except Exception:
            pass
    return value


WIB_TIMEZONE = timezone(timedelta(hours=7))
WIB_TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"


def _parse_waktu_datetime(value):
    if pd.isna(value):
        return pd.NaT

    text = str(value).strip()
    if not text:
        return pd.NaT
    if text.casefold().endswith("(wib)"):
        text = text[:-5].strip()

    day_first = bool(re.match(r"^\d{1,2}[-/]\d{1,2}[-/]\d{4}", text))
    parsed = pd.to_datetime(text, errors="coerce", dayfirst=day_first)
    if pd.isna(parsed):
        return pd.NaT
    if getattr(parsed, "tzinfo", None) is not None:
        parsed = parsed.tz_convert(WIB_TIMEZONE).tz_localize(None)
    return parsed


def _parse_waktu_series(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series.apply(_parse_waktu_datetime), errors="coerce")


def _format_waktu_wib(value) -> str:
    parsed = _parse_waktu_datetime(value)
    if pd.isna(parsed):
        raise ValueError(f"Format tanggal/waktu tidak valid: {value!r}")
    return f"{parsed.strftime(WIB_TIMESTAMP_FORMAT)} (WIB)"


def _format_schedule_date(value) -> str:
    if value is None or pd.isna(value):
        return ""
    raw_value = str(value).strip()
    if not raw_value:
        return ""
    normalized = re.sub(r"\s*\(WIB\)\s*$", "", raw_value, flags=re.IGNORECASE)
    if not normalized:
        return ""
    # DD-MM-YYYY (format Excel jadwal) tidak boleh dibaca sebagai MM-DD-YYYY.
    parsed = _schedule_entry.parse_schedule_date(normalized)
    if parsed is None:
        iso = re.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}", normalized)
        parsed = pd.to_datetime(normalized, errors="coerce", dayfirst=not iso)
    if pd.isna(parsed):
        raise ValueError(f"Format tanggal jadwal tidak valid: {value!r}")
    return parsed.strftime("%Y-%m-%d")


def _schedule_date_header(value) -> str:
    # Format header kolom tanggal yang dipakai schedule_entry.date_column().
    formatted = _format_schedule_date(value)
    return f"{formatted} 00:00:00" if formatted else formatted


def _normalize_schedule_date_header(value) -> str:
    if isinstance(value, (date, datetime, pd.Timestamp)):
        return _schedule_date_header(value)
    label = str(value).strip()
    if re.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:\b|[ T])", label):
        return _schedule_date_header(label)
    return label


def _normalize_waktu_to_wib(series: pd.Series) -> pd.Series:
    normalized = []
    invalid_rows = []
    for row_number, value in enumerate(series.tolist(), start=2):
        parsed = _parse_waktu_datetime(value)
        if pd.isna(parsed):
            invalid_rows.append(row_number)
            normalized.append("")
        else:
            normalized.append(f"{parsed.strftime(WIB_TIMESTAMP_FORMAT)} (WIB)")

    if invalid_rows:
        rows = ", ".join(str(row) for row in invalid_rows[:10])
        more = " dan lainnya" if len(invalid_rows) > 10 else ""
        raise ValueError(
            "Format Waktu tidak valid pada baris "
            f"{rows}{more}. Gunakan YYYY-MM-DD HH:MM:SS (WIB)."
        )
    return pd.Series(normalized, index=series.index, dtype="object")
