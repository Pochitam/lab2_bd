import argparse
import csv
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from config import data_seed

EVENT_TYPES = ["created", "arrived", "sorted", "departed", "delivered"]


def generate_dataset(volume: str, seed: int, out_dir: Path, meta_path: Path) -> None:
    if volume == "small":
        n_customers, n_warehouses, n_parcels, n_events = 500, 20, 2_000, 10_000
    elif volume == "large":
        n_customers, n_warehouses, n_parcels, n_events = 5_000, 20, 20_000, 100_000
    else:
        raise ValueError(f"Unknown volume: {volume}")

    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta_path.parent.mkdir(parents=True, exist_ok=True)

    cities = [
        "Moscow", "Saint Petersburg", "Kazan", "Novosibirsk", "Yekaterinburg",
        "Nizhny Novgorod", "Samara", "Perm", "Omsk", "Voronezh",
    ]

    with (out_dir / "customers.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "name"])
        for i in range(1, n_customers + 1):
            w.writerow([i, f"Customer {i}"])

    with (out_dir / "warehouses.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "name", "city"])
        for i in range(1, n_warehouses + 1):
            w.writerow([i, f"WH-{i:02d}", cities[i % len(cities)]])

    delivered_count = 0
    parcel_statuses = {}
    with (out_dir / "parcels.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "customer_id", "status", "weight_g"])
        for i in range(1, n_parcels + 1):
            customer_id = rng.randint(1, n_customers)
            r = rng.random()
            if r < 0.82:
                status = "delivered"
                delivered_count += 1
            elif r < 0.93:
                status = "in_transit"
            else:
                status = "created"
            parcel_statuses[i] = status
            weight_g = int(rng.paretovariate(2.2) * 500) + 100
            w.writerow([i, customer_id, status, weight_g])

    # Неравномерные веса складов и посылок (часть посылок оставляем без событий)
    wh_weights = [rng.paretovariate(1.3) for _ in range(n_warehouses)]
    wh_ids = list(range(1, n_warehouses + 1))

    active_parcel_ids = [i for i in range(1, n_parcels + 1) if rng.random() > 0.08]
    parcel_weights = [rng.paretovariate(1.2) for _ in active_parcel_ids]

    hot_parcel_id = active_parcel_ids[0]
    hot_events_target = rng.randint(20, 40)

    base_dt = datetime(2026, 3, 1, 0, 0, 0, tzinfo=timezone.utc)
    span_seconds = 60 * 24 * 3600

    event_counts_by_parcel = {hot_parcel_id: 0}
    event_type_counts = {t: 0 for t in EVENT_TYPES}
    min_ts = None
    max_ts = None

    with (out_dir / "tracking_events.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "parcel_id", "warehouse_id", "event_type", "event_time"])

        event_id = 1
        # Гарантируем хотя бы одну посылку с 15-50 событиями
        for _ in range(hot_events_target):
            wh_id = rng.choices(wh_ids, weights=wh_weights, k=1)[0]
            et = rng.choice(EVENT_TYPES)
            dt = base_dt + timedelta(seconds=rng.randrange(span_seconds))
            ts = dt.strftime("%Y-%m-%d %H:%M:%S")
            w.writerow([event_id, hot_parcel_id, wh_id, et, ts])
            event_counts_by_parcel[hot_parcel_id] += 1
            event_type_counts[et] += 1
            min_ts = ts if min_ts is None or ts < min_ts else min_ts
            max_ts = ts if max_ts is None or ts > max_ts else max_ts
            event_id += 1

        while event_id <= n_events:
            parcel_id = rng.choices(active_parcel_ids, weights=parcel_weights, k=1)[0]
            wh_id = rng.choices(wh_ids, weights=wh_weights, k=1)[0]
            et = rng.choice(EVENT_TYPES)
            dt = base_dt + timedelta(seconds=rng.randrange(span_seconds))
            ts = dt.strftime("%Y-%m-%d %H:%M:%S")
            w.writerow([event_id, parcel_id, wh_id, et, ts])
            event_counts_by_parcel[parcel_id] = event_counts_by_parcel.get(parcel_id, 0) + 1
            event_type_counts[et] += 1
            min_ts = ts if min_ts is None or ts < min_ts else min_ts
            max_ts = ts if max_ts is None or ts > max_ts else max_ts
            event_id += 1

    meta = {
        "volume": volume,
        "seed": seed,
        "counts": {
            "customers": n_customers,
            "warehouses": n_warehouses,
            "parcels": n_parcels,
            "tracking_events": n_events,
            "parcels_without_events": n_parcels - len(event_counts_by_parcel),
        },
        "delivered_share": round(delivered_count / n_parcels, 4),
        "hot_parcel_id": hot_parcel_id,
        "hot_parcel_events": event_counts_by_parcel[hot_parcel_id],
        "event_type_counts": event_type_counts,
        "event_time_utc_range": [min_ts, max_ts],
    }
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--volume", choices=["small", "large"], required=True)
    parser.add_argument("--seed", type=int)
    args = parser.parse_args()

    try:
        seed = data_seed(args.volume, args.seed)
    except ValueError as exc:
        parser.error(str(exc))

    generate_dataset(
        volume=args.volume,
        seed=seed,
        out_dir=Path("data") / args.volume,
        meta_path=Path("results") / f"meta_{args.volume}.json",
    )


if __name__ == "__main__":
    main()