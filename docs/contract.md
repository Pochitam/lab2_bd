# Контракт эксперимента ParcelTrack

## Цель и объём

Сравнить PostgreSQL и SQLite на одинаковых наборах данных и запросах Q1–Q6.
Для каждого объёма исследуются два сценария:

- **A** — без дополнительных индексов; первичные ключи и их обязательные
  индексы сохраняются.
- **B** — с шестью дополнительными индексами из `sql/*/indexes.sql`.

Между A и B не меняются схема, данные и параметры запросов.

## Схема

Схемы находятся в `sql/pg/schema.sql` и `sql/sqlite/schema.sql`.

| Таблица | Поля |
| --- | --- |
| `customers` | `id` — PK, `name` — NOT NULL |
| `warehouses` | `id` — PK, `name`, `city` — NOT NULL |
| `parcels` | `id` — PK, `customer_id` — FK на `customers`, `status`, `weight_g` — NOT NULL |
| `tracking_events` | `id` — PK, `parcel_id` — FK на `parcels`, `warehouse_id` — FK на `warehouses`, `event_type`, `event_time` — NOT NULL |

`parcels.status` допускает `created`, `in_transit` и `delivered`;
`weight_g` должен быть положительным целым числом. PostgreSQL использует
`BIGINT` для идентификаторов и `TIMESTAMP` для времени. SQLite использует
`INTEGER` и хранит время в ISO 8601 `TEXT`. Время генерируется в UTC с точностью
до секунды; значение PostgreSQL `TIMESTAMP` интерпретируется как UTC.

При загрузке SQLite включается `PRAGMA foreign_keys = ON`. Проверка обеих
SQLite-баз показала целостность `ok` и отсутствие нарушений внешних ключей.

## Наборы данных и генерация

Генератор — `src/generate.py`. Он принимает `--volume` и `--seed`, записывает
табличные CSV в `data/<volume>/` и факты генерации в
`results/meta_<volume>.json`.

| Набор | Seed | Customers | Warehouses | Parcels | Tracking events | Delivered | Посылки без событий |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| small | 42 | 500 | 20 | 2 000 | 10 000 | 82.55% | 400 |
| large | 142 | 5 000 | 20 | 20 000 | 100 000 | 81.69% | 4 548 |

События распределяются по посылкам и складам неравномерно. В каждом наборе
гарантирована «горячая» посылка `id = 1`, используемая в Q1 и Q3:

- small: 32 события;
- large: 27 событий.

Полные количества событий по типам и диапазоны времени сохранены в JSON
метаданных.

## Запросы и параметры

SQL-запросы PostgreSQL и SQLite находятся в `sql/pg/queries.sql` и
`sql/sqlite/queries.sql`; семантика вариантов одинакова.

| Запрос | Результат |
| --- | --- |
| Q1 | История посылки `id = 1`: `id`, `warehouse_id`, `event_type`, `event_time`, порядок по `id`. |
| Q2 | Все доставленные посылки: `id`, `customer_id`, `status`, `weight_g`; порядок не фиксирован. |
| Q3 | Последние 10 событий посылки `id = 1`, порядок `event_time DESC, id DESC`. |
| Q4 | По каждому складу с событиями — число событий и уникальных посылок; `JOIN`, `GROUP BY`, порядок по складу. |
| Q5 | События заданного типа за период `[start, end)`, порядок по `id`. |
| Q6 | До трёх последних событий каждого склада; оконная функция `ROW_NUMBER`, порядок по складу и позиции. |

Для Q5 параметры детерминированно выбираются по CSV соответствующего набора:
тип — первый встретившийся `event_type`, начало — минимальное время событий
этого типа, конец — начало плюс 14 дней.

| Набор | `event_type` | Интервал UTC | Строк результата |
| --- | --- | --- | ---: |
| small | `created` | `[2026-03-01 00:04:59, 2026-03-15 00:04:59)` | 444 |
| large | `departed` | `[2026-03-01 00:00:56, 2026-03-15 00:00:56)` | 4 654 |

Для одного набора параметры Q5 одинаковы в обеих СУБД и сценариях A/B.

## Индексы и сценарии

Дополнительные индексы в A удаляются скриптами `sql/pg/drop_indexes.sql` и
`sql/sqlite/drop_indexes.sql`. Сценарий B задают следующие индексы:

| Индекс | Колонки | Основная цель |
| --- | --- | --- |
| `idx_events_parcel_id` | `tracking_events(parcel_id, id)` | Q1 |
| `idx_parcels_status` | `parcels(status)` | Q2 |
| `idx_events_parcel_time_id` | `tracking_events(parcel_id, event_time DESC, id DESC)` | Q3 |
| `idx_events_wh_parcel` | `tracking_events(warehouse_id, parcel_id)` | Q4 |
| `idx_events_type_time_id` | `tracking_events(event_type, event_time, id)` | Q5 |
| `idx_events_wh_time_id` | `tracking_events(warehouse_id, event_time DESC, id DESC)` | Q6 |

Назначение индекса не гарантирует его использование оптимизатором или ускорение
запроса. Время создания каждого индекса и отдельного `ANALYZE` фиксируется в
`results/index_build_times.csv`, вне замеров SELECT.

## Методика измерений

- Все измерения выполняются последовательно на одном компьютере с локальным
  PostgreSQL и файловой SQLite, не `:memory:`.
- Соединение открывается до замера. Используется `time.perf_counter()`;
  интервал включает выполнение SELECT и получение всех строк через `fetchall()`.
- На каждую комбинацию выполняются 2 прогрева и 7 измеряемых прогонов.
- Матрица: 2 объёма × 2 СУБД × 2 сценария × 6 запросов = 48 комбинаций,
  всего 336 измерений.
- Генерация, загрузка, построение графиков и вычисление digest не входят в
  измеряемый интервал. Для Q2, где порядок результата не задан, строки
  нормализуются и сортируются при проверке вне таймера.
- PostgreSQL планы снимаются через `EXPLAIN (ANALYZE, BUFFERS)`, SQLite —
  через `EXPLAIN QUERY PLAN`. Планы хранятся отдельно от CSV замеров.
- Результаты PostgreSQL и SQLite, а также A/B для одинаковых параметров
  сверяются по числу строк и digest.

Паспорт машины, версии СУБД и значимые настройки приведены в
`results/environment.txt`.

## Выходные файлы

- `results/measurements.csv` — исходные 336 замеров, число строк и digest;
- `results/summary.csv` — медиана, минимум и максимум A/B, ускорение;
- `results/index_build_times.csv` — время шести `CREATE INDEX` и `ANALYZE`
  для каждого движка и объёма;
- `results/plans/<volume>/<scenario>/<engine>/Q1.txt`–`Q6.txt` — планы запросов;
- `results/figures/engine_comparison.png` — сравнение PostgreSQL и SQLite;
- `results/figures/index_impact.png` — сравнение сценариев A/B;
- `report/report.pdf` — итоговый отчёт, 7 страниц.

Ускорение рассчитывается как `median(A) / median(B)`: значение больше 1
означает ускорение в B, меньше 1 — замедление. Индекс может не ускорять запрос;
это не считается ошибкой, если план и результаты корректно объяснены.
