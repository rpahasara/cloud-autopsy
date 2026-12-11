-- CA-MS-04 P8 (FND-012, AC-4): retention, purge and tombstones for the existing evidence store. Synthetic
-- data only. Additive; migrations 0001-0013 are unchanged. Retention values are PROVISIONAL test values:
-- CA-DEC-005 is Proposed, not accepted.
--
-- Design. Lifecycle state lives in a new schema, ca_lifecycle; no column of a historical table is added or
-- changed, and no historical row is rewritten except the payload bytes the purge removes:
-- 1. lifecycle data is classified explicitly (ca_lifecycle.data_class) with provisional policies;
-- 2. a run must be MARKED (a minimized tombstone, audited) before any payload is purged;
-- 3. ca_lifecycle.purge (SECURITY DEFINER, lifecycle role only) removes every stored copy of the run's
--    evidence payloads: ca.evidence_version.record_bytes becomes NULL with payload_state 'purged' (the state
--    migration 0001 already defines); the per-binding copies (ca.evidence_binding_record, 0007) and the run's
--    raw batch bytes (ca.acquisition_batch) become zero-length, which is never a valid canonical record and is
--    backed by the tombstone. Payloads still referenced by an unmarked run are kept. Identities, digests,
--    manifests and the sealed run itself are never changed or deleted;
-- 4. the append-only guards of those three tables are replaced by one that still forbids every change except
--    those purge transitions, made inside the purge function (transaction-local flag);
-- 5. the engine role reads tombstone states, so a replay of a purged run reports "unavailable by policy",
--    distinguishable from corrupted evidence.
-- Nothing here touches archived example bundles or files: they are outside the database.

CREATE SCHEMA ca_lifecycle;
REVOKE ALL ON SCHEMA ca_lifecycle FROM PUBLIC;

CREATE TABLE ca_lifecycle.data_class (
  data_class   text PRIMARY KEY,
  purgeable    boolean NOT NULL,
  description  text NOT NULL
);
INSERT INTO ca_lifecycle.data_class VALUES
  ('evidence_payload', true, 'canonical evidence record bytes of a sealed run (ca.evidence_version.record_bytes)'),
  ('evidence_identity', false, 'evidence identities, content digests and sealed manifests (kept for honest replay results)'),
  ('tombstone', false, 'minimized tombstone: run, policy class, state, times and counts; no names or payloads'),
  ('audit_record', true, 'platform audit records (ca_audit; purged only by ca_audit.purge_before)');

CREATE TABLE ca_lifecycle.policy (
  policy_class    text PRIMARY KEY CHECK (policy_class ~ '^[a-z][a-z0-9_]{0,62}$'),
  data_class      text NOT NULL REFERENCES ca_lifecycle.data_class CHECK (data_class = 'evidence_payload'),
  retain_seconds  bigint NOT NULL CHECK (retain_seconds >= 0),
  provisional     boolean NOT NULL DEFAULT true CHECK (provisional)
);
INSERT INTO ca_lifecycle.policy VALUES
  ('synthetic_evidence_default', 'evidence_payload', 15552000, true),  -- 180 days, provisional (CA-DEC-005)
  ('synthetic_test_immediate', 'evidence_payload', 0, true);           -- disposable test databases only

CREATE TABLE ca_lifecycle.run_tombstone (
  run_id           uuid PRIMARY KEY REFERENCES ca.run,
  policy_class     text NOT NULL REFERENCES ca_lifecycle.policy,
  state            text NOT NULL CHECK (state IN ('marked', 'purged')),
  marked_at        timestamptz NOT NULL,
  purged_at        timestamptz,
  payloads_purged  integer CHECK (payloads_purged >= 0),
  CHECK ((state = 'purged') = (purged_at IS NOT NULL AND payloads_purged IS NOT NULL))
);

CREATE FUNCTION ca_lifecycle.guard_change() RETURNS trigger LANGUAGE plpgsql
  SET search_path = pg_catalog, pg_temp AS $$
BEGIN
  -- Nested per table: a record's fields are referenced only for the table that has them.
  IF TG_OP = 'UPDATE' AND current_setting('ca_lifecycle.purge_active', true) = 'on' THEN
    IF TG_TABLE_NAME = 'evidence_version' THEN
      IF OLD.payload_state = 'available' AND NEW.payload_state = 'purged' AND NEW.record_bytes IS NULL
         AND (NEW.evidence_id, NEW.content_digest, NEW.contract_version)
             = (OLD.evidence_id, OLD.content_digest, OLD.contract_version) THEN
        RETURN NEW;
      END IF;
    ELSIF TG_TABLE_NAME = 'evidence_binding_record' THEN
      IF octet_length(OLD.record_bytes) > 0 AND octet_length(NEW.record_bytes) = 0
         AND (NEW.evidence_id, NEW.content_digest, NEW.source_binding_digest)
             = (OLD.evidence_id, OLD.content_digest, OLD.source_binding_digest) THEN
        RETURN NEW;
      END IF;
    ELSIF TG_TABLE_NAME = 'acquisition_batch' THEN
      IF octet_length(OLD.record_bytes) > 0 AND octet_length(NEW.record_bytes) = 0
         AND (NEW.run_id, NEW.plan_digest, NEW.source_id, NEW.query_id, NEW.batch_key, NEW.batch_digest,
              NEW.contract_version, NEW.sequence, NEW.outcome, NEW.coverage_start_ms, NEW.coverage_end_ms,
              NEW.truncated, NEW.observation_count, NEW.canonical_size)
             IS NOT DISTINCT FROM
             (OLD.run_id, OLD.plan_digest, OLD.source_id, OLD.query_id, OLD.batch_key, OLD.batch_digest,
              OLD.contract_version, OLD.sequence, OLD.outcome, OLD.coverage_start_ms, OLD.coverage_end_ms,
              OLD.truncated, OLD.observation_count, OLD.canonical_size) THEN
        RETURN NEW;
      END IF;
    ELSIF TG_TABLE_NAME = 'run_tombstone' THEN
      IF OLD.state = 'marked' AND NEW.state = 'purged'
         AND (NEW.run_id, NEW.policy_class, NEW.marked_at) = (OLD.run_id, OLD.policy_class, OLD.marked_at) THEN
        RETURN NEW;
      END IF;
    END IF;
  END IF;
  RAISE EXCEPTION 'ca.% is append-only', TG_TABLE_NAME USING ERRCODE = 'insufficient_privilege';
END $$;

DROP TRIGGER evidence_version_append_only ON ca.evidence_version;
CREATE TRIGGER evidence_version_append_only BEFORE UPDATE OR DELETE ON ca.evidence_version
  FOR EACH ROW EXECUTE FUNCTION ca_lifecycle.guard_change();
DROP TRIGGER evidence_binding_record_append_only ON ca.evidence_binding_record;
CREATE TRIGGER evidence_binding_record_append_only BEFORE UPDATE OR DELETE ON ca.evidence_binding_record
  FOR EACH ROW EXECUTE FUNCTION ca_lifecycle.guard_change();
DROP TRIGGER acquisition_batch_append_only ON ca.acquisition_batch;
CREATE TRIGGER acquisition_batch_append_only BEFORE UPDATE OR DELETE ON ca.acquisition_batch
  FOR EACH ROW EXECUTE FUNCTION ca_lifecycle.guard_change();
CREATE TRIGGER run_tombstone_guard BEFORE UPDATE OR DELETE ON ca_lifecycle.run_tombstone
  FOR EACH ROW EXECUTE FUNCTION ca_lifecycle.guard_change();
CREATE TRIGGER run_tombstone_no_truncate BEFORE TRUNCATE ON ca_lifecycle.run_tombstone
  FOR EACH STATEMENT EXECUTE FUNCTION ca.forbid_mutation();
CREATE TRIGGER policy_append_only BEFORE UPDATE OR DELETE ON ca_lifecycle.policy
  FOR EACH ROW EXECUTE FUNCTION ca.forbid_mutation();
CREATE TRIGGER data_class_append_only BEFORE UPDATE OR DELETE ON ca_lifecycle.data_class
  FOR EACH ROW EXECUTE FUNCTION ca.forbid_mutation();

-- Mark an expired sealed run for purge (availability marking before deletion). Audited.
CREATE FUNCTION ca_lifecycle.mark(p_run uuid, p_policy text) RETURNS text
  LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_state ca.run_state; v_created timestamptz; v_retain bigint;
BEGIN
  SELECT r.state, r.created_at INTO v_state, v_created FROM ca.run r WHERE r.run_id = p_run;
  IF v_state IS NULL OR v_state <> 'sealed' THEN
    RAISE EXCEPTION 'only a sealed run can be marked for purge' USING ERRCODE = '55000';
  END IF;
  SELECT p.retain_seconds INTO v_retain FROM ca_lifecycle.policy p WHERE p.policy_class = p_policy;
  IF v_retain IS NULL THEN
    RAISE EXCEPTION 'unknown lifecycle policy' USING ERRCODE = '22023';
  END IF;
  IF clock_timestamp() - v_created < v_retain * interval '1 second' THEN
    RAISE EXCEPTION 'the run is within its retention period' USING ERRCODE = '55000';
  END IF;
  INSERT INTO ca_lifecycle.run_tombstone (run_id, policy_class, state, marked_at)
    VALUES (p_run, p_policy, 'marked', clock_timestamp());
  PERFORM ca_audit.write_record('lifecycle.marked', 'database', NULL, p_run::text,
                                jsonb_build_object('policy', p_policy));
  RETURN 'marked';
END $$;

-- A payload is still needed while any run without a tombstone has delivered it (sealed or not yet sealed).
CREATE FUNCTION ca_lifecycle.payload_needed(p_run uuid, p_evidence text, p_content text) RETURNS boolean
  LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $$
  SELECT EXISTS (SELECT 1 FROM ca.run_delivered_evidence o
                 WHERE o.evidence_id = p_evidence AND o.content_digest = p_content AND o.run_id <> p_run
                   AND NOT EXISTS (SELECT 1 FROM ca_lifecycle.run_tombstone t WHERE t.run_id = o.run_id))
$$;

-- Purge a marked run's evidence payloads, verify, and complete its tombstone. Audited. The exclusive
-- delivery lock orders the purge against concurrent ingest of the same content (see check_delivery below).
CREATE FUNCTION ca_lifecycle.purge(p_run uuid) RETURNS integer
  LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_state text; v_count integer; v_left integer;
BEGIN
  PERFORM pg_advisory_xact_lock(7238471000014);
  SELECT t.state INTO v_state FROM ca_lifecycle.run_tombstone t WHERE t.run_id = p_run FOR UPDATE;
  IF v_state IS DISTINCT FROM 'marked' THEN
    RAISE EXCEPTION 'a run is purged only after it is marked, and only once' USING ERRCODE = '55000';
  END IF;
  PERFORM set_config('ca_lifecycle.purge_active', 'on', true);
  UPDATE ca.evidence_version v SET record_bytes = NULL, payload_state = 'purged'
    FROM ca.run_delivered_evidence e
    WHERE e.run_id = p_run AND v.evidence_id = e.evidence_id AND v.content_digest = e.content_digest
      AND v.payload_state = 'available'
      AND NOT ca_lifecycle.payload_needed(p_run, v.evidence_id, v.content_digest);
  GET DIAGNOSTICS v_count = ROW_COUNT;
  UPDATE ca.evidence_binding_record b SET record_bytes = ''::bytea
    FROM ca.run_delivered_evidence e
    WHERE e.run_id = p_run AND b.evidence_id = e.evidence_id AND b.content_digest = e.content_digest
      AND octet_length(b.record_bytes) > 0
      AND NOT ca_lifecycle.payload_needed(p_run, b.evidence_id, b.content_digest);
  UPDATE ca.acquisition_batch a SET record_bytes = ''::bytea
    WHERE a.run_id = p_run AND octet_length(a.record_bytes) > 0;
  -- Purge verification: nothing of this run remains readable unless another unmarked run still needs it.
  SELECT (SELECT count(*) FROM ca.acquisition_batch a WHERE a.run_id = p_run AND octet_length(a.record_bytes) > 0)
       + (SELECT count(*) FROM ca.run_delivered_evidence e JOIN ca.evidence_version v
            ON v.evidence_id = e.evidence_id AND v.content_digest = e.content_digest
          WHERE e.run_id = p_run AND v.payload_state = 'available'
            AND NOT ca_lifecycle.payload_needed(p_run, v.evidence_id, v.content_digest))
       + (SELECT count(*) FROM ca.run_delivered_evidence e JOIN ca.evidence_binding_record b
            ON b.evidence_id = e.evidence_id AND b.content_digest = e.content_digest
          WHERE e.run_id = p_run AND octet_length(b.record_bytes) > 0
            AND NOT ca_lifecycle.payload_needed(p_run, b.evidence_id, b.content_digest))
    INTO v_left;
  IF v_left <> 0 THEN
    RAISE EXCEPTION 'purge verification failed' USING ERRCODE = 'XX000';
  END IF;
  UPDATE ca_lifecycle.run_tombstone SET state = 'purged', purged_at = clock_timestamp(), payloads_purged = v_count
    WHERE run_id = p_run;
  PERFORM set_config('ca_lifecycle.purge_active', '', true);
  PERFORM ca_audit.write_record('lifecycle.purged', 'database', NULL, p_run::text,
                                jsonb_build_object('payloads_purged', v_count));
  RETURN v_count;
END $$;

-- Content addressing means a later run may deliver evidence identical to a purged payload. Linking it would
-- point the new run at bytes that no longer exist, so the delivery is refused (55000) until a verified restore
-- path exists (deferred). The shared lock plus the row lock order this check against a concurrent purge: under
-- READ COMMITTED the check sees the committed purge; under REPEATABLE READ the row lock raises 40001.
CREATE FUNCTION ca_lifecycle.check_delivery() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
  SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_state text;
BEGIN
  PERFORM pg_advisory_xact_lock_shared(7238471000014);
  SELECT v.payload_state INTO v_state FROM ca.evidence_version v
    WHERE v.evidence_id = NEW.evidence_id AND v.content_digest = NEW.content_digest FOR SHARE;
  IF v_state = 'purged' THEN
    RAISE EXCEPTION 'evidence payload was purged by retention policy; re-delivery of identical evidence is not supported'
      USING ERRCODE = '55000';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER run_delivered_evidence_lifecycle BEFORE INSERT ON ca.run_delivered_evidence
  FOR EACH ROW EXECUTE FUNCTION ca_lifecycle.check_delivery();

-- The engine's view of tombstones (state only), for honest replay results.
CREATE VIEW ca_lifecycle.sealed_run_state WITH (security_barrier) AS
  SELECT t.run_id, t.state FROM ca_lifecycle.run_tombstone t;

REVOKE ALL ON FUNCTION ca_lifecycle.guard_change(), ca_lifecycle.mark(uuid, text), ca_lifecycle.purge(uuid),
  ca_lifecycle.payload_needed(uuid, text, text), ca_lifecycle.check_delivery() FROM PUBLIC;
GRANT USAGE ON SCHEMA ca_lifecycle TO ca_lifecycle, ca_engine;
GRANT SELECT ON ca_lifecycle.data_class, ca_lifecycle.policy, ca_lifecycle.run_tombstone TO ca_lifecycle;
GRANT EXECUTE ON FUNCTION ca_lifecycle.mark(uuid, text), ca_lifecycle.purge(uuid) TO ca_lifecycle;
GRANT SELECT ON ca_lifecycle.sealed_run_state TO ca_engine;
