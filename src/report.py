import csv
import json
import textwrap
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

ROOT = Path(".")
RESULTS = ROOT / "results"
FIGURES = RESULTS / "figures"
REPORT = ROOT / "report" / "report.pdf"
SIZES = ("small", "large")
ENGINES = ("pg", "sqlite")
SCENARIOS = ("A", "B")
QUERIES = tuple(f"Q{i}" for i in range(1, 7))
PAGE_COUNT = 7


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_report_data() -> tuple[dict, list[dict[str, str]], list[dict[str, str]], dict]:
    measurements = read_csv(RESULTS / "measurements.csv")
    summary = read_csv(RESULTS / "summary.csv")
    index_build = read_csv(RESULTS / "index_build_times.csv")
    if len(measurements) != 336 or len(summary) != 24 or len(index_build) != 28:
        raise ValueError("Unexpected measurement, summary, or index-timing row count")

    stats = {
        (row["dataset_size"], row["engine"], row["query"]): row
        for row in summary
    }
    if len(stats) != 24:
        raise ValueError("Summary does not contain all 24 size/engine/query combinations")

    metadata = {
        size: json.loads((RESULTS / f"meta_{size}.json").read_text(encoding="utf-8"))
        for size in SIZES
    }
    for size in SIZES:
        for scenario in SCENARIOS:
            for engine in ENGINES:
                for query in QUERIES:
                    plan = RESULTS / "plans" / size / scenario / engine / f"{query}.txt"
                    if not plan.is_file() or plan.stat().st_size == 0:
                        raise ValueError(f"Missing execution plan: {plan}")
    for image in ("engine_comparison.png", "index_impact.png"):
        if not (FIGURES / image).is_file():
            raise ValueError(f"Missing report chart: {FIGURES / image}")

    return metadata, measurements, index_build, stats


def q5_parameters(size: str) -> tuple[str, str, str, int]:
    path = ROOT / "data" / size / "tracking_events.csv"
    event_type = None
    timestamps = []
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if event_type is None:
                event_type = row["event_type"]
            if row["event_type"] == event_type:
                timestamps.append(row["event_time"])
    if not event_type or not timestamps:
        raise ValueError(f"Could not derive Q5 parameters from {path}")

    start = min(timestamps)
    start_dt = datetime.strptime(start, "%Y-%m-%d %H:%M:%S")
    end = (start_dt + timedelta(days=14)).strftime("%Y-%m-%d %H:%M:%S")
    count = sum(1 for value in timestamps if start <= value < end)
    return event_type, start, end, count


def page_shell(pdf: PdfPages, title: str, page_number: int, subtitle: str = ""):
    fig = plt.figure(figsize=(8.27, 11.69))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_axis_off()
    ax.text(
        0.085, 0.958, title, transform=ax.transAxes,
        fontsize=18, fontweight="bold", color="#17365d", va="top",
    )
    ax.plot([0.085, 0.915], [0.927, 0.927], transform=ax.transAxes, color="#5b9bd5", lw=1.2)
    if subtitle:
        ax.text(
            0.085, 0.907, subtitle, transform=ax.transAxes,
            fontsize=9, color="#555555", va="top",
        )
    ax.text(
        0.5, 0.035, f"ParcelTrack Bench  |  19.12.2026  |  {page_number}/{PAGE_COUNT}",
        transform=ax.transAxes, fontsize=8, color="#777777", ha="center",
    )
    return fig, ax


def add_paragraph(
    ax,
    y: float,
    text: str,
    *,
    fontsize: float = 9.2,
    width: int = 102,
    x: float = 0.09,
    color: str = "#222222",
    gap: float = 0.012,
) -> float:
    wrapped = textwrap.fill(text, width=width, break_long_words=False)
    ax.text(
        x, y, wrapped, transform=ax.transAxes, va="top",
        fontsize=fontsize, color=color, linespacing=1.28,
    )
    line_count = wrapped.count("\n") + 1
    line_height = fontsize * 1.28 / (11.69 * 72)
    return y - line_count * line_height - gap


def add_heading(ax, y: float, text: str, fontsize: float = 11.5) -> float:
    ax.text(
        0.09, y, text, transform=ax.transAxes, va="top",
        fontsize=fontsize, fontweight="bold", color="#17365d",
    )
    return y - fontsize * 1.45 / (11.69 * 72) - 0.012


def add_table(
    ax,
    cell_text: list[list[str]],
    column_labels: list[str],
    bbox: list[float],
    *,
    fontsize: float = 8.0,
    col_widths: list[float] | None = None,
):
    table = ax.table(
        cellText=cell_text,
        colLabels=column_labels,
        cellLoc="center",
        colLoc="center",
        bbox=bbox,
        colWidths=col_widths,
    )
    table.auto_set_font_size(False)
    table.set_fontsize(fontsize)
    for (row, _), cell in table.get_celld().items():
        cell.set_edgecolor("#b7c9d6")
        if row == 0:
            cell.set_facecolor("#17365d")
            cell.get_text().set_color("white")
            cell.get_text().set_fontweight("bold")
        else:
            cell.set_facecolor("#f2f6fa" if row % 2 == 0 else "white")
    return table


def save_page(pdf: PdfPages, fig) -> None:
    pdf.savefig(fig, bbox_inches="tight")
    plt.close(fig)


def add_chart_page(
    pdf: PdfPages,
    title: str,
    page_number: int,
    intro: str,
    chart_path: Path,
) -> None:
    fig, ax = page_shell(pdf, title, page_number)
    add_paragraph(ax, 0.885, intro, fontsize=10, width=100)
    image_ax = fig.add_axes([0.06, 0.08, 0.88, 0.40])
    image_ax.imshow(plt.imread(chart_path))
    image_ax.set_axis_off()
    save_page(pdf, fig)


def build_report() -> None:
    metadata, measurements, index_build, stats = load_report_data()
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    q5 = {size: q5_parameters(size) for size in SIZES}

    with PdfPages(REPORT) as pdf:
        pdf_info = pdf.infodict()
        pdf_info["Title"] = "Лабораторная работа №2: PostgreSQL vs SQLite"
        pdf_info["Subject"] = "Воспроизводимый бенчмарк запросов ParcelTrack"
        pdf_info["Creator"] = "ParcelTrack Bench report generator"

        # 1. Executive summary
        fig, ax = page_shell(pdf, "Лабораторная работа №2", 1, "Database Benchmark: PostgreSQL vs SQLite")
        ax.text(
            0.09, 0.85, "ParcelTrack: сравнение запросов и индексов",
            transform=ax.transAxes, fontsize=16, fontweight="bold", color="#1f4e79", va="top",
        )
        y = 0.785
        y = add_heading(ax, y, "Краткое резюме")
        y = add_paragraph(
            ax, y,
            "Проведено локальное сравнение PostgreSQL и файловой SQLite на двух синтетических "
            "наборах данных. Измерены запросы Q1–Q6 в сценариях A (без дополнительных индексов) "
            "и B (с дополнительными индексами). Основная метрика — клиентское время выполнения "
            "SELECT вместе с получением всех строк.",
            fontsize=10,
        )
        y = add_paragraph(
            ax, y,
            "Матрица содержит 336 фактических замеров: 2 размера данных × 2 СУБД × 2 состояния "
            "индексов × 6 запросов × 7 измеряемых прогонов. Для каждой комбинации перед замерами "
            "выполнены два прогрева. Содержимое ответов PostgreSQL и SQLite совпало по контрольным "
            "суммам во всех сравниваемых группах.",
            fontsize=10,
        )
        y = add_heading(ax, y - 0.01, "Главные наблюдения")
        y = add_paragraph(
            ax, y,
            "Дополнительные индексы улучшили медиану в 21 из 24 комбинаций «объём × СУБД × запрос». "
            "Исключения: Q2 на большом наборе в обеих СУБД и Q6 в SQLite на большом наборе. "
            "Это ожидаемо допустимый результат: индекс не обязан ускорять каждый запрос.",
            fontsize=10,
        )
        y = add_paragraph(
            ax, y,
            "Наиболее заметный эффект наблюдался в селективных запросах Q1 и Q3. Для широкого Q2 "
            "большая доля возвращаемых строк делает последовательное чтение конкурентоспособным. "
            "Для Q6 SQLite продолжает обрабатывать всю таблицу событий и строить временную "
            "структуру сортировки даже при наличии индекса.",
            fontsize=10,
        )
        y = add_heading(ax, y - 0.01, "Область применимости")
        add_paragraph(
            ax, y,
            "Результаты описывают только локальное однопользовательское чтение на одном компьютере "
            "и конкретных настройках. Это не универсальный рейтинг PostgreSQL и SQLite.",
            fontsize=10,
        )
        save_page(pdf, fig)

        # 2. Data and workload
        fig, ax = page_shell(pdf, "Данные и набор запросов", 2)
        y = 0.89
        y = add_paragraph(
            ax, y,
            "Данные созданы собственным генератором с фиксированными seed. Один и тот же CSV-набор "
            "для каждого объёма загружен в обе СУБД; равенство строк проверено по таблицам.",
            fontsize=9.2,
        )
        y = add_paragraph(
            ax, y,
            "В обеих схемах заданы первичные и внешние ключи, NOT NULL и проверки статуса и "
            "положительного веса. В SQLite внешние ключи включались при загрузке; проверка "
            "нарушений не обнаружила. Время хранится с точностью до секунды и интерпретируется как UTC.",
            fontsize=8.7,
        )
        data_rows = []
        for size in SIZES:
            meta = metadata[size]
            counts = meta["counts"]
            data_rows.append([
                size, str(meta["seed"]), f'{counts["customers"]:,}',
                str(counts["warehouses"]), f'{counts["parcels"]:,}',
                f'{counts["tracking_events"]:,}',
                f'{meta["delivered_share"] * 100:.2f}%',
            ])
        add_table(
            ax, data_rows,
            ["Набор", "Seed", "Клиенты", "Склады", "Посылки", "События", "Delivered"],
            [0.08, 0.69, 0.84, 0.13],
            fontsize=7.8,
            col_widths=[0.11, 0.09, 0.14, 0.11, 0.14, 0.15, 0.16],
        )
        y = 0.66
        for size in SIZES:
            meta = metadata[size]
            y = add_paragraph(
                ax, y,
                f'{size.capitalize()}: {meta["counts"]["parcels_without_events"]:,} посылок без '
                f'событий; выбранная посылка id={meta["hot_parcel_id"]} имеет '
                f'{meta["hot_parcel_events"]} событий.',
                fontsize=8.8,
            )
        y = add_heading(ax, y, "Запросы")
        query_descriptions = [
            "Q1 — история посылки id=1, сортировка по id.",
            "Q2 — все доставленные посылки; широкая выборка.",
            "Q3 — последние 10 событий той же посылки по времени и id.",
            "Q4 — число событий и уникальных посылок по складам.",
            "Q5 — события заданного типа в полуоткрытом временном диапазоне.",
            "Q6 — три последних события каждого склада через оконную функцию.",
        ]
        for description in query_descriptions:
            y = add_paragraph(ax, y, f"• {description}", fontsize=8.6, width=106, gap=0.004)
        y = add_heading(ax, y - 0.003, "Параметры Q5")
        for size in SIZES:
            event_type, start, end, result_count = q5[size]
            y = add_paragraph(
                ax, y,
                f'{size.capitalize()}: event_type={event_type}; [{start}, {end}); '
                f'{result_count:,} строк. Для одного объёма эти параметры одинаковы '
                f'для обеих СУБД и сценариев.',
                fontsize=8.3, width=108, gap=0.004,
            )
        add_paragraph(
            ax, y - 0.003,
            "Сценарий B добавляет шесть индексов: по status посылки; по parcel_id/id и "
            "parcel_id/event_time/id для Q1/Q3; по warehouse_id/parcel_id для Q4; "
            "по event_type/event_time/id для Q5; по warehouse_id/event_time/id для Q6.",
            fontsize=8.2, width=108,
        )
        save_page(pdf, fig)

        # 3. Method and engine comparison chart
        add_chart_page(
            pdf,
            "Методика и сравнение СУБД",
            3,
            "Соединение открывалось до начала замера. Таймер time.perf_counter() охватывал "
            "выполнение SELECT и fetchall(); генерация, загрузка, печать и EXPLAIN в замер "
            "не входили. Среда: macOS 26.5.1, Apple M5, 16 ГБ RAM, SSD; Python 3.15.3, "
            "PostgreSQL 17.12 (shared_buffers=128MB, work_mem=4MB, synchronous_commit=on), "
            "SQLite 3.51.0. На графике показаны медианы по семи прогонам; логарифмическая шкала "
            "помогает сравнить запросы с разными временами выполнения.",
            FIGURES / "engine_comparison.png",
        )

        # 4. Index impact chart
        add_chart_page(
            pdf,
            "Влияние дополнительных индексов",
            4,
            "Каждая панель показывает медиану сценариев A и B для своего объёма и движка. "
            "Индексы ускорили выборочные запросы, но не дали общего выигрыша на широком Q2 "
            "и на Q6 в SQLite для большого набора. Значение speedup в таблице рассчитывается "
            "как median(A) / median(B): выше 1 — быстрее в B, ниже 1 — медленнее.",
            FIGURES / "index_impact.png",
        )

        # 5. Large dataset medians and index costs
        fig, ax = page_shell(pdf, "Сводные численные результаты", 5)
        ax.text(
            0.09, 0.887, "Большой набор: медианы A/B и ускорение",
            transform=ax.transAxes, fontsize=11, fontweight="bold", color="#17365d", va="top",
        )
        large_rows = []
        for engine in ENGINES:
            for query in QUERIES:
                row = stats[("large", engine, query)]
                large_rows.append([
                    "PostgreSQL" if engine == "pg" else "SQLite",
                    query, row["median_a_ms"], row["median_b_ms"], row["speedup_a_over_b"],
                ])
        add_table(
            ax, large_rows,
            ["СУБД", "Запрос", "A, мс", "B, мс", "A/B, ×"],
            [0.08, 0.51, 0.84, 0.33],
            fontsize=7.7,
            col_widths=[0.27, 0.15, 0.18, 0.18, 0.16],
        )
        ax.text(
            0.09, 0.475, "Стоимость создания шести индексов и отдельного ANALYZE",
            transform=ax.transAxes, fontsize=10.3, fontweight="bold", color="#17365d", va="top",
        )
        index_totals = defaultdict(lambda: {"indexes": 0.0, "analyze": 0.0})
        for row in index_build:
            key = (row["engine"], row["dataset_size"])
            if row["step"] == "ANALYZE":
                index_totals[key]["analyze"] += float(row["elapsed_ms"])
            else:
                index_totals[key]["indexes"] += float(row["elapsed_ms"])
        cost_rows = []
        for engine, size in (("pg", "small"), ("sqlite", "small"), ("pg", "large"), ("sqlite", "large")):
            values = index_totals[(engine, size)]
            cost_rows.append([
                "PostgreSQL" if engine == "pg" else "SQLite",
                size,
                f'{values["indexes"]:.2f}',
                f'{values["analyze"]:.2f}',
            ])
        add_table(
            ax, cost_rows,
            ["СУБД", "Набор", "6 индексов, мс", "ANALYZE, мс"],
            [0.16, 0.24, 0.68, 0.15],
            fontsize=8.0,
            col_widths=[0.32, 0.18, 0.27, 0.23],
        )
        add_paragraph(
            ax, 0.125,
            "Время построения индексов измерялось отдельно от SELECT. Эти затраты являются "
            "стоимостью подготовки сценария B и не включены во время запросов.",
            fontsize=8.5, width=105,
        )
        save_page(pdf, fig)

        # 6. Plan analysis
        fig, ax = page_shell(pdf, "Что показывают планы выполнения", 6)
        y = 0.89
        y = add_paragraph(
            ax, y,
            "Ниже — планы большого набора. Для PostgreSQL сохранён EXPLAIN (ANALYZE, BUFFERS), "
            "для SQLite — EXPLAIN QUERY PLAN. Планы фиксируют выбор оптимизатора; сами планы "
            "снимались отдельно от измеряемых прогонов.",
            fontsize=9,
        )
        plan_notes = [
            "Q1. A: обе СУБД сканируют tracking_events. B: PostgreSQL использует bitmap scan "
            "через idx_events_parcel_time_id, SQLite — поиск по idx_events_parcel_id. "
            f"Медиана: PostgreSQL {stats[('large','pg','Q1')]['median_a_ms']}→"
            f"{stats[('large','pg','Q1')]['median_b_ms']} мс; SQLite "
            f"{stats[('large','sqlite','Q1')]['median_a_ms']}→"
            f"{stats[('large','sqlite','Q1')]['median_b_ms']} мс.",
            "Q2. PostgreSQL оставляет последовательное чтение в A и B, поскольку возвращается "
            "около 81.7% посылок. SQLite в B выбирает idx_parcels_status, но широкая выборка "
            "не даёт выигрыша: обе медианы B немного выше A.",
            "Q3. A требует полного сканирования и сортировки. В B оба движка используют "
            "idx_events_parcel_time_id; PostgreSQL всё ещё применяет top-N sort, SQLite "
            "получает упорядоченные события по индексу. Это один из наиболее ускорившихся запросов.",
            "Q4. PostgreSQL в A выполняет hash join и внешнюю сортировку с временным spill "
            "(около 4.1 МБ); в B использует индексный порядок и merge join. SQLite в B делает "
            "поиск по покрывающему idx_events_wh_parcel, но временные B-tree для DISTINCT и "
            "сортировки остаются.",
            "Q5. В A оба движка сканируют события. В B PostgreSQL использует bitmap index scan "
            "по idx_events_type_time_id, SQLite — индексный поиск по типу и диапазону времени. "
            "Сортировка по id остаётся отдельной операцией.",
            "Q6. PostgreSQL в B читает события через idx_events_wh_time_id и использует "
            "incremental sort перед оконной агрегацией. SQLite также читает индекс, но продолжает "
            "строить временную сортировку; на большом наборе его медиана ухудшилась примерно на 13%.",
        ]
        for note in plan_notes:
            y = add_paragraph(ax, y, note, fontsize=8.45, width=113, gap=0.011)
        add_paragraph(
            ax, y - 0.005,
            "Файлы планов для обоих размеров находятся в results/plans/{small,large}/{A,B}/{pg,sqlite}/.",
            fontsize=8.2,
        )
        save_page(pdf, fig)

        # 7. Conclusions, scaling, limitations
        fig, ax = page_shell(pdf, "Выводы, масштабирование и воспроизводимость", 7)
        y = 0.89
        y = add_paragraph(
            ax, y,
            "При увеличении числа событий с 10 000 до 100 000 время широких проходов и агрегаций "
            "в основном растёт примерно пропорционально объёму. Индексированные Q1/Q3 на большом "
            "наборе остаются близкими по времени к малому: они читают небольшую часть таблицы.",
            fontsize=9,
        )
        growth_rows = []
        for query in QUERIES:
            vals = []
            for engine in ENGINES:
                for scenario in SCENARIOS:
                    small = float(stats[("small", engine, query)][f"median_{scenario.lower()}_ms"])
                    large = float(stats[("large", engine, query)][f"median_{scenario.lower()}_ms"])
                    vals.append(f"{large / small:.1f}")
            growth_rows.append([query, *vals])
        add_table(
            ax, growth_rows,
            ["Запрос", "PG A", "PG B", "SQLite A", "SQLite B"],
            [0.09, 0.60, 0.82, 0.18],
            fontsize=8.0,
            col_widths=[0.16, 0.19, 0.19, 0.23, 0.23],
        )
        y = 0.565
        y = add_heading(ax, y, "Выводы")
        conclusions = [
            "Индексация полезна прежде всего для селективных фильтров и упорядоченных выборок; "
            "широкий Q2 не обязан выигрывать от индекса.",
            "Самый заметный отрицательный эффект B получен у Q6 SQLite на large; план показывает "
            "сохранение временной сортировки при чтении всех событий.",
            "Время построения индексов — отдельная цена подготовки. Её следует учитывать вместе "
            "с частотой чтения и изменением данных, а не только со временем SELECT.",
        ]
        for item in conclusions:
            y = add_paragraph(ax, y, f"• {item}", fontsize=8.5, width=106, gap=0.004)
        y = add_heading(ax, y - 0.004, "Ограничения")
        y = add_paragraph(
            ax, y,
            "Синтетические данные, один компьютер, локальное однопользовательское чтение, "
            "фиксированная версия СУБД и конкретные настройки. Прогрев кэширует страницы; "
            "очень малые времена чувствительны к фоновым нагрузкам. Выводы нельзя переносить "
            "на конкурентную нагрузку или другие конфигурации без отдельного эксперимента.",
            fontsize=8.3, width=108, gap=0.006,
        )
        y = add_heading(ax, y, "Повторение эксперимента")
        add_paragraph(
            ax, y,
            "Версии среды и дата прогона записаны в results/environment.txt. Генератор принимает "
            "объём и seed; загрузчики читают data/{small,large}/*.csv. Для каждого набора и "
            "движка выполните A (drop_indexes.sql, ANALYZE), затем B (indexes.sql, ANALYZE), "
            "и запустите src/benchmark.py с --warmup 2 --runs 7. Таблица и графики строятся "
            "командой: uv run --locked python src/charts.py.",
            fontsize=8.3, width=108,
        )
        save_page(pdf, fig)

    print(f"Report written to {REPORT}")


if __name__ == "__main__":
    build_report()
