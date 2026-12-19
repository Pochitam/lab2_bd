import argparse
import csv
import json
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import psycopg

from config import experiment_int, postgres_dsn, sqlite_path
from plans import save_query_plan
from verify import rows_digest

MEASUREMENT_COLUMNS = [
    "dataset_size",
    "engine",
    "scenario",
    "query",
    "run",
    "elapsed_ms",
    "row_count",
    "digest",
]


def load_queries(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    queries: dict[str, str] = {}
    current_id = None
    buf: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("-- Q") and ":" in stripped:
            if current_id and buf:
                queries[current_id] = "\n".join(buf).strip()
            current_id = stripped.split(":", 1)[0].replace("--", "").strip()
            buf = []
        else:
            buf.append(line)
    if current_id and buf:
        queries[current_id] = "\n".join(buf).strip()
    return queries


def pick_q5_params(data_dir: Path) -> tuple[str, str, str]:
    events_path = data_dir / "tracking_events.csv"
    timestamps = []
    event_type = None
    with events_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if event_type is None:
                event_type = row["event_type"]
            if row["event_type"] == event_type:
                timestamps.append(row["event_time"])
    timestamps.sort()
    start_dt = datetime.strptime(timestamps[0], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    end_dt = start_dt + timedelta(days=14)
    return (
        event_type or "delivered",
        start_dt.strftime("%Y-%m-%d %H:%M:%S"),
        end_dt.strftime("%Y-%m-%d %H:%M:%S"),
    )


def bind_pg(sql: str, params: dict) -> tuple[str, tuple]:
    order = ["parcel_id", "event_type", "start_ts", "end_ts"]
    out = sql
    args = []
    for key in order:
        token = f":{key}"
        if token in out:
            out = out.replace(token, "%s")
            args.append(params[key])
    return out, tuple(args)


def run_suite(
    engine: str,
    volume: str,
    scenario: str,
    dsn: str | None,
    sqlite_path: Path | None,
    queries_path: Path,
    warmup: int,
    runs: int,
    out_csv: Path,
    plans_dir: Path,
) -> None:
    meta = json.loads((Path("results") / f"meta_{volume}.json").read_text(encoding="utf-8"))
    q5_type, q5_start, q5_end = pick_q5_params(Path("data") / volume)
    params = {
        "parcel_id": int(meta["hot_parcel_id"]),
        "event_type": q5_type,
        "start_ts": q5_start,
        "end_ts": q5_end,
    }
    queries = load_queries(queries_path)
    sort_map = {"Q1": False, "Q2": True, "Q3": False, "Q4": False, "Q5": False, "Q6": False}

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    plan_target = plans_dir / volume / scenario / engine
    plan_target.mkdir(parents=True, exist_ok=True)

    write_header = not out_csv.exists() or out_csv.stat().st_size == 0
    if not write_header:
        with out_csv.open("r", newline="", encoding="utf-8") as f:
            existing_header = next(csv.reader(f), [])
        if existing_header != MEASUREMENT_COLUMNS:
            raise ValueError(f"Incompatible measurements CSV header in {out_csv}")
    rows_to_write = []

    if engine == "pg":
        assert dsn
        conn = psycopg.connect(dsn)
        cur = conn.cursor()
    else:
        assert sqlite_path
        conn = sqlite3.connect(sqlite_path)
        conn.execute("PRAGMA foreign_keys = ON;")
        cur = conn.cursor()

    try:
        for qid, raw_sql in queries.items():
            if engine == "pg":
                sql, bound = bind_pg(raw_sql, params)
            else:
                sql, bound = raw_sql, params

            # Планы снимаем строго вне замеров
            save_query_plan(cur, engine, sql, bound, plan_target / f"{qid}.txt")

            # Прогрев
            for _ in range(warmup):
                cur.execute(sql, bound)
                cur.fetchall()

            # Измеряемые прогоны
            digest = ""
            row_count = 0
            for run_idx in range(1, runs + 1):
                t0 = time.perf_counter()
                cur.execute(sql, bound)
                fetched = cur.fetchall()
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                row_count = len(fetched)
                digest = rows_digest(fetched, sort_rows=sort_map.get(qid, False))
                rows_to_write.append([
                    volume, engine, scenario, qid, run_idx,
                    f"{elapsed_ms:.4f}", row_count, digest,
                ])
    finally:
        cur.close()
        conn.close()

    with out_csv.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if write_header:
            w.writerow(MEASUREMENT_COLUMNS)
        w.writerows(rows_to_write)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", choices=["pg", "sqlite"], required=True)
    parser.add_argument("--volume", choices=["small", "large"], required=True)
    parser.add_argument("--scenario", choices=["A", "B"], required=True)
    parser.add_argument("--dsn")
    parser.add_argument("--sqlite-path", type=Path)
    parser.add_argument("--queries", type=Path, required=True)
    parser.add_argument("--warmup", type=int)
    parser.add_argument("--runs", type=int)
    parser.add_argument("--out-csv", type=Path, default=Path("results/measurements.csv"))
    parser.add_argument("--plans-dir", type=Path, default=Path("results/plans"))
    args = parser.parse_args()
    try:
        args.warmup = (
            args.warmup
            if args.warmup is not None
            else experiment_int("BENCHMARK_WARMUP", 2, 0)
        )
        args.runs = (
            args.runs
            if args.runs is not None
            else experiment_int("BENCHMARK_RUNS", 7, 1)
        )
    except ValueError as exc:
        parser.error(str(exc))
    if args.warmup < 0:
        parser.error("--warmup must be at least 0")
    if args.runs < 1:
        parser.error("--runs must be at least 1")
    if args.engine == "pg":
        args.dsn = postgres_dsn(args.volume, args.dsn)
        if not args.dsn:
            parser.error("укажите --dsn, PG_SMALL_DSN/PG_LARGE_DSN или POSTGRES_DSN")
    else:
        args.sqlite_path = sqlite_path(args.volume, args.sqlite_path)
    run_suite(
        engine=args.engine,
        volume=args.volume,
        scenario=args.scenario,
        dsn=args.dsn,
        sqlite_path=args.sqlite_path,
        queries_path=args.queries,
        warmup=args.warmup,
        runs=args.runs,
        out_csv=args.out_csv,
        plans_dir=args.plans_dir,
    )


if __name__ == "__main__":
    main()