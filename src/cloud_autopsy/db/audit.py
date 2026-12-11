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

CA4-GPT-003: each record carries its ``origin``. ``database`` records are written only by database code (job
transitions, lifecycle and audit purges); ``application_assertion`` records are what a role asserted through
``append``, which the database accepts only for the event types, roles and closed detail schemas of
``ca_audit.event_policy`` (mirrored in ``ASSERTIONS`` so a caller is refused before any statement). The hash
chain shows a record is unchanged since it was written; it never shows that an assertion is true.

CA4-GPT-004: ``verify`` reads the records and the retention boundary in one ``REPEATABLE READ READ ONLY``
transaction, so a concurrent purge or append cannot make the two reads disagree. A trusted checkpoint at the
retention boundary is compared with the recorded boundary hash; one older than the boundary cannot be checked
any more (its records were purged) and is reported ``checkpoint_unverifiable``, never ``intact``. Take a new
trusted checkpoint at or after each purge boundary.
"""

import hashlib
import json
import re

GENESIS = "0" * 64
VERSION = "ca-audit-record/0.2-provisional"
DATABASE_EVENTS = frozenset({"job.state_changed", "lifecycle.marked", "lifecycle.purged", "audit.checkpoint",
                             "audit.purged"})
_WINDOW_ROLES = ("ca_platform_admin", "ca_lifecycle")
_PROCESS_ROLES = ("ca_platform_app", "ca_platform_admin", "ca_worker", "ca_relay")
# Mirror of ca_audit.event_policy for application assertions: event -> (permitted roles, detail schema).
ASSERTIONS = {
    "migration_window.opened": (_WINDOW_ROLES, {"login": "bool", "owner_set": "bool", "backends": "int",
                                                "recovered": "bool"}),
    "migration_window.applied": (_WINDOW_ROLES, {"migrations": "ident_array"}),
    "migration_window.closed": (_WINDOW_ROLES, {"login": "bool", "owner_set": "bool", "backends": "int",
                                                "terminated_sessions": "int", "recovered": "bool",
                                                "migrator_close_failed": "bool"}),
    "authorization.denied": (_PROCESS_ROLES, {"operation": "ident", "reason": "ident"}),
    "security_config.changed": (("ca_platform_admin",), {"setting": "ident",
                                                         "change": ["enabled", "disabled", "updated"]}),
    "process.started": (_PROCESS_ROLES, {"role": ["api", "worker", "relay"], "mode": ["development", "secure"]}),
    "process.stopped": (_PROCESS_ROLES, {"role": ["api", "worker", "relay"], "reason": "ident"}),
    "adapter.isolation_refused": (("ca_worker",), {"adapter": "ident", "stage": "ident"}),
    "relay.reconciled": (("ca_relay",), {"published_not_delivered": "int", "delivered_not_published": "int",
                                         "unknown_to_outbox": "int"}),
}
EVENTS = DATABASE_EVENTS | frozenset(ASSERTIONS)
_IDENT = re.compile(r"[a-z0-9][a-z0-9_.:/<>-]{0,63}")


class AuditError(ValueError):
    """An append the audit module refuses before any statement (not assertable, non-conforming details)."""


def details_conform(schema, details):
    """The Python mirror of ``ca_audit.details_conform``."""
    if not isinstance(details, dict):
        return False
    for key, value in details.items():
        kind = schema.get(key)
        if kind == "int":
            ok = type(value) is int and 0 <= value <= 999_999_999
        elif kind == "bool":
            ok = type(value) is bool
        elif kind == "ident":
            ok = isinstance(value, str) and _IDENT.fullmatch(value) is not None
        elif kind == "ident_array":
            ok = isinstance(value, list) and len(value) <= 64 and all(
                isinstance(v, str) and _IDENT.fullmatch(v) for v in value)
        elif isinstance(kind, list):
            ok = isinstance(value, str) and value in kind
        else:
            ok = False
        if not ok:
            return False
    return True


def append(db, event, tenant_id=None, subject=None, details=None):
    """Assert one event; returns its sequence number. Runs in the caller's transaction if one is open."""
    if event not in ASSERTIONS:
        raise AuditError("this audit event type cannot be asserted by a role")
    details = details or {}
    if not details_conform(ASSERTIONS[event][1], details):
        raise AuditError("audit details do not conform to the event schema")
    text = json.dumps(details, sort_keys=True, separators=(",", ":"))
    return db.one("SELECT ca_audit.append(:e, CAST(:t AS uuid), :s, CAST(:d AS jsonb))",
                  e=event, t=tenant_id, s=subject, d=text)[0]


def migration_window_recorder(db):
    """An ``audit`` callback for ``db.migration_window`` that appends each window transition."""
    def record(entry):
        details = {}
        for key, value in entry.items():
            if key == "state":
                details.update(value)
            elif key != "event":
                details[key] = value
        append(db, entry["event"], subject="ca_migrator", details=details)
    return record


def digest(seq, version, at_micros, event, origin, actor, tenant, subject, details_text, prev):
    fields = [str(seq), version, str(at_micros), event, origin, actor, tenant or "", subject or "", details_text,
              prev]
    return hashlib.sha256("\x1f".join(fields).encode("utf-8")).hexdigest()


def verify(db, trusted=None):
    """Verify the chain as stored, from one snapshot. ``trusted``: optional (seq, record_hash) kept outside the
    database."""
    with db.transaction(isolation="REPEATABLE READ", read_only=True):
        rows = db.run("SELECT seq, record_version, (extract(epoch FROM recorded_at) * 1000000)::bigint, "
                      "event_type, origin, actor_role, tenant_id::text, subject, details::text, prev_hash, "
                      "record_hash FROM ca_audit.record ORDER BY seq")
        boundary = db.one("SELECT seq, record_hash FROM ca_audit.checkpoint WHERE kind = 'purge_boundary' "
                          "ORDER BY checkpoint_id DESC LIMIT 1")
    report = {"status": "intact", "position": None, "reason": None, "records": len(rows),
              "purged_by_policy_upto": None if boundary is None else boundary[0],
              "head": None if not rows else (rows[-1][0], rows[-1][10]),
              "origins": {}}

    def bad(status, position, reason):
        report.update(status=status, position=position, reason=reason)
        return report

    expected_seq, expected_prev = 1, GENESIS
    if boundary is not None:
        expected_seq, expected_prev = boundary[0] + 1, boundary[1]
    hashes = {}
    for seq, version, at, event, origin, actor, tenant, subject, details, prev, stored in rows:
        if seq != expected_seq:
            return bad("tampered", expected_seq, "missing_or_inserted_record")
        if prev != expected_prev:
            return bad("tampered", seq, "broken_link")
        if digest(seq, version, at, event, origin, actor, tenant, subject, details, prev) != stored:
            return bad("tampered", seq, "content_does_not_match_digest")
        hashes[seq] = stored
        report["origins"][origin] = report["origins"].get(origin, 0) + 1
        expected_seq, expected_prev = seq + 1, stored
    if trusted is not None:
        t_seq, t_hash = trusted
        if boundary is not None and t_seq < boundary[0]:
            return bad("checkpoint_unverifiable", t_seq, "trusted_checkpoint_precedes_retention_boundary")
        if boundary is not None and t_seq == boundary[0]:
            hashes[t_seq] = boundary[1]  # the remaining chain links to it (checked above)
        if t_seq not in hashes and (not rows or t_seq > rows[-1][0]):
            return bad("truncated", t_seq, "trusted_checkpoint_beyond_stored_head")
        if hashes.get(t_seq) != t_hash:
            return bad("rewritten", t_seq, "trusted_checkpoint_hash_differs")
    return report
