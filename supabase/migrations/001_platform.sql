BEGIN;
CREATE SCHEMA mandi;
REVOKE ALL ON SCHEMA mandi FROM public;
CREATE ROLE mandi_request NOLOGIN NOSUPERUSER NOBYPASSRLS;
GRANT USAGE ON SCHEMA mandi TO mandi_request;
SET LOCAL search_path = mandi, public;
CREATE FUNCTION actor() RETURNS uuid LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('mandi.actor',true),'')::uuid $$;
CREATE FUNCTION actor_role() RETURNS text LANGUAGE sql STABLE AS
$$ SELECT current_setting('mandi.role',true) $$;
CREATE TABLE profiles(id uuid PRIMARY KEY,display_name text NOT NULL DEFAULT '',district text NOT NULL DEFAULT '',language text NOT NULL DEFAULT 'en' CHECK(language IN ('te','hi','en')));
CREATE TABLE markets(id uuid PRIMARY KEY,name text NOT NULL,district text NOT NULL,state text NOT NULL, UNIQUE(state,district,name));
CREATE TABLE commodities(id uuid PRIMARY KEY,name text NOT NULL UNIQUE);
CREATE TABLE varieties(id uuid PRIMARY KEY,commodity_id uuid NOT NULL REFERENCES commodities,name text NOT NULL,UNIQUE(commodity_id,name),UNIQUE(id,commodity_id));
CREATE TABLE ingestion_runs(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),source text NOT NULL,resource text NOT NULL,started_at timestamptz DEFAULT now(),finished_at timestamptz,status text NOT NULL,checksum text,counts jsonb,rejections jsonb,adapter_version text DEFAULT '1');
CREATE TABLE observations(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),market_id uuid NOT NULL REFERENCES markets,commodity_id uuid NOT NULL REFERENCES commodities,variety_id uuid,grade text,observation_date date NOT NULL,min_price numeric,max_price numeric,modal_price numeric,currency text NOT NULL CHECK(currency='INR'),price_unit text NOT NULL CHECK(price_unit IN ('kg','quintal')),source text NOT NULL,retrieved_at timestamptz NOT NULL,run_id uuid REFERENCES ingestion_runs,quality text NOT NULL,FOREIGN KEY(variety_id,commodity_id) REFERENCES varieties(id,commodity_id),CHECK(min_price<=max_price),CHECK(num_nonnulls(min_price,max_price,modal_price)>0),UNIQUE NULLS NOT DISTINCT(market_id,commodity_id,variety_id,grade,observation_date,currency,price_unit,source));
CREATE TABLE observation_revisions(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,old_record jsonb NOT NULL,replaced_at timestamptz DEFAULT now());
CREATE INDEX observation_series ON observations(commodity_id,market_id,observation_date DESC);
CREATE TABLE listings(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),seller_id uuid NOT NULL,commodity_id uuid NOT NULL REFERENCES commodities,variety_id uuid,market_id uuid REFERENCES markets,quantity numeric(15,3) NOT NULL CHECK(quantity>0),quantity_unit text NOT NULL CHECK(quantity_unit IN ('kg','quintal')),public_location_label text NOT NULL,availability_from date NOT NULL,quality_notes text NOT NULL,status text NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','published','paused','awarded','closed')),version integer NOT NULL DEFAULT 1,created_at timestamptz DEFAULT now(),FOREIGN KEY(variety_id,commodity_id) REFERENCES varieties(id,commodity_id));
CREATE TABLE bids(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),listing_id uuid NOT NULL REFERENCES listings,buyer_id uuid NOT NULL,offered_price numeric(15,2) NOT NULL CHECK(offered_price>0),currency text NOT NULL CHECK(currency='INR'),price_unit text NOT NULL CHECK(price_unit IN ('kg','quintal')),quantity numeric(15,3) NOT NULL CHECK(quantity>0),quantity_unit text NOT NULL CHECK(quantity_unit IN ('kg','quintal')),validity_until timestamptz NOT NULL,terms text NOT NULL,transport_cost numeric CHECK(transport_cost>=0),handling_cost numeric CHECK(handling_cost>=0),status text NOT NULL DEFAULT 'active' CHECK(status IN ('active','accepted','withdrawn','declined','superseded','expired')),created_at timestamptz DEFAULT now());
CREATE UNIQUE INDEX one_award ON bids(listing_id) WHERE status='accepted';
CREATE INDEX seller_inbox ON bids(listing_id,status);
CREATE TABLE conversations(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),listing_id uuid NOT NULL REFERENCES listings,seller_id uuid NOT NULL,buyer_id uuid NOT NULL,UNIQUE(listing_id,buyer_id));
CREATE TABLE messages(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),conversation_id uuid NOT NULL REFERENCES conversations,sender_id uuid NOT NULL,body text NOT NULL,created_at timestamptz DEFAULT now());
CREATE INDEX history ON messages(conversation_id,created_at,id);
CREATE TABLE notifications(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),recipient_id uuid NOT NULL,event text NOT NULL,target_id uuid NOT NULL,read_at timestamptz,created_at timestamptz DEFAULT now());
CREATE TABLE reports(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),reporter_id uuid NOT NULL,target_type text NOT NULL,target_id uuid NOT NULL,category text NOT NULL,description text NOT NULL,resolution text,resolved_by uuid,resolved_at timestamptz,created_at timestamptz DEFAULT now());
CREATE TABLE audit_events(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,actor_id uuid,resource text NOT NULL,target_id uuid NOT NULL,action text NOT NULL,previous_state jsonb,new_state jsonb,created_at timestamptz DEFAULT now());
CREATE TABLE requests(actor_id uuid NOT NULL,key uuid NOT NULL,digest text NOT NULL,result jsonb,PRIMARY KEY(actor_id,key));
CREATE FUNCTION audit_change() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=mandi,pg_temp AS $$
BEGIN
 INSERT INTO audit_events(actor_id,resource,target_id,action,previous_state,new_state)
 VALUES(actor(),TG_TABLE_NAME,NEW.id,TG_OP,to_jsonb(OLD),to_jsonb(NEW));
 RETURN NEW;
END $$;
CREATE TRIGGER bid_history AFTER INSERT OR UPDATE ON bids FOR EACH ROW EXECUTE FUNCTION audit_change();
CREATE TRIGGER listing_history AFTER INSERT OR UPDATE ON listings FOR EACH ROW EXECUTE FUNCTION audit_change();
CREATE TRIGGER report_history AFTER UPDATE ON reports FOR EACH ROW EXECUTE FUNCTION audit_change();
ALTER TABLE profiles ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_profile ON profiles USING(id=actor()) WITH CHECK(id=actor());
ALTER TABLE listings ENABLE ROW LEVEL SECURITY;
CREATE POLICY listing_read ON listings FOR SELECT USING(status='published' OR seller_id=actor() OR actor_role()='admin');
CREATE POLICY listing_write ON listings FOR ALL USING(seller_id=actor() AND actor_role()='farmer') WITH CHECK(seller_id=actor() AND actor_role()='farmer');
ALTER TABLE bids ENABLE ROW LEVEL SECURITY;
CREATE POLICY bid_access ON bids FOR SELECT USING(buyer_id=actor() OR EXISTS(SELECT FROM listings l WHERE l.id=listing_id AND l.seller_id=actor()));
CREATE POLICY bid_submit ON bids FOR INSERT WITH CHECK(actor_role()='buyer' AND buyer_id=actor() AND EXISTS(SELECT FROM listings l WHERE l.id=listing_id AND l.status='published'));
CREATE POLICY bid_update ON bids FOR UPDATE USING(buyer_id=actor() OR EXISTS(SELECT FROM listings l WHERE l.id=listing_id AND l.seller_id=actor()));
ALTER TABLE conversations ENABLE ROW LEVEL SECURITY;
CREATE POLICY participants ON conversations FOR SELECT USING(actor() IN (seller_id,buyer_id));
CREATE POLICY start_conversation ON conversations FOR INSERT WITH CHECK(buyer_id=actor() AND EXISTS(SELECT FROM listings l WHERE l.id=listing_id AND l.seller_id=conversations.seller_id AND l.status='published') AND EXISTS(SELECT FROM bids b WHERE b.listing_id=conversations.listing_id AND b.buyer_id=actor()));
ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
CREATE POLICY chat_read ON messages FOR SELECT USING(EXISTS(SELECT FROM conversations c WHERE c.id=conversation_id));
CREATE POLICY chat_send ON messages FOR INSERT WITH CHECK(sender_id=actor() AND EXISTS(SELECT FROM conversations c WHERE c.id=conversation_id));
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
CREATE POLICY recipient ON notifications USING(recipient_id=actor());
CREATE FUNCTION notify_bid() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=mandi,pg_temp AS $$
DECLARE seller uuid;
BEGIN
 SELECT seller_id INTO seller FROM listings WHERE id=NEW.listing_id;
 INSERT INTO notifications(recipient_id,event,target_id) VALUES(CASE WHEN actor()=seller THEN NEW.buyer_id ELSE seller END,'bid.'||NEW.status,NEW.id);
 RETURN NEW;
END $$;
CREATE TRIGGER bid_notice AFTER INSERT OR UPDATE ON bids FOR EACH ROW EXECUTE FUNCTION notify_bid();
ALTER TABLE reports ENABLE ROW LEVEL SECURITY;
CREATE POLICY case_read ON reports FOR SELECT USING(reporter_id=actor() OR actor_role()='admin');
CREATE POLICY case_file ON reports FOR INSERT WITH CHECK(reporter_id=actor());
CREATE POLICY case_review ON reports FOR UPDATE USING(actor_role()='admin');
ALTER TABLE requests ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_request ON requests USING(actor_id=actor());
GRANT SELECT ON markets,commodities,varieties,observations,listings,bids,conversations,messages,reports,profiles,notifications,requests TO mandi_request;
GRANT INSERT ON profiles,listings,bids,conversations,messages,reports,requests TO mandi_request;
GRANT UPDATE ON profiles,listings,bids,reports,requests TO mandi_request;
GRANT UPDATE(read_at) ON notifications TO mandi_request;
COMMIT;
