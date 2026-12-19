from datetime import datetime, timezone
import hashlib
import json


def normalize_value(val):
    if isinstance(val, datetime):
        dt = val if val.tzinfo else val.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    return val


def rows_digest(rows, sort_rows: bool = False) -> str:
    norm = [tuple(normalize_value(x) for x in r) for r in rows]
    if sort_rows:
        norm.sort(key=lambda r: tuple("" if v is None else str(v) for v in r))
    payload = json.dumps(norm, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()