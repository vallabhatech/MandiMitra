BEGIN;
SET LOCAL search_path=mandi,pg_catalog;
ALTER TABLE ingestion_runs ADD COLUMN manifest_checksum text, ADD COLUMN terms_reference text, ADD COLUMN scope jsonb, ADD COLUMN source_start date, ADD COLUMN source_end date;
ALTER TABLE observations ADD COLUMN source_record_id text, ADD COLUMN source_line int;
CREATE INDEX observation_provider_id ON observations(source,source_record_id) WHERE source_record_id IS NOT NULL;
CREATE VIEW delayed_forecast_metrics AS
SELECT f.market_id,f.commodity_id,f.variety_id,f.grade,f.source,f.price_unit,f.model_version,f.horizon_days,
 count(*) AS predictions,count(o.modal_price) AS scored,avg(abs(f.estimate-o.modal_price)) AS mae,
 avg((o.modal_price BETWEEN f.lower_bound AND f.upper_bound)::int) AS interval_coverage
FROM forecasts f LEFT JOIN observations o ON f.market_id=o.market_id AND f.commodity_id=o.commodity_id
 AND f.variety_id IS NOT DISTINCT FROM o.variety_id AND f.grade IS NOT DISTINCT FROM o.grade
 AND f.source=o.source AND f.target_date=o.observation_date AND f.price_unit=o.price_unit AND f.currency=o.currency AND o.quality='observed'
WHERE f.target_date<=(now() AT TIME ZONE 'UTC')::date
GROUP BY f.market_id,f.commodity_id,f.variety_id,f.grade,f.source,f.price_unit,f.model_version,f.horizon_days;
COMMIT;
