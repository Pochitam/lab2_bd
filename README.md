# ParcelTrack Bench: PostgreSQL vs SQLite

Лабораторная работа №2 по сравнению производительности PostgreSQL и SQLite на
синтетических данных службы доставки ParcelTrack. Исследуются запросы Q1–Q6,
два размера данных и два состояния индексов.

## Участники и вклад

| ФИО | Технический вклад |
| --- | --- |
| Кудрявуева Мария | Схемы PostgreSQL и SQLite, генератор и загрузчики, индексы A/B, замеры индексации и планы EXPLAIN. |
| Кузьмина Александра | Запросы Q1–Q6, бенчмарк, проверка результатов, сводка, графики и PDF-отчёт. |

## Результаты эксперимента

Последний полный локальный прогон выполнен 19.12.2026 на одном компьютере:

- 2 размера данных × 2 СУБД × 2 сценария × 6 запросов × 7 замеров = **336 замеров**;
- перед каждой комбинацией выполнено 2 прогревочных запуска;
- результаты запросов совпали по контрольным суммам между СУБД и сценариями;
- планы выполнения сохранены в `results/plans/`;
- сводка, графики и PDF-отчёт находятся в `results/` и `report/`.

Основные результаты:

- `results/measurements.csv` — исходные замеры;
- `results/summary.csv` — медианы, минимум, максимум и ускорение A/B;
- `results/index_build_times.csv` — время создания индексов и `ANALYZE`;
- `results/figures/engine_comparison.png` — сравнение движков;
- `results/figures/index_impact.png` — влияние индексов;
- `report/report.pdf` — итоговый отчёт на 7 страниц.

Полный паспорт окружения и параметры прогона: `results/environment.txt`.

## Схема и данные

Используются таблицы `customers`, `warehouses`, `parcels` и
`tracking_events`. В схемах заданы первичные и внешние ключи, ограничения
`NOT NULL`; статус посылки ограничен допустимыми значениями, вес должен быть
положительным целым числом. В SQLite при загрузке включается
`PRAGMA foreign_keys = ON`.

| Таблица | Small | Large |
| --- | ---: | ---: |
| `customers` | 500 | 5 000 |
| `warehouses` | 20 | 20 |
| `parcels` | 2 000 | 20 000 |
| `tracking_events` | 10 000 | 100 000 |

Seed и фактические метаданные генерации записаны в
`results/meta_small.json` и `results/meta_large.json`:

- `small`: seed 42, доля `delivered` — 82.55%, 400 посылок без событий;
- `large`: seed 142, доля `delivered` — 81.69%, 4 548 посылок без событий.

Генератор создаёт CSV-файлы в `data/small/` и `data/large/`. Данные имеют
неравномерное распределение по посылкам и складам; в каждом наборе есть
посылка с 15–50 событиями. Время событий хранится с точностью до секунды и
интерпретируется как UTC.

### Запросы

- **Q1** — все события выбранной посылки, порядок по `id`;
- **Q2** — все доставленные посылки;
- **Q3** — последние 10 событий той же посылки по `event_time DESC, id DESC`;
- **Q4** — число событий и уникальных посылок по складам;
- **Q5** — события выбранного типа в полуоткрытом временном диапазоне
  `[start, end)`;
- **Q6** — до трёх последних событий каждого склада с оконной функцией.

Для Q1 и Q3 используется `parcel_id = 1`: 32 события в `small` и 27 в `large`.
Параметры Q5 детерминированно выбираются из CSV генератора и сохраняются в
отчёте:

- `small`: тип `created`, период
  `[2026-03-01 00:04:59, 2026-03-15 00:04:59)`;
- `large`: тип `departed`, период
  `[2026-03-01 00:00:56, 2026-03-15 00:00:56)`.

Для каждого объёма параметры Q5 одинаковы для PostgreSQL, SQLite и сценариев
A/B.

## Требования и установка

Нужны Python версии не ниже указанной в `pyproject.toml`, `uv`, SQLite и
локальный PostgreSQL. Установите зависимости:

```sh
uv sync --locked
```

`src/config.py` читает DSN, пути к SQLite, seed и параметры бенчмарка из
переменных окружения; аргументы командной строки имеют приоритет. Сам файл
`.env` автоматически не загружается. Чтобы использовать шаблон, скопируйте его
один раз (не перезаписывая уже настроенный `.env`) и экспортируйте переменные
в текущую оболочку:

```sh
if [ ! -e .env ]; then cp .env.example .env; fi
set -a
. ./.env
set +a
```

Для локального PostgreSQL, настроенного на подключение текущего пользователя,
шаблон содержит DSN баз `parceltrack_small` и `parceltrack_large`. Если сервер
требует пользователя или пароль, настройте DSN в игнорируемом `.env`; не
записывайте реальные пароли в README, `.env.example` или другие файлы
репозитория.

`PG_SMALL_DSN` и `PG_LARGE_DSN` выбираются через `--volume` в загрузчике или
по `--volume`/`--engine pg` в бенчмарке. Аналогично `SQLITE_SMALL_PATH` и
`SQLITE_LARGE_PATH` используются для SQLite. `DATA_SEED_SMALL`,
`DATA_SEED_LARGE`, `BENCHMARK_WARMUP` и `BENCHMARK_RUNS` задают значения по
умолчанию; соответствующие CLI-флаги их переопределяют.

Создайте базы PostgreSQL, если их ещё нет:

```sh
createdb parceltrack_small
createdb parceltrack_large
```

Используйте выделенные учебные базы: `sql/pg/schema.sql` удаляет существующие
таблицы в выбранной базе с `CASCADE`. Загрузчик SQLite удаляет указанный файл
базы перед созданием новой.

## Полный запуск

Команды выполняются из корня проекта.

### 1. Сгенерировать оба набора

```sh
uv run --locked python src/generate.py --volume small
uv run --locked python src/generate.py --volume large
```

Seed можно задать переменными `DATA_SEED_SMALL`/`DATA_SEED_LARGE` или
переопределить аргументом `--seed`.

### 2. Загрузить одинаковые CSV в PostgreSQL и SQLite

```sh
uv run --locked python src/load_pg.py --volume small --data-dir data/small
uv run --locked python src/load_pg.py --volume large --data-dir data/large

uv run --locked python src/load_sqlite.py --volume small --data-dir data/small
uv run --locked python src/load_sqlite.py --volume large --data-dir data/large
```

Загрузчики выполняют `ANALYZE` после загрузки. SQLite loader включает внешние
ключи. Флаги `--dsn` и `--db` позволяют переопределить соответствующие пути и
подключения из окружения.

### 3. Сценарий A — без дополнительных индексов

Для каждого объёма удалите дополнительные индексы и обновите статистику.
Первичные ключи и связанные с ними обязательные индексы остаются.

```sh
psql "$PG_SMALL_DSN" -v ON_ERROR_STOP=1 -f sql/pg/drop_indexes.sql -c "ANALYZE;"
psql "$PG_LARGE_DSN" -v ON_ERROR_STOP=1 -f sql/pg/drop_indexes.sql -c "ANALYZE;"

sqlite3 data/small.sqlite3 < sql/sqlite/drop_indexes.sql
sqlite3 data/small.sqlite3 "ANALYZE;"
sqlite3 data/large.sqlite3 < sql/sqlite/drop_indexes.sql
sqlite3 data/large.sqlite3 "ANALYZE;"
```

### 4. Сценарий B — с дополнительными индексами

После замеров A создайте индексы и снова обновите статистику. Индексы определены
в `sql/pg/indexes.sql` и `sql/sqlite/indexes.sql`.

```sh
psql "$PG_SMALL_DSN" -v ON_ERROR_STOP=1 -f sql/pg/indexes.sql -c "ANALYZE;"
psql "$PG_LARGE_DSN" -v ON_ERROR_STOP=1 -f sql/pg/indexes.sql -c "ANALYZE;"

sqlite3 data/small.sqlite3 < sql/sqlite/indexes.sql
sqlite3 data/small.sqlite3 "ANALYZE;"
sqlite3 data/large.sqlite3 < sql/sqlite/indexes.sql
sqlite3 data/large.sqlite3 "ANALYZE;"
```

В B используются индексы по `parcels.status`, `tracking_events.parcel_id`,
`(parcel_id, event_time, id)`, `(warehouse_id, parcel_id)`,
`(event_type, event_time, id)` и `(warehouse_id, event_time, id)`.
Отдельные времена `CREATE INDEX` и `ANALYZE` записываются в
`results/index_build_times.csv`; они не входят во время SELECT.

Чтобы повторно снять время построения индексов, запускайте таймеры вместо
обычных команд шага 4, пока базы находятся в A. Выполните для каждого объёма;
`ANALYZE` заносите отдельной строкой:

```sh
psql "$PG_SMALL_DSN" -X -v ON_ERROR_STOP=1 <<'SQL'
\timing on
\i sql/pg/indexes.sql
ANALYZE;
SQL

sqlite3 data/small.sqlite3 <<'SQL'
.timer on
.read sql/sqlite/indexes.sql
ANALYZE;
SQL
```

Для `large` используйте `PG_LARGE_DSN` и `data/large.sqlite3`.
В `index_build_times.csv` сохраняйте отдельную строку для каждого из шести
индексов и одну для `ANALYZE`; время записывайте в миллисекундах. Эти таймеры
обслуживают DDL отдельно от матрицы замеров SELECT.

### 5. Выполнить замеры

Перед полным повторным прогоном архивируйте существующий
`results/measurements.csv`: `benchmark.py` **добавляет строки в конец файла**.
Начинайте прогон с нового или пустого CSV. Не запускайте матрицу повторно в
файл, уже содержащий замеры.

Каждую команду выполните один раз. Параметры прогрева и измерений заданы
явно:

```sh
# Scenario A
uv run --locked python src/benchmark.py --engine pg --volume small --scenario A --queries sql/pg/queries.sql --out-csv results/measurements.csv
uv run --locked python src/benchmark.py --engine sqlite --volume small --scenario A --queries sql/sqlite/queries.sql --out-csv results/measurements.csv
uv run --locked python src/benchmark.py --engine pg --volume large --scenario A --queries sql/pg/queries.sql --out-csv results/measurements.csv
uv run --locked python src/benchmark.py --engine sqlite --volume large --scenario A --queries sql/sqlite/queries.sql --out-csv results/measurements.csv

# Переключите обе СУБД и оба набора в сценарий B по шагу 4.

# Scenario B
uv run --locked python src/benchmark.py --engine pg --volume small --scenario B --queries sql/pg/queries.sql --out-csv results/measurements.csv
uv run --locked python src/benchmark.py --engine sqlite --volume small --scenario B --queries sql/sqlite/queries.sql --out-csv results/measurements.csv
uv run --locked python src/benchmark.py --engine pg --volume large --scenario B --queries sql/pg/queries.sql --out-csv results/measurements.csv
uv run --locked python src/benchmark.py --engine sqlite --volume large --scenario B --queries sql/sqlite/queries.sql --out-csv results/measurements.csv
```

Итого в CSV должно быть 336 строк данных: 48 комбинаций по 7 прогонов. Таймер
включает `execute` и `fetchall`; соединение открыто заранее. Контрольная сумма
результата вычисляется после остановки таймера. Бенчмарк также сохраняет планы
до прогрева и замеров:

```text
results/plans/<small|large>/<A|B>/<pg|sqlite>/Q1.txt ... Q6.txt
```

PostgreSQL планы снимаются через `EXPLAIN (ANALYZE, BUFFERS)`, SQLite — через
`EXPLAIN QUERY PLAN`. Для отчёта по требованиям достаточно планов большого
набора до и после индексации.

### 6. Проверить результаты, построить сводку и отчёт

После полного прогона:

```sh
uv run --locked python src/charts.py
uv run --locked python src/report.py
```

`charts.py` проверяет матрицу, число прогонов, количество строк и совпадение
контрольных сумм, затем создаёт `results/summary.csv` и два графика в
`results/figures/`. Ускорение рассчитывается как `median(A) / median(B)`;
значение меньше 1 означает, что B оказался медленнее A.
`report.py` собирает `report/report.pdf` из CSV, планов и графиков.

## CSV и другие выходные файлы

Для сдачи используйте:

- `results/measurements.csv` — исходные замеры с `elapsed_ms`, числом строк и digest;
- `results/summary.csv` — медианы, минимум, максимум и ускорение A/B;
- `results/index_build_times.csv` — отдельное время построения индексов и `ANALYZE`.

CSV-файлы `data/<size>/` — воспроизводимые входные данные генератора. Файлы
`*.sqlite3` и реальные `.env` не добавляйте в репозиторий. Старые
`*.bak.csv` — резервные артефакты предыдущих запусков, не используйте их вместо
основных результатов и не включайте в комплект сдачи.

## Структура проекта

```text
docs/contract.md        контракт данных и эксперимента
sql/pg/                 PostgreSQL: схема, запросы, индексы и откат
sql/sqlite/             SQLite: схема, запросы, индексы и откат
src/generate.py         генерация CSV и метаданных
src/config.py           настройки из окружения и CLI-переопределения
src/load_pg.py          загрузка в PostgreSQL и ANALYZE
src/load_sqlite.py      загрузка в SQLite и ANALYZE
src/benchmark.py        прогрев, замеры и digest
src/plans.py            получение и сохранение планов запросов
src/charts.py           сводка и графики
src/report.py           генерация PDF-отчёта
tests/                  проверки настроек и выгрузки планов
data/                   CSV-наборы small и large
results/                замеры, метаданные, планы и графики
report/report.pdf       итоговый отчёт
```
