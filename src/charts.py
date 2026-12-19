import csv
from collections import defaultdict
from itertools import product
from pathlib import Path
from statistics import median

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

SIZES = ("small", "large")
ENGINES = ("pg", "sqlite")
SCENARIOS = ("A", "B")
QUERIES = tuple(f"Q{i}" for i in range(1, 7))
RUNS = tuple(str(i) for i in range(1, 8))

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
SUMMARY_COLUMNS = [
    "dataset_size",
    "engine",
    "query",
    "median_a_ms",
    "min_a_ms",
    "max_a_ms",
    "median_b_ms",
    "min_b_ms",
    "max_b_ms",
    "speedup_a_over_b",
]


def load_measurements(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != MEASUREMENT_COLUMNS:
            raise ValueError(f"Unexpected measurements CSV header in {path}")
        rows = list(reader)

    expected_keys = set(product(SIZES, ENGINES, SCENARIOS, QUERIES))
    grouped: dict[tuple[str, str, str, str], list[dict[str, str]]] = defaultdict(list)
    result_digests: dict[tuple[str, str], set[str]] = defaultdict(set)
    result_counts: dict[tuple[str, str], set[int]] = defaultdict(set)

    for row in rows:
        key = (row["dataset_size"], row["engine"], row["scenario"], row["query"])
        if key not in expected_keys:
            raise ValueError(f"Unexpected measurement combination: {key}")
        if row["run"] not in RUNS:
            raise ValueError(f"Unexpected run number for {key}: {row['run']}")
        try:
            elapsed_ms = float(row["elapsed_ms"])
            row_count = int(row["row_count"])
        except ValueError as exc:
            raise ValueError(f"Invalid numeric measurement for {key}") from exc
        if elapsed_ms <= 0 or row_count < 0 or not row["digest"]:
            raise ValueError(f"Invalid measurement values for {key}")

        grouped[key].append(row)
        result_digests[(row["dataset_size"], row["query"])].add(row["digest"])
        result_counts[(row["dataset_size"], row["query"])].add(row_count)

    if set(grouped) != expected_keys:
        missing = sorted(expected_keys - set(grouped))
        raise ValueError(f"Missing measurement combinations: {missing}")

    for key, group in grouped.items():
        if len(group) != len(RUNS) or {row["run"] for row in group} != set(RUNS):
            raise ValueError(f"Expected runs 1–7 exactly once for {key}")

    for key, digests in result_digests.items():
        if len(digests) != 1:
            raise ValueError(f"Result digests disagree across engines/scenarios for {key}")
    for key, counts in result_counts.items():
        if len(counts) != 1:
            raise ValueError(f"Result row counts disagree across engines/scenarios for {key}")

    return rows


def calculate_summary(rows: list[dict[str, str]]) -> tuple[list[dict[str, str]], dict]:
    grouped: dict[tuple[str, str, str, str], list[float]] = defaultdict(list)
    for row in rows:
        key = (row["dataset_size"], row["engine"], row["scenario"], row["query"])
        grouped[key].append(float(row["elapsed_ms"]))

    stats = {
        key: {
            "median": median(values),
            "min": min(values),
            "max": max(values),
        }
        for key, values in grouped.items()
    }

    summary = []
    for size, engine, query in product(SIZES, ENGINES, QUERIES):
        before = stats[(size, engine, "A", query)]
        after = stats[(size, engine, "B", query)]
        if after["median"] <= 0:
            raise ValueError(f"Cannot calculate speedup for {(size, engine, query)}")
        summary.append({
            "dataset_size": size,
            "engine": engine,
            "query": query,
            "median_a_ms": f"{before['median']:.4f}",
            "min_a_ms": f"{before['min']:.4f}",
            "max_a_ms": f"{before['max']:.4f}",
            "median_b_ms": f"{after['median']:.4f}",
            "min_b_ms": f"{after['min']:.4f}",
            "max_b_ms": f"{after['max']:.4f}",
            "speedup_a_over_b": f"{before['median'] / after['median']:.4f}",
        })

    return summary, stats


def write_summary(summary: list[dict[str, str]], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=SUMMARY_COLUMNS)
        writer.writeheader()
        writer.writerows(summary)


def plot_engine_comparison(stats: dict, output_path: Path) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(14, 9), sharex=True)
    x = list(range(len(QUERIES)))
    width = 0.36

    for row_idx, size in enumerate(SIZES):
        for col_idx, scenario in enumerate(SCENARIOS):
            ax = axes[row_idx][col_idx]
            for engine_idx, engine in enumerate(ENGINES):
                values = [
                    stats[(size, engine, scenario, query)]["median"]
                    for query in QUERIES
                ]
                offset = (engine_idx - 0.5) * width
                label = "PostgreSQL" if engine == "pg" else "SQLite"
                ax.bar([i + offset for i in x], values, width, label=label)

            ax.set_title(f"{size.capitalize()}, сценарий {scenario}")
            ax.set_xticks(x, QUERIES)
            ax.set_yscale("log")
            ax.set_ylabel("Медианное время, мс (лог. шкала)")
            ax.grid(axis="y", alpha=0.25)
            ax.legend()

    fig.suptitle("Сравнение PostgreSQL и SQLite по запросам Q1–Q6")
    fig.tight_layout()
    fig.savefig(output_path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def plot_index_impact(stats: dict, output_path: Path) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(14, 9), sharex=True)
    x = list(range(len(QUERIES)))
    width = 0.36

    for row_idx, size in enumerate(SIZES):
        for col_idx, engine in enumerate(ENGINES):
            ax = axes[row_idx][col_idx]
            for scenario_idx, scenario in enumerate(SCENARIOS):
                values = [
                    stats[(size, engine, scenario, query)]["median"]
                    for query in QUERIES
                ]
                offset = (scenario_idx - 0.5) * width
                ax.bar([i + offset for i in x], values, width, label=f"Сценарий {scenario}")

            engine_name = "PostgreSQL" if engine == "pg" else "SQLite"
            ax.set_title(f"{size.capitalize()}, {engine_name}")
            ax.set_xticks(x, QUERIES)
            ax.set_yscale("log")
            ax.set_ylabel("Медианное время, мс (лог. шкала)")
            ax.grid(axis="y", alpha=0.25)
            ax.legend()

    fig.suptitle("Влияние дополнительных индексов на время запросов")
    fig.tight_layout()
    fig.savefig(output_path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    results_dir = Path("results")
    figures_dir = results_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    rows = load_measurements(results_dir / "measurements.csv")
    summary, stats = calculate_summary(rows)
    write_summary(summary, results_dir / "summary.csv")
    plot_engine_comparison(stats, figures_dir / "engine_comparison.png")
    plot_index_impact(stats, figures_dir / "index_impact.png")
    print(f"Summarized {len(rows)} measurements into {len(summary)} rows.")
    print(f"Charts saved to {figures_dir}.")


if __name__ == "__main__":
    main()
