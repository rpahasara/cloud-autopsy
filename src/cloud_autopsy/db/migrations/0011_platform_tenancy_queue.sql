-- CA-MS-03 platform foundation (FND-009 tenant-aware PostgreSQL, FND-008 job queue and transactional outbox).
-- Applied once by the migration runner as ca_migrator with SET LOCAL ROLE ca_owner. Never edit after it has
-- been applied: the runner verifies its SHA-256. Design: docs/platform/ca-ms-03/README.md section 4.
-- Scope: local, disposable, synthetic-only databases.
--
-- Additive only. Nothing in schema ca or ca_meta is created, altered, granted or revoked here, and no historical
-- run, evidence or result row is assigned to a tenant: historical evidence stays outside the tenant model until a
-- separately reviewed migration says otherwise.
--
-- Tenant isolation (provisional, unreviewed; CA-MS-04 review item S-03-01):
-- * every table has tenant_id in its primary key, and every association is a composite foreign key that
--   includes tenant_id, so a row can only reference rows of its own tenant even where row-level security is
--   bypassed (superusers, the table owner with RLS disabled);
-- * row-level security is enabled and forced on every table, keyed on ca_platform.current_tenant(): the
--   transaction-local setting ca.tenant_id when it is a lowercase UUID, otherwise NULL. Absent or invalid
--   context matches no row, so reads return nothing and writes fail (fail closed);
-- * the setting is chosen by the application role. RLS protects against application paths that forget or
--   misplace the tenant; it does not protect against a compromised application role, which can set any tenant.

CREATE SCHEMA ca_platform;
REVOKE ALL ON SCHEMA ca_platform FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE ca_owner IN SCHEMA ca_platform REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;

CREATE FUNCTION ca_platform.current_tenant() RETURNS uuid LANGUAGE sql STABLE
  SET search_path = pg_catalog, pg_temp AS $$
  SELECT CASE WHEN current_setting('ca.tenant_id', true)
                   ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
              THEN current_setting('ca.tenant_id', true)::uuid END
$$;
REVOKE ALL ON FUNCTION ca_platform.current_tenant() FROM PUBLIC;

CREATE TABLE ca_platform.tenant (
  tenant_id         uuid PRIMARY KEY,
  slug              text NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9][a-z0-9._-]{0,63}$'),
  classification    text NOT NULL DEFAULT 'synthetic' CHECK (classification = 'synthetic'),
  created_at        timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE ca_platform.provider_binding (
  tenant_id         uuid NOT NULL REFERENCES ca_platform.tenant (tenant_id),
  binding_id        uuid NOT NULL UNIQUE,
  provider          text NOT NULL CHECK (provider ~ '^[a-z][a-z0-9]{1,15}$'),
  partition_name    text NOT NULL CHECK (octet_length(partition_name) BETWEEN 1 AND 2048),
  scope             text[] NOT NULL CHECK (cardinality(scope) BETWEEN 1 AND 7 AND array_position(scope, NULL) IS NULL),
  sub_scopes        text[] NOT NULL DEFAULT '{}'
                    CHECK (cardinality(sub_scopes) <= 256 AND array_position(sub_scopes, NULL) IS NULL),
  record_digest     text NOT NULL CHECK (record_digest ~ '^ca-jcs-profile-sha256/0[.]1-provisional:[0-9a-f]{64}$'),
  created_at        timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, binding_id)
);

CREATE TABLE ca_platform.resource_identity (
  tenant_id         uuid NOT NULL,
  car               text NOT NULL CHECK (car ~ '^car:[a-z][a-z0-9]{1,15}:' AND octet_length(car) <= 4096),
  generation        text NOT NULL DEFAULT '' CHECK (generation ~ '^([A-Za-z0-9][A-Za-z0-9._:+-]{0,63})?$'),
  binding_id        uuid NOT NULL,
  resource_type     text NOT NULL CHECK (resource_type ~ '^[a-z][a-z0-9]{1,15}([.][a-z][A-Za-z0-9]{0,47}){1,4}$'),
  identity_version  text NOT NULL CHECK (identity_version = 'ca-resource-identity/0.1'),
  first_seen_at     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, car, generation),
  FOREIGN KEY (tenant_id, binding_id) REFERENCES ca_platform.provider_binding (tenant_id, binding_id)
);

CREATE TYPE ca_platform.job_state AS ENUM ('queued', 'leased', 'succeeded', 'failed');

CREATE TABLE ca_platform.job (
  tenant_id         uuid NOT NULL,
  job_id            uuid NOT NULL DEFAULT gen_random_uuid(),
  binding_id        uuid NOT NULL,
  job_type          text NOT NULL CHECK (job_type ~ '^[a-z][a-z0-9_.-]{0,63}$'),
  idempotency_key   text NOT NULL CHECK (idempotency_key ~ '^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$'),
  payload           bytea NOT NULL CHECK (octet_length(payload) <= 1048576),
  payload_digest    text NOT NULL CHECK (payload_digest ~ '^ca-jcs-profile-sha256/0[.]1-provisional:[0-9a-f]{64}$'),
  state             ca_platform.job_state NOT NULL DEFAULT 'queued',
  attempts          integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
  max_attempts      integer NOT NULL CHECK (max_attempts BETWEEN 1 AND 20),
  available_at      timestamptz NOT NULL DEFAULT now(),
  lease_owner       text CHECK (lease_owner ~ '^[a-z0-9][a-z0-9._-]{0,63}$'),
  lease_token       uuid,
  lease_expires_at  timestamptz,
  last_error        text CHECK (last_error ~ '^[a-z][a-z0-9_]{0,63}$'),
  created_at        timestamptz NOT NULL DEFAULT now(),
  updated_at        timestamptz NOT NULL DEFAULT now(),
  completed_at      timestamptz,
  PRIMARY KEY (tenant_id, job_id),
  UNIQUE (tenant_id, job_type, idempotency_key),
  FOREIGN KEY (tenant_id, binding_id) REFERENCES ca_platform.provider_binding (tenant_id, binding_id),
  CHECK (attempts <= max_attempts),
  CHECK ((state = 'leased') = (lease_owner IS NOT NULL AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL)),
  CHECK (state = 'leased' OR (lease_owner IS NULL AND lease_token IS NULL AND lease_expires_at IS NULL)),
  CHECK ((state IN ('succeeded', 'failed')) = (completed_at IS NOT NULL))
);
CREATE INDEX job_claim_idx ON ca_platform.job (tenant_id, state, available_at);

CREATE TABLE ca_platform.outbox_event (
  tenant_id         uuid NOT NULL,
  event_id          uuid NOT NULL DEFAULT gen_random_uuid(),
  job_id            uuid NOT NULL,
  event_type        text NOT NULL CHECK (event_type ~ '^[a-z][a-z0-9_.-]{0,63}$'),
  payload           bytea NOT NULL CHECK (octet_length(payload) <= 65536),
  created_at        timestamptz NOT NULL DEFAULT clock_timestamp(),
  published_at      timestamptz,
  publish_attempts  integer NOT NULL DEFAULT 0 CHECK (publish_attempts >= 0),
  PRIMARY KEY (tenant_id, event_id),
  UNIQUE (tenant_id, job_id, event_type),
  FOREIGN KEY (tenant_id, job_id) REFERENCES ca_platform.job (tenant_id, job_id)
);
CREATE INDEX outbox_unpublished_idx ON ca_platform.outbox_event (tenant_id, created_at) WHERE published_at IS NULL;

-- Job state machine: queued -> leased -> (succeeded | queued for retry | failed); an expired lease may be
-- re-leased with a new token. Identity, payload and limits never change; attempts never decrease; terminal
-- states are final. Runs with the invoking role's privileges.
CREATE FUNCTION ca_platform.check_job_update() RETURNS trigger LANGUAGE plpgsql
  SET search_path = pg_catalog, pg_temp AS $$
BEGIN
  IF (NEW.tenant_id, NEW.job_id, NEW.binding_id, NEW.job_type, NEW.idempotency_key, NEW.payload_digest,
      NEW.max_attempts, NEW.created_at) IS DISTINCT FROM
     (OLD.tenant_id, OLD.job_id, OLD.binding_id, OLD.job_type, OLD.idempotency_key, OLD.payload_digest,
      OLD.max_attempts, OLD.created_at) OR NEW.payload IS DISTINCT FROM OLD.payload THEN
    RAISE EXCEPTION 'job identity, payload and limits are immutable' USING ERRCODE = '42501';
  END IF;
  IF NEW.attempts < OLD.attempts THEN
    RAISE EXCEPTION 'job attempts never decrease' USING ERRCODE = '23514';
  END IF;
  IF OLD.state IN ('succeeded', 'failed') THEN
    RAISE EXCEPTION 'job is in a terminal state' USING ERRCODE = '55000';
  END IF;
  IF NOT ((OLD.state = 'queued' AND NEW.state = 'leased')
       OR (OLD.state = 'leased' AND NEW.state IN ('leased', 'succeeded', 'queued', 'failed'))) THEN
    RAISE EXCEPTION 'job state transition is not allowed' USING ERRCODE = '55000';
  END IF;
  IF NEW.state = 'leased' AND NEW.attempts <> OLD.attempts + 1 THEN
    RAISE EXCEPTION 'every lease counts one attempt' USING ERRCODE = '23514';
  END IF;
  -- Lease linearization point: this check runs while the updating transaction holds the job's row lock,
  -- at clock_timestamp() (not the transaction start), after any lock wait. A live lease cannot be taken
  -- over; an expired lease can only be re-leased, or failed by the exhausted-attempts recovery; every
  -- other acknowledgement of an expired lease is refused with SQLSTATE CAL01 and rolls back its transaction.
  IF OLD.state = 'leased' THEN
    IF NEW.state = 'leased' THEN
      IF OLD.lease_expires_at > clock_timestamp() THEN
        RAISE EXCEPTION 'a live lease cannot be taken over' USING ERRCODE = '55000';
      END IF;
    ELSIF NEW.state = 'failed' AND NEW.last_error = 'lease_expired_attempts_exhausted' THEN
      IF OLD.lease_expires_at > clock_timestamp() OR OLD.attempts < OLD.max_attempts THEN
        RAISE EXCEPTION 'only an expired lease with exhausted attempts is recovered' USING ERRCODE = '55000';
      END IF;
    ELSIF OLD.lease_expires_at <= clock_timestamp() THEN
      RAISE EXCEPTION 'the lease expired before this acknowledgement' USING ERRCODE = 'CAL01';
    END IF;
  END IF;
  RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION ca_platform.check_job_update() FROM PUBLIC;
CREATE TRIGGER job_update BEFORE UPDATE ON ca_platform.job
  FOR EACH ROW EXECUTE FUNCTION ca_platform.check_job_update();

-- Transactional outbox: an event may be written only for a job that succeeded in the same transaction
-- (completed_at equals this transaction's timestamp), only unpublished, and afterwards only marked published.
CREATE FUNCTION ca_platform.check_outbox_insert() RETURNS trigger LANGUAGE plpgsql
  SET search_path = pg_catalog, pg_temp AS $$
BEGIN
  IF NEW.published_at IS NOT NULL OR NEW.publish_attempts <> 0 THEN
    RAISE EXCEPTION 'outbox events start unpublished' USING ERRCODE = '23514';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM ca_platform.job j WHERE j.tenant_id = NEW.tenant_id AND j.job_id = NEW.job_id
                 AND j.state = 'succeeded' AND j.completed_at = now()) THEN
    RAISE EXCEPTION 'outbox events are written only in the transaction that completes their job'
      USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION ca_platform.check_outbox_insert() FROM PUBLIC;
CREATE TRIGGER outbox_insert BEFORE INSERT ON ca_platform.outbox_event
  FOR EACH ROW EXECUTE FUNCTION ca_platform.check_outbox_insert();

CREATE FUNCTION ca_platform.check_outbox_update() RETURNS trigger LANGUAGE plpgsql
  SET search_path = pg_catalog, pg_temp AS $$
BEGIN
  IF (NEW.tenant_id, NEW.event_id, NEW.job_id, NEW.event_type, NEW.created_at) IS DISTINCT FROM
     (OLD.tenant_id, OLD.event_id, OLD.job_id, OLD.event_type, OLD.created_at)
     OR NEW.payload IS DISTINCT FROM OLD.payload THEN
    RAISE EXCEPTION 'outbox events are immutable' USING ERRCODE = '42501';
  END IF;
  IF OLD.published_at IS NOT NULL OR NEW.published_at IS NULL OR NEW.publish_attempts <> OLD.publish_attempts + 1 THEN
    RAISE EXCEPTION 'an outbox event is marked published exactly once' USING ERRCODE = '55000';
  END IF;
  RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION ca_platform.check_outbox_update() FROM PUBLIC;
CREATE TRIGGER outbox_update BEFORE UPDATE ON ca_platform.outbox_event
  FOR EACH ROW EXECUTE FUNCTION ca_platform.check_outbox_update();

-- Row-level security, forced (also for the owner), on every platform table.
ALTER TABLE ca_platform.tenant ENABLE ROW LEVEL SECURITY;
ALTER TABLE ca_platform.tenant FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON ca_platform.tenant
  USING (tenant_id = ca_platform.current_tenant()) WITH CHECK (tenant_id = ca_platform.current_tenant());
ALTER TABLE ca_platform.provider_binding ENABLE ROW LEVEL SECURITY;
ALTER TABLE ca_platform.provider_binding FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON ca_platform.provider_binding
  USING (tenant_id = ca_platform.current_tenant()) WITH CHECK (tenant_id = ca_platform.current_tenant());
ALTER TABLE ca_platform.resource_identity ENABLE ROW LEVEL SECURITY;
ALTER TABLE ca_platform.resource_identity FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON ca_platform.resource_identity
  USING (tenant_id = ca_platform.current_tenant()) WITH CHECK (tenant_id = ca_platform.current_tenant());
ALTER TABLE ca_platform.job ENABLE ROW LEVEL SECURITY;
ALTER TABLE ca_platform.job FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON ca_platform.job
  USING (tenant_id = ca_platform.current_tenant()) WITH CHECK (tenant_id = ca_platform.current_tenant());
ALTER TABLE ca_platform.outbox_event ENABLE ROW LEVEL SECURITY;
ALTER TABLE ca_platform.outbox_event FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON ca_platform.outbox_event
  USING (tenant_id = ca_platform.current_tenant()) WITH CHECK (tenant_id = ca_platform.current_tenant());

-- Least privilege. The four platform roles are created by db/bootstrap.py (NOBYPASSRLS, NOINHERIT) and have
-- no privilege on schema ca. None may DELETE or TRUNCATE anything.
GRANT USAGE ON SCHEMA ca_platform TO ca_platform_admin, ca_platform_app, ca_worker, ca_relay;
GRANT EXECUTE ON FUNCTION ca_platform.current_tenant() TO ca_platform_admin, ca_platform_app, ca_worker, ca_relay;
-- ca_platform_admin: registers tenants and their provider bindings.
GRANT SELECT, INSERT ON ca_platform.tenant, ca_platform.provider_binding TO ca_platform_admin;
-- ca_platform_app: reads bindings, records identities, enqueues jobs, reads job state.
GRANT SELECT ON ca_platform.tenant, ca_platform.provider_binding TO ca_platform_app;
GRANT SELECT, INSERT ON ca_platform.resource_identity, ca_platform.job TO ca_platform_app;
-- ca_worker: claims, completes and fails jobs (selected columns only), records identities, writes outbox events.
GRANT SELECT ON ca_platform.provider_binding TO ca_worker;
GRANT SELECT ON ca_platform.job TO ca_worker;
GRANT UPDATE (state, attempts, available_at, lease_owner, lease_token, lease_expires_at, last_error, updated_at,
              completed_at) ON ca_platform.job TO ca_worker;
GRANT SELECT, INSERT ON ca_platform.resource_identity TO ca_worker;
GRANT INSERT ON ca_platform.outbox_event TO ca_worker;
-- ca_relay: publishes outbox events and marks them published.
GRANT SELECT ON ca_platform.outbox_event TO ca_relay;
GRANT UPDATE (published_at, publish_attempts) ON ca_platform.outbox_event TO ca_relay;
