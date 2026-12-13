-- CA-MS-04 P1 (CA4-OBS-01): a job can only be enqueued in its initial state. Synthetic data only.
--
-- Migration 0011 granted ca_platform_app table-level INSERT on ca_platform.job and checked job state only
-- on UPDATE, so the application role could insert a job that was already leased, terminal, with attempts
-- counted, with a lease token or with an error (reproduced on PostgreSQL by AT-04a). Additive correction:
--
-- 1. ca_platform_app may insert only the columns a legitimate enqueue supplies; every state, attempt,
--    lease, error, scheduling and timestamp column takes its default (an explicit value is refused with
--    SQLSTATE 42501 by the column privilege check);
-- 2. a BEFORE INSERT trigger refuses any non-initial job row from any role (defence in depth: it also
--    applies to the table owner, which column privileges do not restrict).
--
-- Migration 0011 is unchanged. No other role gains a privilege.

REVOKE INSERT ON ca_platform.job FROM ca_platform_app;
GRANT INSERT (tenant_id, binding_id, job_type, idempotency_key, payload, payload_digest, max_attempts)
  ON ca_platform.job TO ca_platform_app;

CREATE FUNCTION ca_platform.check_job_insert() RETURNS trigger LANGUAGE plpgsql
  SET search_path = pg_catalog, pg_temp AS $$
BEGIN
  IF NEW.state <> 'queued' OR NEW.attempts <> 0 OR NEW.lease_owner IS NOT NULL OR NEW.lease_token IS NOT NULL
     OR NEW.lease_expires_at IS NOT NULL OR NEW.last_error IS NOT NULL OR NEW.completed_at IS NOT NULL THEN
    RAISE EXCEPTION 'a job is enqueued only in its initial state' USING ERRCODE = '42501';
  END IF;
  RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION ca_platform.check_job_insert() FROM PUBLIC;
CREATE TRIGGER job_insert BEFORE INSERT ON ca_platform.job
  FOR EACH ROW EXECUTE FUNCTION ca_platform.check_job_insert();
