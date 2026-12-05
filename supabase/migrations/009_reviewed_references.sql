BEGIN;
SET LOCAL search_path=mandi,pg_catalog;
CREATE FUNCTION rename_reference(kind text,reference_id uuid,new_name text,reason text) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=mandi,pg_temp AS $$
DECLARE old_name text;
BEGIN
 IF actor_role() IS DISTINCT FROM 'admin' THEN RAISE insufficient_privilege; END IF;
 IF kind NOT IN ('markets','commodities','varieties') OR length(trim(new_name)) NOT BETWEEN 1 AND 120 OR length(trim(reason)) NOT BETWEEN 1 AND 500 THEN RAISE invalid_parameter_value; END IF;
 EXECUTE format('SELECT name FROM %I WHERE id=$1 FOR UPDATE',kind) INTO old_name USING reference_id;
 IF old_name IS NULL THEN RAISE no_data_found; END IF;
 EXECUTE format('UPDATE %I SET name=$1 WHERE id=$2',kind) USING trim(new_name),reference_id;
 INSERT INTO audit_events(actor_id,resource,target_id,action,previous_state,new_state) VALUES(actor(),kind,reference_id,'reference.rename',jsonb_build_object('name',old_name),jsonb_build_object('name',trim(new_name),'reason',reason));
END $$;
REVOKE ALL ON FUNCTION rename_reference(text,uuid,text,text) FROM public;
GRANT EXECUTE ON FUNCTION rename_reference(text,uuid,text,text) TO mandi_request;
CREATE FUNCTION audit_history(max_rows int) RETURNS TABLE(actor_id uuid,resource text,target_id uuid,action text,created_at timestamptz) LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=mandi,pg_temp AS $$
BEGIN
 IF actor_role() IS DISTINCT FROM 'admin' THEN RAISE insufficient_privilege; END IF;
 RETURN QUERY SELECT a.actor_id,a.resource,a.target_id,a.action,a.created_at FROM audit_events a ORDER BY a.id DESC LIMIT least(greatest(max_rows,1),100);
END $$;
REVOKE ALL ON FUNCTION audit_history(int) FROM public;
GRANT EXECUTE ON FUNCTION audit_history(int) TO mandi_request;
COMMIT;
