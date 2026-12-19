import argparse
import csv
from pathlib import Path
import psycopg

TABLES = [
    ("customers", ["id", "name"]),
    ("warehouses", ["id", "name", "city"]),
    ("parcels", ["id", "customer_id", "status", "weight_g"]),
    ("tracking_events", ["id", "parcel_id", "warehouse_id", "event_type", "event_time"]),
]


def load_pg(dsn: str, schema_path: Path, data_dir: Path) -> None:
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(schema_path.read_text(encoding="utf-8"))
            for table, cols in TABLES:
                csv_path = data_dir / f"{table}.csv"
                copy_sql = f"COPY {table} ({', '.join(cols)}) FROM STDIN WITH (FORMAT csv, HEADER true)"
                with cur.copy(copy_sql) as copy:
                    with csv_path.open("r", encoding="utf-8") as f:
                        while chunk := f.read(65536):
                            copy.write(chunk)
            cur.execute("ANALYZE;")
        conn.commit()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dsn", required=True, help="Например: dbname=parceltrack_small")
    parser.add_argument("--schema", type=Path, default=Path("sql/pg/schema.sql"))
    parser.add_argument("--data-dir", type=Path, required=True)
    args = parser.parse_args()
    load_pg(args.dsn, args.schema, args.data_dir)


if __name__ == "__main__":
    main()