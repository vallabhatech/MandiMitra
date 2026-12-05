BEGIN;
SET LOCAL search_path=mandi,pg_catalog;
CREATE TABLE blocks(owner_id uuid NOT NULL,blocked_id uuid NOT NULL,CHECK(owner_id<>blocked_id),PRIMARY KEY(owner_id,blocked_id));
ALTER TABLE blocks ENABLE ROW LEVEL SECURITY;
CREATE POLICY block_own ON blocks USING(owner_id=actor()) WITH CHECK(owner_id=actor());
GRANT SELECT,INSERT,DELETE ON blocks TO mandi_request;
CREATE FUNCTION chat_allowed(a uuid,b uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=mandi,pg_temp AS
$$ SELECT NOT EXISTS(SELECT FROM blocks WHERE (owner_id=a AND blocked_id=b) OR (owner_id=b AND blocked_id=a)) $$;
CREATE POLICY unblocked ON messages AS RESTRICTIVE FOR INSERT WITH CHECK(EXISTS(SELECT FROM conversations c WHERE c.id=conversation_id AND chat_allowed(c.seller_id,c.buyer_id)));
CREATE TABLE device_tokens(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),user_id uuid NOT NULL,token_hash text NOT NULL UNIQUE,protected_token text NOT NULL,platform text NOT NULL,updated_at timestamptz DEFAULT now());
ALTER TABLE device_tokens ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_device ON device_tokens USING(user_id=actor()) WITH CHECK(user_id=actor());
GRANT SELECT,INSERT,UPDATE,DELETE ON device_tokens TO mandi_request;
CREATE TABLE push_deliveries(notification_id uuid REFERENCES notifications,device_id uuid REFERENCES device_tokens ON DELETE CASCADE,attempts int NOT NULL DEFAULT 0,next_attempt timestamptz DEFAULT now(),sent_at timestamptz,PRIMARY KEY(notification_id,device_id));
CREATE FUNCTION queue_delivery() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=mandi,pg_temp AS $$
BEGIN
 INSERT INTO push_deliveries(notification_id,device_id) SELECT NEW.id,id FROM device_tokens WHERE user_id=NEW.recipient_id;
 RETURN NEW;
END $$;
CREATE TRIGGER push_notice AFTER INSERT ON notifications FOR EACH ROW EXECUTE FUNCTION queue_delivery();
CREATE TABLE media(id uuid PRIMARY KEY,listing_id uuid NOT NULL REFERENCES listings,created_at timestamptz DEFAULT now());
ALTER TABLE media ENABLE ROW LEVEL SECURITY;
CREATE POLICY media_read ON media FOR SELECT USING(EXISTS(SELECT FROM listings WHERE id=listing_id));
CREATE POLICY media_write ON media FOR INSERT WITH CHECK(EXISTS(SELECT FROM listings WHERE id=listing_id AND seller_id=actor() AND status='draft'));
GRANT SELECT,INSERT ON media TO mandi_request;
CREATE TABLE moderation(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),listing_id uuid NOT NULL REFERENCES listings,actor_id uuid NOT NULL,reason text NOT NULL,created_at timestamptz DEFAULT now());
ALTER TABLE moderation ENABLE ROW LEVEL SECURITY;
CREATE POLICY admin_only ON moderation USING(actor_role()='admin') WITH CHECK(actor_role()='admin' AND actor_id=actor());
GRANT SELECT,INSERT ON moderation TO mandi_request;
CREATE POLICY admin_listing_update ON listings FOR UPDATE USING(actor_role()='admin') WITH CHECK(actor_role()='admin');
COMMIT;
