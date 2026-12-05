BEGIN;
SET LOCAL search_path=mandi,pg_catalog;
ALTER TABLE listings ADD COLUMN moderation_hold boolean NOT NULL DEFAULT false;
CREATE FUNCTION enforce_hold() RETURNS trigger LANGUAGE plpgsql SET search_path=mandi,pg_temp AS $$
BEGIN
 IF actor_role()<>'admin' AND (NEW.moderation_hold IS DISTINCT FROM OLD.moderation_hold OR (OLD.moderation_hold AND NEW.status='published')) THEN
   RAISE EXCEPTION USING ERRCODE='42501', MESSAGE='Moderation review required';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER enforce_hold BEFORE UPDATE ON listings FOR EACH ROW EXECUTE FUNCTION enforce_hold();
COMMIT;
