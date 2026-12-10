"""Platform audit log (CA-MS-04 P7, FND-013, AUDIT-01; migration 0013). Synthetic data only.

``append`` writes one record through ``ca_audit.append`` (the only write path). ``verify`` re-reads the chain
and recomputes every record digest **in Python**, independently of the database's own digest function, then
checks sequence continuity and hash linkage from the genesis value or from the latest purge boundary.

What verification establishes, and what it does not:

* ``intact``: every record's digest matches its content and links to its predecessor;
* ``tampered`` at a position: a record was modified, deleted, inserted or reordered without recomputing every
  later hash (``reason`` says which check failed);
* ``truncated`` / ``rewritten``: only detectable against a **separately trusted checkpoint** (head sequence and
  hash kept outside this database) passed as ``trusted``. Without one, a privileged actor who truncates the
  tail, restores an older database or rewrites the chain from some point onward is **not** detected. The
  ``ca_audit.checkpoint`` table lives in the same database and is not such an anchor.

Records purged by the retention function verify as ``purged_by_policy`` up to the recorded boundary.
"""

import hashlib
import json

GENESIS = "0" * 64
VERSION = "ca-audit-record/0.1-provisional"
EVENTS = frozenset({
    "migration_window.opened", "migration_window.applied", "migration_window.closed", "job.state_changed",
    "authorization.denied", "security_config.changed", "lifecycle.marked", "lifecycle.purged", "audit.checkpoint",
    "audit.purged", "process.started", "process.stopped", "adapter.isolation_refused", "relay.reconciled"})


class AuditError(ValueError):
    """An append the audit module refuses before any statement (unknown event, oversized details)."""


def append(db, event, tenant_id=None, subject=None, details=None):
    """Append one record; returns its sequence number. Runs in the caller's transaction if one is open."""
    if event not in EVENTS:
        raise AuditError("audit event type is not registered")
    text = json.dumps(details or {}, sort_keys=True, separators=(",", ":"))
    if len(text.encode("utf-8")) > 4096:
        raise AuditError("audit details exceed 4096 bytes")
    return db.one("SELECT ca_audit.append(:e, CAST(:t AS uuid), :s, CAST(:d AS jsonb))",
                  e=event, t=tenant_id, s=subject, d=text)[0]


def migration_window_recorder(db):
    """An ``audit`` callback for ``db.migration_window`` that appends each window transition."""
    def record(entry):
        details = {k: v for k, v in entry.items() if k != "event"}
        append(db, entry["event"], subject="ca_migrator", details=details)
    return record


def digest(seq, version, at_micros, event, actor, tenant, subject, details_text, prev):
    fields = [str(seq), version, str(at_micros), event, actor, tenant or "", subject or "", details_text, prev]
    return hashlib.sha256("\x1f".join(fields).encode("utf-8")).hexdigest()


def verify(db, trusted=None):
    """Verify the chain as stored. ``trusted``: optional (seq, record_hash) kept outside the database."""
    rows = db.run("SELECT seq, record_version, (extract(epoch FROM recorded_at) * 1000000)::bigint, event_type, "
                  "actor_role, tenant_id::text, subject, details::text, prev_hash, record_hash "
                  "FROM ca_audit.record ORDER BY seq")
    boundary = db.one("SELECT seq, record_hash FROM ca_audit.checkpoint WHERE kind = 'purge_boundary' "
                      "ORDER BY checkpoint_id DESC LIMIT 1")
    report = {"status": "intact", "position": None, "reason": None, "records": len(rows),
              "purged_by_policy_upto": None if boundary is None else boundary[0],
              "head": None if not rows else (rows[-1][0], rows[-1][9])}

    def bad(status, position, reason):
        report.update(status=status, position=position, reason=reason)
        return report

    expected_seq, expected_prev = 1, GENESIS
    if boundary is not None:
        expected_seq, expected_prev = boundary[0] + 1, boundary[1]
    hashes = {}
    for seq, version, at, event, actor, tenant, subject, details, prev, stored in rows:
        if seq != expected_seq:
            return bad("tampered", expected_seq, "missing_or_inserted_record")
        if prev != expected_prev:
            return bad("tampered", seq, "broken_link")
        if digest(seq, version, at, event, actor, tenant, subject, details, prev) != stored:
            return bad("tampered", seq, "content_does_not_match_digest")
        hashes[seq] = stored
        expected_seq, expected_prev = seq + 1, stored
    if trusted is not None:
        t_seq, t_hash = trusted
        if t_seq not in hashes and (not rows or t_seq > rows[-1][0]):
            return bad("truncated", t_seq, "trusted_checkpoint_beyond_stored_head")
        if hashes.get(t_seq) != t_hash:
            return bad("rewritten", t_seq, "trusted_checkpoint_hash_differs")
    return report
