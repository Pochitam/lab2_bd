-- Q1: История выбранной посылки
SELECT id, warehouse_id, event_type, event_time
FROM tracking_events
WHERE parcel_id = :parcel_id
ORDER BY id;

-- Q2: Все доставленные посылки
SELECT id, customer_id, status, weight_g
FROM parcels
WHERE status = 'delivered';

-- Q3: Последние 10 событий той же посылки
SELECT id, warehouse_id, event_type, event_time
FROM tracking_events
WHERE parcel_id = :parcel_id
ORDER BY event_time DESC, id DESC
LIMIT 10;

-- Q4: Статистика по складам с событиями
SELECT
    w.id,
    w.name,
    COUNT(e.id) AS events_count,
    COUNT(DISTINCT e.parcel_id) AS unique_parcels
FROM warehouses w
JOIN tracking_events e ON e.warehouse_id = w.id
GROUP BY w.id, w.name
ORDER BY w.id;

-- Q5: События заданного типа за период [start_ts, end_ts)
SELECT id, parcel_id, warehouse_id, event_type, event_time
FROM tracking_events
WHERE event_type = :event_type
  AND event_time >= :start_ts
  AND event_time < :end_ts
ORDER BY id;

-- Q6: Три последних события каждого склада
WITH ranked AS (
    SELECT
        warehouse_id,
        id AS event_id,
        parcel_id,
        event_time,
        ROW_NUMBER() OVER (
            PARTITION BY warehouse_id
            ORDER BY event_time DESC, id DESC
        ) AS rn
    FROM tracking_events
)
SELECT warehouse_id, event_id, parcel_id, event_time
FROM ranked
WHERE rn <= 3
ORDER BY warehouse_id, rn;