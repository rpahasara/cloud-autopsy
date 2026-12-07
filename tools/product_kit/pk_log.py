"""CA-P2-007c product kit: append-only, hash-chained attempt log and custodian anchors.

What the chain does and does not do (protocol section 6): each entry carries the SHA-256 of the entry before it,
so an edit, a gap or a reordering is detectable **against an anchor the custodian already holds**. The chain alone
is NOT tamper-proof: whoever holds the file can rewrite the whole chain consistently. Entries after the last
anchor are unverified until the next anchor, and verification reports them as such.
"""

import os
from pathlib import Path

import pk_schemas as S
from pk_common import KitError, canonical, digest, now_utc, safe_id, strict_json

GENESIS = "0" * 64


def entry_digest(entry):
    return digest({k: v for k, v in entry.items() if k != "entry_sha256"})


class AttemptLog:
    """Append one JSON line per event with O_APPEND, flushing and fsyncing before the event's action happens."""

    def __init__(self, path, session_id):
        self.path = Path(path)
        self.session_id = safe_id(session_id, "session_id")
        if self.path.exists():
            entries = read_log(self.path)
            self.seq = entries[-1]["seq"] if entries else 0
            self.head = entries[-1]["entry_sha256"] if entries else GENESIS
        else:
            self.seq, self.head = 0, GENESIS

    def append(self, kind, run_id, data):
        entry = {"entry_version": S.ATTEMPT_VERSION, "seq": self.seq + 1, "prev_sha256": self.head,
                 "utc": now_utc(), "kind": kind, "session_id": self.session_id, "run_id": run_id, "data": data}
        entry["entry_sha256"] = entry_digest(entry)
        S.validate_attempt_entry(entry)
        line = canonical(entry) + b"\n"
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0)
        fd = os.open(self.path, flags, 0o600)
        try:
            os.write(fd, line)
            os.fsync(fd)
        finally:
            os.close(fd)
        self.seq, self.head = entry["seq"], entry["entry_sha256"]
        return entry


def read_log(path):
    data = Path(path).read_bytes()
    if data and not data.endswith(b"\n"):
        raise KitError("attempt log: the last line is incomplete (truncated or interrupted write)")
    return [strict_json(line, f"attempt log line {i + 1}") for i, line in enumerate(data.splitlines())]


def verify_log(path, seal=None):
    """Check the chain and the attempt structure. Returns a report; raises KitError on any integrity failure.

    The report lists every run's attempt state: ``completed``, ``execution_failed`` (with stage) or
    ``interrupted`` (a start without an end: the process crashed or was killed; never re-run).
    """
    entries = read_log(path)
    if not entries:
        raise KitError("attempt log: empty")
    prev, problems = GENESIS, []
    for i, e in enumerate(entries, start=1):
        try:
            S.validate_attempt_entry(e)
        except KitError as exc:
            raise KitError(f"attempt log: {exc}") from None
        if e["seq"] != i:
            problems.append(f"seq {e['seq']} at position {i} (gap or reordering)")
        if e["prev_sha256"] != prev:
            problems.append(f"seq {e['seq']}: prev_sha256 does not match the previous entry")
        if entry_digest(e) != e["entry_sha256"]:
            problems.append(f"seq {e['seq']}: entry_sha256 does not match its content")
        prev = e["entry_sha256"]
    if problems:
        raise KitError("attempt log chain broken: " + "; ".join(problems))
    first = entries[0]
    if first["kind"] != "session_start":
        raise KitError("attempt log: the first entry must be session_start")
    session = first["session_id"]
    if any(e["session_id"] != session for e in entries):
        raise KitError("attempt log: entries from more than one session")
    if any(e["kind"] == "session_start" for e in entries[1:]):
        raise KitError("attempt log: a second session_start (a restarted session must use a new log)")
    if seal is not None and first["data"]["seal_sha256"] != seal["seal_sha256"]:
        raise KitError("attempt log: produced under a different seal")
    sealed = None
    if seal is not None:
        sealed = {f["family_id"]: f["spec_commitment"] for f in seal["families"]}
    runs, open_run, ended = {}, None, False
    for e in entries[1:]:
        if ended:
            raise KitError("attempt log: entries after session_end")
        if e["kind"] == "attempt_start":
            if open_run is not None:
                runs[open_run]["state"] = "interrupted"
            if e["run_id"] in runs:
                raise KitError(f"attempt log: {e['run_id']} attempted more than once (no silent retries)")
            fam, _ = S.parse_run_id(e["run_id"])
            if sealed is not None and sealed.get(fam) != e["data"]["spec_commitment"]:
                raise KitError(f"attempt log: {e['run_id']} is not a sealed run or its spec differs from the seal")
            runs[e["run_id"]] = {"state": "started", "failure_stage": None, "record_sha256": None}
            open_run = e["run_id"]
        elif e["kind"] == "attempt_end":
            if e["run_id"] != open_run:
                raise KitError(f"attempt log: attempt_end for {e['run_id']} without its attempt_start")
            d = e["data"]
            runs[open_run].update(state=d["status"], failure_stage=d["failure_stage"], record_sha256=d["record_sha256"])
            open_run = None
        elif e["kind"] == "session_end":
            if open_run is not None:
                runs[open_run]["state"] = "interrupted"
                open_run = None
            if e["data"]["attempts"] != len(runs):
                raise KitError("attempt log: session_end attempt count disagrees with the log")
            ended = True
    if open_run is not None:
        runs[open_run]["state"] = "interrupted"
    for r in runs.values():
        if r["state"] == "interrupted":
            r["failure_stage"] = "interrupted"
    return {"session_id": session, "entries": len(entries), "head_seq": entries[-1]["seq"],
            "start_utc": first["utc"], "end_utc": entries[-1]["utc"],
            "head_sha256": entries[-1]["entry_sha256"], "session_ended": ended, "start": first["data"], "runs": runs,
            "by_seq": {e["seq"]: e["entry_sha256"] for e in entries}}


def make_anchor(report, custodian_ref, outputs_aggregate_sha256=None):
    """The custodian's record of the chain head. It is meaningful only if the custodian keeps it outside the
    executor's control (protocol section 6)."""
    anchor = {"anchor_version": S.ANCHOR_VERSION, "session_id": report["session_id"], "seq": report["head_seq"],
              "entry_sha256": report["head_sha256"], "anchored_utc": now_utc(), "custodian_ref": custodian_ref,
              "outputs_aggregate_sha256": outputs_aggregate_sha256}
    return S.validate_anchor(anchor)


def check_anchors(report, anchors, outputs_aggregate_sha256):
    """Every anchor must match the chain. The final anchor must cover the whole log and the frozen outputs;
    otherwise the tail is unverified and truth is not released."""
    if not anchors:
        raise KitError("no custodian anchors: the attempt log cannot be verified against anything")
    for a in anchors:
        S.validate_anchor(a)
        if a["session_id"] != report["session_id"]:
            raise KitError("custodian anchor is for a different session")
        if report["by_seq"].get(a["seq"]) != a["entry_sha256"]:
            raise KitError(f"custodian anchor at seq {a['seq']} does not match the attempt log (altered log)")
    if min(a["seq"] for a in anchors) != 1:
        raise KitError("no custodian anchor at session start (seq 1)")
    # Consistency, not authenticity: the kit cannot prove who made an anchor. These checks catch anchors that
    # could not have been made as the protocol describes (several custodians, out of order, before the session).
    if len({a["custodian_ref"] for a in anchors}) != 1:
        raise KitError("custodian anchors name more than one custodian")
    ordered = sorted(anchors, key=lambda a: (a["seq"], a["anchored_utc"]))
    if any(b["anchored_utc"] < a["anchored_utc"] for a, b in zip(ordered, ordered[1:])):
        raise KitError("custodian anchors are not in time order with the log")
    if ordered[0]["anchored_utc"] < report["start_utc"]:
        raise KitError("a custodian anchor predates the session it anchors")
    final = max(anchors, key=lambda a: a["seq"])
    if final["seq"] != report["head_seq"]:
        raise KitError(f"entries {final['seq'] + 1}..{report['head_seq']} follow the last custodian anchor "
                       "and are unverified")
    if final["outputs_aggregate_sha256"] != outputs_aggregate_sha256:
        raise KitError("the final custodian anchor does not cover the frozen outputs")
    return {"anchors": len(anchors), "final_seq": final["seq"],
            "note": "hash chain verified against custodian anchors; not tamper-proof beyond the anchors"}
