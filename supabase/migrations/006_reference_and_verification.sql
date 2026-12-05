BEGIN;
SET LOCAL search_path=mandi,public;
CREATE TABLE verifications(user_id uuid PRIMARY KEY,check_label text NOT NULL,reviewer_label text NOT NULL,reviewed_by uuid NOT NULL,reviewed_at timestamptz NOT NULL DEFAULT now());
ALTER TABLE verifications ENABLE ROW LEVEL SECURITY;
CREATE POLICY verify_write ON verifications FOR ALL USING(actor_role()='admin') WITH CHECK(actor_role()='admin' AND reviewed_by=actor());
CREATE POLICY verify_read ON verifications FOR SELECT USING(actor()=user_id OR EXISTS(SELECT FROM bids WHERE buyer_id=user_id));
GRANT SELECT,INSERT,UPDATE ON verifications TO mandi_request;
CREATE FUNCTION verification_audit() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=mandi,pg_temp AS $$
BEGIN
 INSERT INTO audit_events(actor_id,resource,target_id,action,previous_state,new_state) VALUES(actor(),'verification',NEW.user_id,TG_OP,to_jsonb(OLD),to_jsonb(NEW));
 RETURN NEW;
END $$;
CREATE TRIGGER verify_audit AFTER INSERT OR UPDATE ON verifications FOR EACH ROW EXECUTE FUNCTION verification_audit();
CREATE TABLE market_points(market_id uuid PRIMARY KEY REFERENCES markets,latitude numeric NOT NULL CHECK(latitude BETWEEN -90 AND 90),longitude numeric NOT NULL CHECK(longitude BETWEEN -180 AND 180),source text NOT NULL);
GRANT SELECT ON market_points TO mandi_request;
-- PostGIS is optional in developer PostgreSQL distributions.
DO $$ BEGIN
 IF EXISTS(SELECT FROM pg_available_extensions WHERE name='postgis') AND NOT EXISTS(SELECT FROM pg_extension WHERE extname='postgis') THEN
   CREATE EXTENSION postgis WITH SCHEMA public;
 END IF;
END $$;
COMMIT;
