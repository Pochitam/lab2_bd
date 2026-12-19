import os
from pathlib import Path
from typing import Literal

Volume = Literal["small", "large"]
PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _environment_value(name: str) -> str | None:
    value = os.environ.get(name, "").strip()
    return value or None


def _configured_path(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


def postgres_dsn(
    volume: Volume | None = None,
    override: str | None = None,
) -> str | None:
    if override:
        return override
    names = [f"PG_{volume.upper()}_DSN"] if volume else []
    names.append("POSTGRES_DSN")
    return next((value for name in names if (value := _environment_value(name))), None)


def sqlite_path(volume: Volume | None = None, override: Path | None = None) -> Path | None:
    if override is not None:
        return override

    names = [f"SQLITE_{volume.upper()}_PATH"] if volume else []
    names.append("SQLITE_PATH")
    value = next((value for name in names if (value := _environment_value(name))), None)
    if value:
        return _configured_path(value)
    if volume:
        return PROJECT_ROOT / "data" / f"{volume}.sqlite3"
    return None


def data_seed(volume: Volume, override: int | None = None) -> int:
    if override is not None:
        return override

    setting = f"DATA_SEED_{volume.upper()}"
    value = _environment_value(setting) or _environment_value("DATA_SEED")
    if value is None:
        return 42
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{setting} / DATA_SEED must be an integer") from exc


def experiment_int(name: str, default: int, minimum: int) -> int:
    value = _environment_value(name)
    if value is None:
        return default
    try:
        result = int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if result < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    return result
