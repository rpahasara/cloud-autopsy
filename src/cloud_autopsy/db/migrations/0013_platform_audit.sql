-- CA-MS-04 P7 (FND-013, AUDIT-01): platform audit log. Synthetic data only. Additive; 0001-0012 unchanged.
--
-- A versioned, append-only audit record with a SHA-256 hash chain. Records are appended only through
-- ca_audit.append (SECURITY DEFINER), which takes a transaction-scoped advisory lock, so sequence numbers are
-- contiguous in commit order and each record's prev_hash is its predecessor's record_hash. Nobody, the owner
-- included, may UPDATE or TRUNCATE a record; DELETE is possible only through ca_audit.purge_before (lifecycle
-- role, retention boundary recorded first as a checkpoint).
--
-- Integrity limits, stated on purpose: the chain detects modification, deletion, reordering and insertion
-- of records by anyone who does not also recompute every later hash. It does NOT protect against a
-- privileged actor (the owner or a superuser) who rewrites the whole chain from some point onward, or who
-- truncates the tail or restores an older database, unless the verifier is given a separately trusted
-- checkpoint (head sequence and hash stored outside this database). Rows of ca_audit.checkpoint live in the
-- same database and are therefore not such a trusted anchor.
--
-- Job state transitions are audited by an AFTER UPDATE trigger on ca_platform.job.
--
-- Event authorization (CA4-GPT-003). Every record carries its origin. 'database' records are written only by
-- database code (triggers and lifecycle functions) through ca_audit.write_record, which no role may call.
-- 'application_assertion' records come through ca_audit.append, which accepts only the event types
-- ca_audit.event_policy declares assertable, only from the roles it names for that event, and only with
-- details that conform to that event's closed schema (declared keys; integer, boolean, identifier or enumerated
-- values; no free text). An assertion is what a role claims happened: the hash chain shows that a record has not
-- been altered since it was written, never that the claim is true.

CREATE SCHEMA ca_audit;
REVOKE ALL ON SCHEMA ca_audit FROM PUBLIC;

CREATE TABLE ca_audit.record (
  seq             bigint PRIMARY KEY CHECK (seq >= 1),
  record_version  text NOT NULL CHECK (record_version = 'ca-audit-record/0.2-provisional'),
  recorded_at     timestamptz NOT NULL,
  event_type      text NOT NULL CHECK (event_type IN (
                    'migration_window.opened', 'migration_window.applied', 'migration_window.closed',
                    'job.state_changed', 'authorization.denied', 'security_config.changed',
                    'lifecycle.marked', 'lifecycle.purged', 'audit.checkpoint', 'audit.purged',
                    'process.started', 'process.stopped', 'adapter.isolation_refused', 'relay.reconciled')),
  origin          text NOT NULL CHECK (origin IN ('database', 'application_assertion')),
  actor_role      text NOT NULL CHECK (actor_role ~ '^[a-z][a-z0-9_]{0,62}$'),
  tenant_id       uuid,
  subject         text CHECK (subject IS NULL OR subject ~ '^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$'),
  details         jsonb NOT NULL CHECK (jsonb_typeof(details) = 'object' AND octet_length(details::text) <= 4096),
  prev_hash       text NOT NULL CHECK (prev_hash ~ '^[0-9a-f]{64}$'),
  record_hash     text NOT NULL CHECK (record_hash ~ '^[0-9a-f]{64}$')
);

CREATE TABLE ca_audit.checkpoint (
  checkpoint_id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  kind            text NOT NULL CHECK (kind IN ('checkpoint', 'purge_boundary')),
  seq             bigint NOT NULL CHECK (seq >= 0),
  record_hash     text NOT NULL CHECK (record_hash ~ '^[0-9a-f]{64}$'),
  created_at      timestamptz NOT NULL DEFAULT clock_timestamp()
);

-- Which events may be asserted, by whom, with which details. Database events have no asserting role.
CREATE TABLE ca_audit.event_policy (
  event_type     text PRIMARY KEY,
  origin         text NOT NULL CHECK (origin IN ('database', 'application_assertion')),
  roles          text[] NOT NULL,
  detail_schema  jsonb NOT NULL CHECK (jsonb_typeof(detail_schema) = 'object'),
  CHECK (origin = 'application_assertion' OR roles = '{}')
);
INSERT INTO ca_audit.event_policy VALUES
  ('job.state_changed', 'database', '{}', '{}'),
  ('lifecycle.marked', 'database', '{}', '{}'),
  ('lifecycle.purged', 'database', '{}', '{}'),
  ('audit.checkpoint', 'database', '{}', '{}'),
  ('audit.purged', 'database', '{}', '{}'),
  ('migration_window.opened', 'application_assertion', '{ca_platform_admin,ca_lifecycle}',
   '{"login": "bool", "owner_set": "bool", "backends": "int", "recovered": "bool"}'),
  ('migration_window.applied', 'application_assertion', '{ca_platform_admin,ca_lifecycle}',
   '{"migrations": "ident_array"}'),
  ('migration_window.closed', 'application_assertion', '{ca_platform_admin,ca_lifecycle}',
   '{"login": "bool", "owner_set": "bool", "backends": "int", "terminated_sessions": "int", "recovered": "bool",
     "migrator_close_failed": "bool"}'),
  ('authorization.denied', 'application_assertion', '{ca_platform_app,ca_platform_admin,ca_worker,ca_relay}',
   '{"operation": "ident", "reason": "ident"}'),
  ('security_config.changed', 'application_assertion', '{ca_platform_admin}',
   '{"setting": "ident", "change": ["enabled", "disabled", "updated"]}'),
  ('process.started', 'application_assertion', '{ca_platform_app,ca_platform_admin,ca_worker,ca_relay}',
   '{"role": ["api", "worker", "relay"], "mode": ["development", "secure"]}'),
  ('process.stopped', 'application_assertion', '{ca_platform_app,ca_platform_admin,ca_worker,ca_relay}',
   '{"role": ["api", "worker", "relay"], "reason": "ident"}'),
  ('adapter.isolation_refused', 'application_assertion', '{ca_worker}', '{"adapter": "ident", "stage": "ident"}'),
  ('relay.reconciled', 'application_assertion', '{ca_relay}',
   '{"published_not_delivered": "int", "delivered_not_published": "int", "unknown_to_outbox": "int"}');
CREATE TRIGGER event_policy_append_only BEFORE UPDATE OR DELETE ON ca_audit.event_policy
  FOR EACH ROW EXECUTE FUNCTION ca.forbid_mutation();

-- Does an assertion's details object conform to its event's closed schema? Every key must be declared; values
-- are non-negative integers, booleans, identifiers ([a-z0-9][a-z0-9_.:/<>-]{0,63}), arrays of at most 64
-- identifiers, or one of an enumerated list of strings.
CREATE FUNCTION ca_audit.details_conform(p_schema jsonb, p_details jsonb) RETURNS boolean
  LANGUAGE plpgsql IMMUTABLE SET search_path = pg_catalog, pg_temp AS $$
DECLARE k text; v jsonb; t jsonb;
BEGIN
  IF jsonb_typeof(p_details) IS DISTINCT FROM 'object' THEN
    RETURN false;
  END IF;
  FOR k, v IN SELECT e.key, e.value FROM jsonb_each(p_details) e LOOP
    t := p_schema -> k;
    IF t IS NULL THEN
      RETURN false;
    ELSIF t = '"int"' THEN
      IF jsonb_typeof(v) <> 'number' OR (v #>> '{}') !~ '^[0-9]{1,9}$' THEN RETURN false; END IF;
    ELSIF t = '"bool"' THEN
      IF jsonb_typeof(v) <> 'boolean' THEN RETURN false; END IF;
    ELSIF t = '"ident"' THEN
      IF jsonb_typeof(v) <> 'string' OR (v #>> '{}') !~ '^[a-z0-9][a-z0-9_.:/<>-]{0,63}$' THEN RETURN false; END IF;
    ELSIF t = '"ident_array"' THEN
      IF jsonb_typeof(v) <> 'array' OR jsonb_array_length(v) > 64 OR EXISTS (
           SELECT 1 FROM jsonb_array_elements(v) a(e)
           WHERE jsonb_typeof(a.e) <> 'string' OR (a.e #>> '{}') !~ '^[a-z0-9][a-z0-9_.:/<>-]{0,63}$') THEN
        RETURN false;
      END IF;
    ELSIF jsonb_typeof(t) = 'array' THEN
      IF jsonb_typeof(v) <> 'string' OR NOT (t @> jsonb_build_array(v)) THEN RETURN false; END IF;
    ELSE
      RETURN false;
    END IF;
  END LOOP;
  RETURN true;
END $$;
REVOKE ALL ON FUNCTION ca_audit.details_conform(jsonb, jsonb) FROM PUBLIC;

-- The canonical digest of one record. Time is hashed as integer microseconds since the epoch, so the digest
-- does not depend on the session's TimeZone or DateStyle.
CREATE FUNCTION ca_audit.record_digest(p_seq bigint, p_version text, p_at timestamptz, p_event text, p_origin text,
                                       p_actor text, p_tenant uuid, p_subject text, p_details jsonb, p_prev text)
  RETURNS text LANGUAGE sql IMMUTABLE SET search_path = pg_catalog, pg_temp AS $$
  SELECT encode(sha256(convert_to(concat_ws(E'\x1f', p_seq::text, p_version,
           (extract(epoch FROM p_at) * 1000000)::bigint::text, p_event, p_origin, p_actor,
           coalesce(p_tenant::text, ''), coalesce(p_subject, ''), p_details::text, p_prev), 'UTF8')), 'hex')
$$;
REVOKE ALL ON FUNCTION ca_audit.record_digest(bigint, text, timestamptz, text, text, text, uuid, text, jsonb, text)
  FROM PUBLIC;

-- The only writer of records. Not granted to any role: called by ca_audit.append and by database code.
CREATE FUNCTION ca_audit.write_record(p_event text, p_origin text, p_tenant uuid, p_subject text, p_details jsonb)
  RETURNS bigint LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
DECLARE
  v_seq bigint;
  v_prev text;
  v_at timestamptz := clock_timestamp();
  v_actor text := session_user::text;
  v_details jsonb := coalesce(p_details, '{}'::jsonb);
BEGIN
  PERFORM pg_advisory_xact_lock(7238471000013);  -- the chain lock: one appender at a time, until commit
  SELECT r.seq, r.record_hash INTO v_seq, v_prev FROM ca_audit.record r ORDER BY r.seq DESC LIMIT 1;
  IF v_seq IS NULL THEN  -- empty: continue from the last purge boundary, or start the chain
    SELECT c.seq, c.record_hash INTO v_seq, v_prev FROM ca_audit.checkpoint c
      WHERE c.kind = 'purge_boundary' ORDER BY c.checkpoint_id DESC LIMIT 1;
    IF v_seq IS NULL THEN
      v_seq := 0;
      v_prev := repeat('0', 64);
    END IF;
  END IF;
  v_seq := v_seq + 1;
  INSERT INTO ca_audit.record (seq, record_version, recorded_at, event_type, origin, actor_role, tenant_id, subject,
                               details, prev_hash, record_hash)
  VALUES (v_seq, 'ca-audit-record/0.2-provisional', v_at, p_event, p_origin, v_actor, p_tenant, p_subject, v_details,
          v_prev, ca_audit.record_digest(v_seq, 'ca-audit-record/0.2-provisional', v_at, p_event, p_origin, v_actor,
                                         p_tenant, p_subject, v_details, v_prev));
  RETURN v_seq;
END $$;
REVOKE ALL ON FUNCTION ca_audit.write_record(text, text, uuid, text, jsonb) FROM PUBLIC;

-- The generic append for roles: application assertions only, from a permitted role, with conforming details.
CREATE FUNCTION ca_audit.append(p_event text, p_tenant uuid, p_subject text, p_details jsonb)
  RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_policy ca_audit.event_policy;
BEGIN
  SELECT * INTO v_policy FROM ca_audit.event_policy p WHERE p.event_type = p_event;
  IF v_policy.event_type IS NULL OR v_policy.origin <> 'application_assertion' THEN
    RAISE EXCEPTION 'this audit event type cannot be asserted by a role' USING ERRCODE = 'insufficient_privilege';
  END IF;
  IF NOT (session_user::text = ANY (v_policy.roles)
          OR coalesce((SELECT r.rolsuper FROM pg_roles r WHERE r.rolname = session_user), false)) THEN
    RAISE EXCEPTION 'this role may not assert this audit event' USING ERRCODE = 'insufficient_privilege';
  END IF;
  IF NOT ca_audit.details_conform(v_policy.detail_schema, coalesce(p_details, '{}'::jsonb)) THEN
    RAISE EXCEPTION 'audit details do not conform to the event schema' USING ERRCODE = '22023';
  END IF;
  RETURN ca_audit.write_record(p_event, 'application_assertion', p_tenant, p_subject, coalesce(p_details, '{}'));
END $$;
REVOKE ALL ON FUNCTION ca_audit.append(text, uuid, text, jsonb) FROM PUBLIC;

-- Records: no UPDATE or TRUNCATE by anyone; DELETE only inside purge_before, up to its recorded boundary.
CREATE FUNCTION ca_audit.guard_record() RETURNS trigger LANGUAGE plpgsql
  SET search_path = pg_catalog, pg_temp AS $$
BEGIN
  IF TG_OP = 'DELETE' AND current_setting('ca_audit.purge_upto', true) ~ '^[0-9]+$'
     AND OLD.seq <= current_setting('ca_audit.purge_upto', true)::bigint THEN
    RETURN OLD;
  END IF;
  RAISE EXCEPTION 'ca_audit.record is append-only' USING ERRCODE = 'insufficient_privilege';
END $$;
CREATE TRIGGER record_guard BEFORE UPDATE OR DELETE ON ca_audit.record
  FOR EACH ROW EXECUTE FUNCTION ca_audit.guard_record();
CREATE TRIGGER record_no_truncate BEFORE TRUNCATE ON ca_audit.record
  FOR EACH STATEMENT EXECUTE FUNCTION ca.forbid_mutation();
CREATE TRIGGER checkpoint_append_only BEFORE UPDATE OR DELETE ON ca_audit.checkpoint
  FOR EACH ROW EXECUTE FUNCTION ca.forbid_mutation();
CREATE TRIGGER checkpoint_no_truncate BEFORE TRUNCATE ON ca_audit.checkpoint
  FOR EACH STATEMENT EXECUTE FUNCTION ca.forbid_mutation();

CREATE FUNCTION ca_audit.checkpoint() RETURNS TABLE (checkpoint_seq bigint, checkpoint_hash text)
  LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_seq bigint; v_hash text;
BEGIN
  PERFORM pg_advisory_xact_lock(7238471000013);
  SELECT r.seq, r.record_hash INTO v_seq, v_hash FROM ca_audit.record r ORDER BY r.seq DESC LIMIT 1;
  IF v_seq IS NULL THEN
    RAISE EXCEPTION 'the audit log is empty' USING ERRCODE = '55000';
  END IF;
  INSERT INTO ca_audit.checkpoint (kind, seq, record_hash) VALUES ('checkpoint', v_seq, v_hash);
  RETURN QUERY SELECT v_seq, v_hash;
END $$;
REVOKE ALL ON FUNCTION ca_audit.checkpoint() FROM PUBLIC;

-- Retention purge of the oldest records (provisional retention value supplied by the caller, CA-DEC-005 is
-- Proposed). The boundary (last purged seq and its hash) is recorded before deletion, so the remaining chain
-- verifies from it, and the purge itself is audited.
CREATE FUNCTION ca_audit.purge_before(p_upto bigint, p_min_age interval) RETURNS bigint
  LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_hash text; v_young bigint; v_count bigint;
BEGIN
  PERFORM pg_advisory_xact_lock(7238471000013);
  SELECT r.record_hash INTO v_hash FROM ca_audit.record r WHERE r.seq = p_upto;
  IF v_hash IS NULL OR p_min_age < interval '0' THEN
    RAISE EXCEPTION 'purge boundary is not an existing record' USING ERRCODE = '22023';
  END IF;
  IF p_upto >= (SELECT max(r.seq) FROM ca_audit.record r) THEN
    RAISE EXCEPTION 'the newest audit record is never purged' USING ERRCODE = '55000';
  END IF;
  SELECT count(*) INTO v_young FROM ca_audit.record r
    WHERE r.seq <= p_upto AND r.recorded_at > clock_timestamp() - p_min_age;
  IF v_young > 0 THEN
    RAISE EXCEPTION 'records inside the boundary are within their retention period' USING ERRCODE = '55000';
  END IF;
  INSERT INTO ca_audit.checkpoint (kind, seq, record_hash) VALUES ('purge_boundary', p_upto, v_hash);
  PERFORM set_config('ca_audit.purge_upto', p_upto::text, true);
  DELETE FROM ca_audit.record r WHERE r.seq <= p_upto;
  GET DIAGNOSTICS v_count = ROW_COUNT;
  PERFORM set_config('ca_audit.purge_upto', '', true);
  PERFORM ca_audit.write_record('audit.purged', 'database', NULL, 'ca_audit.record',
                                jsonb_build_object('upto', p_upto, 'deleted', v_count));
  RETURN v_count;
END $$;
REVOKE ALL ON FUNCTION ca_audit.purge_before(bigint, interval) FROM PUBLIC;

-- Job state transitions (and lease changes) are audited in the transaction that makes them.
CREATE FUNCTION ca_platform.audit_job_transition() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
  SET search_path = pg_catalog, pg_temp AS $$
BEGIN
  IF NEW.state IS DISTINCT FROM OLD.state OR NEW.lease_token IS DISTINCT FROM OLD.lease_token THEN
    PERFORM ca_audit.write_record('job.state_changed', 'database', NEW.tenant_id, NEW.job_id::text,
      jsonb_build_object('from', OLD.state::text, 'to', NEW.state::text, 'attempts', NEW.attempts,
                         'error', NEW.last_error));
  END IF;
  RETURN NULL;
END $$;
REVOKE ALL ON FUNCTION ca_platform.audit_job_transition() FROM PUBLIC;
CREATE TRIGGER job_audit AFTER UPDATE ON ca_platform.job
  FOR EACH ROW EXECUTE FUNCTION ca_platform.audit_job_transition();

-- Privileges: ordinary append for the platform and lifecycle roles; verification, checkpoints and purge for
-- the lifecycle role only. No role may read or write the tables directly except the lifecycle role's reads.
GRANT USAGE ON SCHEMA ca_audit TO ca_platform_admin, ca_platform_app, ca_worker, ca_relay, ca_lifecycle;
GRANT EXECUTE ON FUNCTION ca_audit.append(text, uuid, text, jsonb)
  TO ca_platform_admin, ca_platform_app, ca_worker, ca_relay, ca_lifecycle;
GRANT SELECT ON ca_audit.record, ca_audit.checkpoint, ca_audit.event_policy TO ca_lifecycle;
GRANT EXECUTE ON FUNCTION ca_audit.record_digest(bigint, text, timestamptz, text, text, text, uuid, text, jsonb, text)
  TO ca_lifecycle;
GRANT EXECUTE ON FUNCTION ca_audit.checkpoint(), ca_audit.purge_before(bigint, interval) TO ca_lifecycle;
