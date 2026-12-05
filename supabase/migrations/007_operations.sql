BEGIN;
SET LOCAL search_path=mandi,pg_catalog;
CREATE FUNCTION operations_summary() RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=mandi,pg_temp AS $$
BEGIN
 IF actor_role() IS DISTINCT FROM 'admin' THEN RAISE insufficient_privilege; END IF;
 RETURN jsonb_build_object('open_reports',(SELECT count(*) FROM reports WHERE resolved_at IS NULL),'last_observation',(SELECT max(observation_date) FROM observations),'feed_runs',(SELECT coalesce(jsonb_agg(to_jsonb(r)),'[]') FROM (SELECT source,started_at,finished_at,status,counts FROM ingestion_runs ORDER BY started_at DESC LIMIT 20) r),'pending_push',(SELECT count(*) FROM push_deliveries WHERE sent_at IS NULL AND attempts<6),'failed_push',(SELECT count(*) FROM push_deliveries WHERE sent_at IS NULL AND attempts>=6));
END $$;
REVOKE ALL ON FUNCTION operations_summary() FROM public;
GRANT EXECUTE ON FUNCTION operations_summary() TO mandi_request;
COMMIT;
