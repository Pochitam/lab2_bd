import argparse
import csv
from pathlib import Path
import sqlite3

from config import sqlite_path

TABLES = [
    ("customers", ["id", "name"]),
    ("warehouses", ["id", "name", "city"]),
    ("parcels", ["id", "customer_id", "status", "weight_g"]),
    ("tracking_events", ["id", "parcel_id", "warehouse_id", "event_type", "event_time"]),
]


def load_sqlite(db_path: Path, schema_path: Path, data_dir: Path) -> None:
    if db_path.exists():
        db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.executescript(schema_path.read_text(encoding="utf-8"))

        for table, cols in TABLES:
            csv_path = data_dir / f"{table}.csv"
            with csv_path.open("r", encoding="utf-8", newline="") as f:
                rows = list(csv.reader(f))[1:]
            placeholders = ",".join(["?"] * len(cols))
            conn.executemany(
                f"INSERT INTO {table} ({','.join(cols)}) VALUES ({placeholders})",
                rows,
            )

        conn.execute("ANALYZE;")
        conn.commit()
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", type=Path, help="Путь к базе; переопределяет настройки окружения")
    parser.add_argument("--volume", choices=["small", "large"], help="Выбор SQLITE_SMALL_PATH или SQLITE_LARGE_PATH")
    parser.add_argument("--schema", type=Path, default=Path("sql/sqlite/schema.sql"))
    parser.add_argument("--data-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.db is None and args.volume is None:
        parser.error("укажите --db или --volume")
    db_path = sqlite_path(args.volume, args.db)
    if db_path is None:
        parser.error("не удалось определить путь SQLite")
    load_sqlite(db_path, args.schema, args.data_dir)


if __name__ == "__main__":
    main()