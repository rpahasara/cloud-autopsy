"""Retention, purge and tombstones (CA-MS-04 P8, FND-012, AC-4; migration 0014). Synthetic data only.

Run as ``ca_lifecycle``. A sealed run is first ``mark``ed (its retention period under a provisional policy
must have elapsed; CA-DEC-005 is Proposed), then ``purge``d: every stored copy of its evidence payloads is
removed unless another unmarked run still needs it, the purge is verified inside the same transaction, and
the minimized tombstone records the outcome. Both steps are audited (``ca_audit``). A replay of a purged run
raises ``read.EvidencePurgedByPolicy`` (unavailable by policy), never a corruption error; a missing payload
without a tombstone raises ``read.EvidenceCorrupt``. Sealed manifests, identities and digests are kept.
Destructive operations are exercised only against disposable synthetic databases.
"""

TEST_POLICY = "synthetic_test_immediate"   # retention 0 seconds: disposable test databases only
DEFAULT_POLICY = "synthetic_evidence_default"  # 180 days, provisional


def mark(db, run_id, policy=DEFAULT_POLICY):
    with db.transaction():
        return db.one("SELECT ca_lifecycle.mark(CAST(:r AS uuid), :p)", r=run_id, p=policy)[0]


def purge(db, run_id):
    """Purge a marked run's payloads; returns the number of evidence versions purged."""
    with db.transaction():
        return db.one("SELECT ca_lifecycle.purge(CAST(:r AS uuid))", r=run_id)[0]


def tombstone(db, run_id):
    row = db.one("SELECT policy_class, state, payloads_purged FROM ca_lifecycle.run_tombstone "
                 "WHERE run_id = CAST(:r AS uuid)", r=run_id)
    return None if row is None else {"policy": row[0], "state": row[1], "payloads_purged": row[2]}
