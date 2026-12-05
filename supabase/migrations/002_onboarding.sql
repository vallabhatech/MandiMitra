BEGIN;
SET LOCAL search_path=mandi,pg_catalog;
CREATE TABLE enrollments(id uuid PRIMARY KEY,role text NOT NULL CHECK(role IN ('farmer','buyer')));
ALTER TABLE enrollments ENABLE ROW LEVEL SECURITY;
CREATE POLICY enrollment_owner ON enrollments USING(id=actor()) WITH CHECK(id=actor() AND actor_role()='member');
GRANT SELECT,INSERT ON enrollments TO mandi_request;
CREATE TRIGGER enrollment_audit AFTER INSERT ON enrollments FOR EACH ROW EXECUTE FUNCTION audit_change();
COMMIT;
