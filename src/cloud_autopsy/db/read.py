"""Engine read path: load one sealed run as ``ca_engine``, through sealed-only views.

CA-P2-005a added the sealed run; CA-P2-006a adds its frozen clock declaration.
Everything is read in one ``REPEATABLE READ READ ONLY`` transaction, so the root, pages,
configuration, clock declaration and evidence come from one snapshot. Nothing here is trusted:
the engine re-decodes the plan and registry, verifies the manifest with ``verify_full`` against
the manifest digest recorded for the run, re-derives every evidence record, and re-checks the
clock declaration bytes against their recorded digest and the registry.
"""

from dataclasses import dataclass

from ..contracts import canonical
from ..contracts import frozen_input as fi
from ..contracts.plan import RunPlan
from ..contracts.sources import SourceRegistry


class SealedRunUnavailable(RuntimeError):
    """The run does not exist, is not sealed, or is not visible to this role."""


class EvidencePurgedByPolicy(SealedRunUnavailable):
    """CA-MS-04 P8: the run's evidence payloads were purged under a retention policy (tombstone present).
    Replay is unavailable by policy; this is not corruption."""

    reason = "purged_by_policy"


class EvidenceCorrupt(RuntimeError):
    """CA-MS-04 P8: an evidence payload of a sealed run is missing and no tombstone explains it."""

    reason = "evidence_missing_without_tombstone"


@dataclass(frozen=True)
class SealedRun:
    run_id: str
    investigation_id: str
    manifest_digest: str
    plan: RunPlan
    registry: SourceRegistry
    frozen: fi.FrozenInput
    evidence_records: tuple          # canonical record bytes, ordered by evidence_id
    clock_declaration_digest: object  # str, or None when the run has no declaration
    clock_declaration_bytes: object   # bytes, or None


def _tombstone_state(engine_db, run_id):
    """The run's lifecycle state ('marked', 'purged') or None. A database below migration 0014 has no lifecycle
    schema and therefore no tombstone (historical databases replay exactly as before)."""
    present = engine_db.one("SELECT EXISTS (SELECT 1 FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n "
                            "ON n.oid = c.relnamespace WHERE n.nspname = 'ca_lifecycle' "
                            "AND c.relname = 'sealed_run_state')")[0]
    if not present:
        return None
    row = engine_db.one("SELECT state FROM ca_lifecycle.sealed_run_state WHERE run_id = CAST(:r AS uuid)", r=run_id)
    return None if row is None else row[0]


def load_sealed_run(engine_db, run_id):
    with engine_db.transaction(isolation="REPEATABLE READ", read_only=True):
        return read_sealed_run(engine_db, run_id)


def read_sealed_run(engine_db, run_id):
    """Read a sealed run inside the caller's (read-only, repeatable-read) transaction."""
    head = engine_db.one("SELECT manifest_digest, CAST(investigation_id AS text) FROM ca.sealed_run "
                         "WHERE run_id = CAST(:r AS uuid)", r=run_id)
    if head is None:
        raise SealedRunUnavailable("run is not sealed or not visible")
    # CA-MS-04 P8, CA4-GPT-005: tombstone semantics do not depend on which bytes physically remain. A run whose
    # tombstone says 'purged' is unavailable by policy, even when its payloads are kept for another run or it
    # never had an evidence record; a 'marked' run is still available until its purge. Read in this snapshot.
    if _tombstone_state(engine_db, run_id) == "purged":
        raise EvidencePurgedByPolicy("evidence payloads of this run were purged by retention policy")
    config = engine_db.one("SELECT plan_bytes, registry_bytes FROM ca.sealed_run_configuration "
                           "WHERE run_id = CAST(:r AS uuid)", r=run_id)
    root = engine_db.one("SELECT root_bytes FROM ca.sealed_manifest_root WHERE run_id = CAST(:r AS uuid)",
                         r=run_id)
    pages = engine_db.run("SELECT page_bytes FROM ca.sealed_manifest_page WHERE run_id = CAST(:r AS uuid) "
                          "ORDER BY collection COLLATE \"C\", page_index", r=run_id)
    records = engine_db.run("SELECT record_bytes FROM ca.sealed_evidence_record WHERE run_id = CAST(:r AS uuid) "
                            "ORDER BY evidence_id COLLATE \"C\"", r=run_id)
    clocks = engine_db.one("SELECT declaration_digest, declaration_bytes FROM ca.sealed_clock_declaration "
                           "WHERE run_id = CAST(:r AS uuid)", r=run_id)
    if any(r[0] is None or len(bytes(r[0])) == 0 for r in records):
        # The run is not purged (checked above), so a NULL or zero-length payload is damage, not policy.
        raise EvidenceCorrupt("an evidence payload is missing and no purge tombstone explains it")
    registry = SourceRegistry.from_record(canonical.loads(bytes(config[1])))
    plan = RunPlan.from_record(canonical.loads(bytes(config[0])), registry)
    frozen = fi.FrozenInput(bytes(root[0]), tuple(bytes(p[0]) for p in pages))
    return SealedRun(run_id, head[1], head[0], plan, registry, frozen, tuple(bytes(r[0]) for r in records),
                     None if clocks is None else clocks[0], None if clocks is None else bytes(clocks[1]))
