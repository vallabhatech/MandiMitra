BEGIN;
SET LOCAL search_path=mandi,pg_catalog;
CREATE TABLE model_registry(version text PRIMARY KEY,name text NOT NULL,source_checksum text NOT NULL,feature_version text NOT NULL,training_start date NOT NULL,training_end date NOT NULL,metrics jsonb NOT NULL,approved_by text NOT NULL,approved_at timestamptz DEFAULT now(),enabled boolean DEFAULT true,CHECK(training_end>=training_start));
CREATE TABLE forecasts(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),market_id uuid NOT NULL REFERENCES markets,commodity_id uuid NOT NULL REFERENCES commodities,variety_id uuid,grade text,source text NOT NULL,price_unit text NOT NULL,currency text NOT NULL CHECK(currency='INR'),model_version text NOT NULL REFERENCES model_registry,generated_at timestamptz DEFAULT now(),data_through_date date NOT NULL,target_date date NOT NULL,horizon_days int NOT NULL CHECK(horizon_days IN (1,3,7)),estimate numeric NOT NULL,lower_bound numeric NOT NULL,upper_bound numeric NOT NULL,explanation text NOT NULL,CHECK(lower_bound>=0 AND lower_bound<=estimate AND estimate<=upper_bound),CHECK(target_date>data_through_date));
CREATE INDEX forecast_pair ON forecasts(market_id,commodity_id,horizon_days,target_date,generated_at DESC);
GRANT SELECT ON forecasts,model_registry TO mandi_request;
COMMIT;
