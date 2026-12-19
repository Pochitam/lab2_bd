CREATE INDEX IF NOT EXISTS idx_events_parcel_id
    ON tracking_events (parcel_id, id);

CREATE INDEX IF NOT EXISTS idx_parcels_status
    ON parcels (status);

CREATE INDEX IF NOT EXISTS idx_events_parcel_time_id
    ON tracking_events (parcel_id, event_time DESC, id DESC);

CREATE INDEX IF NOT EXISTS idx_events_wh_parcel
    ON tracking_events (warehouse_id, parcel_id);

CREATE INDEX IF NOT EXISTS idx_events_type_time_id
    ON tracking_events (event_type, event_time, id);

CREATE INDEX IF NOT EXISTS idx_events_wh_time_id
    ON tracking_events (warehouse_id, event_time DESC, id DESC);