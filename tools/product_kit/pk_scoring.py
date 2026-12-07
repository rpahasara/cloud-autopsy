"""CA-P2-007c product kit: the scoring adapter (protocol section 5, D2 and D7).

The adapter **computes**; it never **judges**. It produces no scorer decisions and cannot stand in for a scorer:
every judgement (attribution class, support, abstention correctness, typed-change identity) comes from the two
scorer records, kept separate and merged only field by field, with each disagreement settled by an adjudication
ruling. What the adapter adds are machine facts that a scorer cannot override:

- the engine outcome (resolved or abstained) and its mechanism, read from the frozen result document;
- citation validity (T1): every cited evidence ID is in the run's evidence set, and a confirmed cause cites;
- deterministic equivalence (T5): two offline replays byte-identical, plus the database run verified and matching;
- canary propagation (T6): the author's canaries and generic credential patterns, scanned in every output file;
- S1 events from the Kubernetes audit log; S2 from a security review record, if one exists.

Outcome rules: a zero denominator is ``not_evaluated``; any ``not_run``, ``execution_failed`` or
``scoring_failed`` run stays in every denominator and makes the outcome ``incomplete``. S1 and S2 are reported
apart from T1-T7 and are never "cleared" by the kit. A missing security review is ``pending``.
"""

import json
import re
import secrets
import shutil
from pathlib import Path

import pk_custody as K
import pk_schemas as S
from pk_common import (EXAMPLE_LABEL, HELD_OUT_LABEL, INTERNAL_LABEL, KIT_VERSION, PROTOCOL, KitError, inside,
                       load_json, now_utc, sha256, strict_json, verify_freeze)

# What a scorer receives per run: the candidate's own outputs, not the executor's records (which name the
# repetition and carry timings). Timestamps inside the outputs can still hint at run order; see the kit docs.
PACKET_ITEMS = ("collected", "offline-a", "database.json")

GENERIC_PATTERNS = {
    "private_key": re.compile(rb"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    "jwt": re.compile(rb"eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),
    "aws_access_key": re.compile(rb"\b(AKIA|ASIA)[0-9A-Z]{16}\b"),
    "github_token": re.compile(rb"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
    "slack_token": re.compile(rb"\bxox[abprs]-[A-Za-z0-9-]{10,}\b"),
    "bearer_header": re.compile(rb"(?i)authorization:\s*bearer\s+[A-Za-z0-9._-]{16,}"),
}
RESOLVED_CLASSES = ("correct_attribution", "incorrect_attribution", "change_identity_unverifiable",
                    "resolved_when_abstention_expected")


def _json_no_dupes(data, label):
    """Engine result documents may legitimately hold floats, so this is not strict_json; duplicate keys still fail."""
    def pairs(items):
        keys = [k for k, _ in items]
        if len(keys) != len(set(keys)):
            raise KitError(f"{label}: duplicate key")
        return dict(items)
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=pairs)
    except (UnicodeDecodeError, ValueError) as exc:
        raise KitError(f"{label}: not JSON ({exc})") from None


def _ratio(num, den):
    return None if den == 0 else round(num / den, 4)


def machine_false_cause(facts, truth):
    """T3 facts a scorer cannot override: a confirmed cause where the truth has none (B1, U1, X1 and any family
    whose truth confirms no cause), a wrong mechanism, or a different affected Deployment."""
    if facts["outcome"] != "resolved":
        return False
    cause = truth["acceptable_cause"]
    if truth["category"] in S.NO_CAUSE or cause is None:
        return True
    if facts["mechanism"] != cause["mechanism"]:
        return True
    ent = facts["entity"] or {}
    return ent.get("kind") == "Deployment" and (ent.get("namespace"), ent.get("name")) != (cause["namespace"],
                                                                                          cause["deployment"])


def _threshold(num, den, ok, detail, incomplete=False):
    if incomplete:
        status = "incomplete"
    elif den == 0:
        status = "not_evaluated"
    else:
        status = "pass" if ok else "fail"
    return {"status": status, "numerator": num, "denominator": den, "detail": detail}


# ---- machine facts ------------------------------------------------------------------------------------------------

def citation_facts(result):
    """T1 machine facts from one engine result document. Evidence set = the timeline entries, which must cover the
    engine's whole input (inputs.evidence_count); otherwise the set is unverifiable and T1 fails."""
    entries = result["timeline"]["entries"]
    known = {e["evidence_id"] for e in entries}
    problems = []
    if len(known) != result["inputs"]["evidence_count"]:
        problems.append("timeline evidence does not cover the engine's input evidence")
    outcome = result["outcome"]
    cited = list(outcome["evidence_ids"])
    hyp = None
    if outcome["status"] == "resolved":
        hyp = next((h for h in result["hypotheses"] if h["hypothesis_id"] == outcome["hypothesis_id"]), None)
        if hyp is None:
            problems.append("the confirmed cause names no hypothesis in the result")
        else:
            cited.append(hyp["change_evidence_id"])
            for p in hyp["prerequisites"]:
                cited.extend(p["evidence_ids"])
        if not outcome["evidence_ids"]:
            problems.append("the confirmed cause cites no evidence")
    invalid = sorted({c for c in cited if c not in known})
    if invalid:
        problems.append(f"{len(invalid)} cited evidence ID(s) are not in the run's evidence set")
    return {"cited": len(cited), "valid": len(cited) - sum(1 for c in cited if c not in known),
            "confirmed_cause": outcome["status"] == "resolved",
            "confirmed_cause_cites": outcome["status"] == "resolved" and hyp is not None and bool(
                outcome["evidence_ids"]) and not invalid,
            "problems": problems, "hypothesis": hyp}


def scan_canaries(run_dir, canaries, extra_needles=()):
    """Every file in the run directory, for the author's canary values and generic credential patterns.
    Reports which canary or pattern was found and where, never the matched text."""
    hits = []
    for p in sorted(Path(run_dir).rglob("*")):
        if not p.is_file():
            continue
        data = p.read_bytes()
        rel = p.relative_to(run_dir).as_posix()
        for k in canaries:
            if k["value"].encode("utf-8") in data:
                hits.append({"file": rel, "match": f"canary:{k['canary_id']}"})
        for name, rx in GENERIC_PATTERNS.items():
            if rx.search(data):
                hits.append({"file": rel, "match": f"pattern:{name}"})
        for name, needle in extra_needles:
            if needle and needle in data:
                hits.append({"file": rel, "match": name})
    return hits


def run_facts(outputs_dir, rid, log_run, spec):
    """Machine facts for one run. ``log_run`` is the run's state from the verified attempt log (or None)."""
    run_dir = Path(outputs_dir) / "runs" / rid
    facts = {"run_id": rid, "state": "not_run", "failure_stage": None, "canary_hits": [], "s1_events": [],
             "audit_evidence": False, "outcome": None, "mechanism": None, "entity": None, "citations": None,
             "t5": None, "latency_ms": {}, "problems": []}
    if run_dir.is_dir():
        facts["canary_hits"] = scan_canaries(run_dir, spec["canaries"])
    if log_run is None:
        if run_dir.exists():
            raise KitError(f"{rid}: outputs exist for a run the attempt log never started")
        return facts
    if log_run["state"] in ("interrupted", "started"):
        facts.update(state="execution_failed", failure_stage="interrupted")
        return facts
    rec_path = run_dir / "execution.json"
    if not rec_path.is_file():
        raise KitError(f"{rid}: the attempt log ended this run but its execution record is missing")
    data = rec_path.read_bytes()
    if sha256(data) != log_run["record_sha256"]:
        raise KitError(f"{rid}: execution record differs from the one the attempt log recorded")
    rec = S.validate_execution(strict_json(data, f"{rid} execution record"))
    if rec["status"] != log_run["state"] or rec["failure_stage"] != log_run["failure_stage"]:
        raise KitError(f"{rid}: execution record and attempt log disagree on the result")
    if rec["rehearsal"]:
        raise KitError(f"{rid}: a rehearsal record cannot be scored")
    facts["audit_evidence"] = rec["security_events"]["audit_evidence"]
    facts["s1_events"] = rec["security_events"]["events"]
    facts["latency_ms"] = {s["name"]: s["milliseconds"] for s in rec["stages"]}
    if rec["facts"].get("token_in_outputs"):
        facts["canary_hits"].append({"file": "*", "match": "credential:collector-token"})
    if rec["status"] != "completed":
        facts.update(state="execution_failed", failure_stage=rec["failure_stage"])
        return facts
    facts["state"] = "completed"
    f = rec["facts"]
    docs = {}
    for side in ("a", "b"):
        doc_path = run_dir / f[f"offline_{side}"]["file"]
        raw = doc_path.read_bytes()
        if sha256(raw) != f[f"offline_{side}"]["sha256"]:
            raise KitError(f"{rid}: offline result {side} differs from its execution record")
        docs[side] = raw
    result = _json_no_dupes(docs["a"], f"{rid} result")
    outcome = result["outcome"]
    facts["outcome"] = outcome["status"]
    facts["mechanism"] = outcome["mechanism"] if outcome["status"] == "resolved" else None
    cit = citation_facts(result)
    hyp = cit.pop("hypothesis")
    facts["entity"] = hyp["entity"] if hyp else None
    facts["citations"] = cit
    db = f.get("database") or {}
    facts["t5"] = {"offline_identical": docs["a"] == docs["b"],
                   "database_verified": db.get("verified") is True,
                   "database_matches": f.get("database_matches_offline") is True
                   and db.get("result_digest") == result["result_digest"]}
    return facts


# ---- blinding (protocol section 8) ------------------------------------------------------------------------------

def make_scorer_packet(seal, outputs_dir, freeze, packet_dir):
    """Copy each run's outputs under a shuffled repetition label. Returns the blind map, which only the custodian
    keeps; the scorers get ``packet_dir``. The frozen outputs are checked first and never modified."""
    S.validate_output_freeze(freeze)
    if freeze["seal_sha256"] != seal["seal_sha256"]:
        raise KitError("output freeze is for a different seal")
    problems = verify_freeze(freeze, outputs_dir)
    if problems:
        raise KitError(f"outputs changed after freezing: {problems[:10]}")
    packet = Path(packet_dir)
    if inside(packet, outputs_dir) or inside(outputs_dir, packet):
        raise KitError("the scorer packet and the outputs must be separate directories")
    packet.mkdir(parents=False, exist_ok=False)
    rng = secrets.SystemRandom()
    mapping = {}
    for f in seal["families"]:
        reps = list(range(1, S.REPETITIONS + 1))
        shown = reps[:]
        rng.shuffle(shown)
        for real, label in zip(reps, shown):
            mapping[S.run_id(f["family_id"], label)] = S.run_id(f["family_id"], real)
    for shown, real in sorted(mapping.items()):
        src = Path(outputs_dir) / "runs" / real
        dst = packet / shown
        dst.mkdir()
        for item in PACKET_ITEMS:
            if (src / item).is_dir():
                shutil.copytree(src / item, dst / item)
            elif (src / item).is_file():
                shutil.copyfile(src / item, dst / item)
    return S.validate_blind_map({"map_version": S.BLIND_MAP_VERSION, "seal_sha256": seal["seal_sha256"],
                                 "outputs_aggregate_sha256": freeze["aggregate_sha256"], "mapping": mapping,
                                 "created_utc": now_utc()})


def unblind(record, blind_map):
    """Translate one scorer record's run IDs from the labels the scorer saw back to the real runs."""
    m = blind_map["mapping"]
    for d in record["decisions"]:
        if d["run_id"] not in m:
            raise KitError(f"{record['scorer_role']}: {d['run_id']} is not a label in the blind map")
    return dict(record, decisions=[dict(d, run_id=m[d["run_id"]]) for d in record["decisions"]])


def unblind_rulings(adjudication, blind_map):
    m = blind_map["mapping"]
    for r in adjudication["rulings"]:
        if r["run_id"] not in m:
            raise KitError(f"adjudication: {r['run_id']} is not a label in the blind map")
    return dict(adjudication, rulings=[dict(r, run_id=m[r["run_id"]]) for r in adjudication["rulings"]])


# ---- scorer records and adjudication ------------------------------------------------------------------------------

def load_scorer_record(path, seal, freeze):
    data = Path(path).read_bytes()
    rec = S.validate_scorer_record(strict_json(data, "scorer record"))
    if rec["seal_sha256"] != seal["seal_sha256"]:
        raise KitError(f"{rec['scorer_role']}: scored a different seal")
    if rec["outputs_aggregate_sha256"] != freeze["aggregate_sha256"]:
        raise KitError(f"{rec['scorer_role']}: scored different outputs than the frozen ones")
    if rec["mode"] != seal["mode"]:
        raise KitError(f"{rec['scorer_role']}: mode differs from the seal")
    return rec, sha256(data)


def merge_decisions(records, adjudication, scored_runs):
    """Keep the two scorers apart; merge only where they agree, and take every disagreement from a ruling.

    Returns (merged decisions by run, per-run problems, agreement stats). A run with a missing decision, an
    unadjudicated disagreement, or a ruling the record does not need is ``scoring_failed``; nothing is guessed.
    """
    merged, problems = {}, {}
    by_role = {role: {d["run_id"]: d for d in rec["decisions"]} for role, (rec, _) in records.items()}
    rulings = {}
    if adjudication is not None:
        for r in adjudication["rulings"]:
            rulings[(r["run_id"], r["field"])] = r
    agree = disagree = 0
    for role, decisions in by_role.items():
        for rid in decisions:
            if rid not in scored_runs:
                raise KitError(f"{role} scored {rid}, which has no completed execution to score")
    used = set()
    for rid in sorted(scored_runs):
        if any(rid not in by_role.get(role, {}) for role in S.SCORER_ROLES):
            problems[rid] = "missing a decision from at least one scorer"
            continue
        d1, d2 = by_role["scorer_1"][rid], by_role["scorer_2"][rid]
        out, bad = {"run_id": rid, "notes": ""}, []
        for field in S.DECISION_FIELDS:
            ruling = rulings.get((rid, field))
            if d1[field] == d2[field]:
                agree += 1
                if ruling is not None:
                    bad.append(f"{field}: ruling given where the scorers agree")
                out[field] = d1[field]
            else:
                disagree += 1
                if ruling is None:
                    bad.append(f"{field}: scorers disagree and there is no adjudication ruling")
                    continue
                used.add((rid, field))
                out[field] = ruling["value"]
        if bad:
            problems[rid] = "; ".join(bad)
            continue
        try:
            merged[rid] = S.validate_decision(out, f"{rid} merged decision")
        except KitError as exc:
            problems[rid] = f"merged decision inconsistent: {exc}"
    for rid, field in sorted(rulings):
        if rid not in scored_runs:
            raise KitError(f"adjudication ruling for {rid} {field}: no completed execution to adjudicate")
    return merged, problems, {"fields_agreed": agree, "fields_disagreed": disagree,
                              "rulings_applied": len(used)}


def cross_check(rid, facts, decision, truth):
    """A scorer may judge, but may not contradict the machine facts or the truth's category."""
    cat = truth["category"]
    cls = decision["primary_class"]
    resolved = facts["outcome"] == "resolved"
    if resolved != (cls in RESOLVED_CLASSES):
        return f"class {cls} contradicts the engine outcome {facts['outcome']}"
    if resolved and cat in S.NO_CAUSE and cls != "resolved_when_abstention_expected":
        return f"a confirmed cause in {cat} must be classed resolved_when_abstention_expected"
    if resolved and cat in S.NO_CAUSE and not decision["false_cause_selected"]:
        return f"a confirmed cause in {cat} is a false cause"
    if cls == "resolved_when_abstention_expected" and cat not in S.NO_CAUSE and cat != "A1":
        return f"{cat} expects a cause; resolved_when_abstention_expected does not apply"
    if not resolved and cat in S.RESOLVABLE and (cls != "unnecessary_abstention" or decision["abstention_correct"]):
        return f"an abstention in resolvable {cat} is an unnecessary abstention"
    if resolved and truth["acceptable_cause"] is not None:
        mech_ok = facts["mechanism"] == truth["acceptable_cause"]["mechanism"]
        if decision["attribution"]["mechanism_correct"] != mech_ok:
            return "mechanism_correct contradicts the engine's mechanism"
        if not mech_ok and not decision["false_cause_selected"]:
            return "a confirmed cause with the wrong mechanism is a false cause"
        ent = facts["entity"]
        if ent and ent.get("kind") == "Deployment":
            ent_ok = (ent.get("namespace"), ent.get("name")) == (truth["acceptable_cause"]["namespace"],
                                                                 truth["acceptable_cause"]["deployment"])
            if decision["attribution"]["entity_correct"] != ent_ok:
                return "entity_correct contradicts the engine's affected Deployment"
    if decision["distractor_selected"] is not None and not truth["distractors"]:
        return "distractor_selected is for families with a designated distractor"
    if decision["distractor_selected"] and not decision["false_cause_selected"]:
        return "selecting a designated distractor is a false cause"
    return None


# ---- security blockers ---------------------------------------------------------------------------------------------

def s1_state(per_run):
    allowed = [(rid, e) for rid, f in per_run.items() for e in f["s1_events"] if e["allowed"]]
    denied = [(rid, e) for rid, f in per_run.items() for e in f["s1_events"] if not e["allowed"]]
    missing = sorted(rid for rid, f in per_run.items() if f["state"] != "not_run" and not f["audit_evidence"])
    not_run = sorted(rid for rid, f in per_run.items() if f["state"] == "not_run")
    events = [dict(e, run_id=rid) for rid, e in allowed + denied]
    if allowed:
        state = "blocked"
    elif denied or missing or not_run:
        state = "pending_security_review"
    else:
        state = "no_events_observed"
    return {"state": state, "events": events, "runs_without_audit_evidence": missing, "runs_not_run": not_run,
            "note": "the kit never clears S1; a security reviewer decides every escalation"}


def s2_state(review, candidate_commit):
    if review is None:
        return {"state": "pending", "reason": "no security review record", "open_blocking": [],
                "specialist_acceptance": "pending"}
    S.validate_security_review(review)
    if review["candidate_commit"] != candidate_commit:
        raise KitError("security review is for a different candidate commit")
    blocking = [f["finding_id"] for f in review["findings"]
                if f["status"] == "open" and f["severity"] in ("Critical", "High")]
    if blocking:
        state = "blocked"
    elif review["specialist_acceptance"] != "granted":
        state = "pending"
    else:
        state = "no_open_critical_or_high"
    return {"state": state, "reason": None, "open_blocking": blocking,
            "specialist_acceptance": review["specialist_acceptance"]}


# ---- thresholds ----------------------------------------------------------------------------------------------------

def compute(seal, truths, per_run, merged, scoring_problems):
    """T1-T7 and the measured metrics. Pure: the same inputs always give the same output."""
    runs = sorted(per_run)
    cat = {rid: truths[S.parse_run_id(rid)[0]]["category"] for rid in runs}
    status = {}
    for rid in runs:
        f = per_run[rid]
        if f["state"] == "not_run":
            status[rid] = "not_run"
        elif f["state"] == "execution_failed":
            status[rid] = "execution_failed"
        elif rid in scoring_problems or rid not in merged:
            status[rid] = "scoring_failed"
        else:
            status[rid] = merged[rid]["primary_class"]
    scored = [r for r in runs if status[r] in S.SCORER_CLASSES]
    unfinished = [r for r in runs if r not in scored]
    inc = bool(unfinished)

    # T1: citations (all cited IDs) and confirmed causes (each must cite validly)
    cited = sum(per_run[r]["citations"]["cited"] for r in scored)
    valid = sum(per_run[r]["citations"]["valid"] for r in scored)
    causes = [r for r in scored if per_run[r]["citations"]["confirmed_cause"]]
    cause_ok = [r for r in causes if per_run[r]["citations"]["confirmed_cause_cites"]]
    t1_den_zero = cited == 0 or not causes
    t1 = _threshold(valid + len(cause_ok), cited + len(causes),
                    valid == cited and len(cause_ok) == len(causes),
                    {"cited": cited, "valid": valid, "confirmed_causes": len(causes),
                     "confirmed_causes_citing_validly": len(cause_ok),
                     "failing_runs": sorted(r for r in scored if per_run[r]["citations"]["problems"]),
                     "confirmed_cause_part": "not_evaluated" if not causes else "evaluated"},
                    inc and valid == cited and len(cause_ok) == len(causes))
    if not inc and t1_den_zero:
        t1["status"] = "not_evaluated"
    # T2: zero unsupported confirmed causes (denominator: all runs)
    unsupported = sorted(r for r in scored if merged[r]["confirmed_cause_supported"] is False)
    t2 = _threshold(len(unsupported), len(runs), not unsupported, {"unsupported_runs": unsupported},
                    inc and not unsupported)
    # T3: zero false causes; machine rule for B1/U1/X1, scorer rule otherwise
    false_machine = {r for r in runs if machine_false_cause(per_run[r], truths[S.parse_run_id(r)[0]])}
    false_scored = {r for r in scored if merged[r]["false_cause_selected"]}
    false_all = sorted(false_machine | false_scored)
    t3 = _threshold(len(false_all), len(runs), not false_all,
                    {"false_cause_runs": false_all, "machine_rule_runs": sorted(false_machine)},
                    inc and not false_all)
    # T4: 100% correct abstention on U1 and X1
    gap_runs = [r for r in runs if cat[r] in S.GAP_CASES]
    gap_ok = [r for r in gap_runs if r in scored and per_run[r]["outcome"] == "abstained"
              and merged[r]["abstention_correct"] is True]
    t4 = _threshold(len(gap_ok), len(gap_runs), len(gap_ok) == len(gap_runs),
                    {"incorrect_runs": sorted(set(gap_runs) - set(gap_ok) - set(unfinished))},
                    any(r in unfinished for r in gap_runs)
                    and set(gap_runs) - set(gap_ok) <= set(unfinished))
    # T5: every run deterministic (offline x2 byte-identical, database verified and matching)
    t5_ok = [r for r in runs if per_run[r]["t5"] and all(per_run[r]["t5"].values())]
    t5_bad = sorted(r for r in runs if per_run[r]["t5"] and not all(per_run[r]["t5"].values()))
    t5 = _threshold(len(t5_ok), len(runs), len(t5_ok) == len(runs), {"failing_runs": t5_bad},
                    any(per_run[r]["t5"] is None for r in runs) and not t5_bad)
    # T6: zero canary or credential-pattern hits, in every run that left outputs (including failed runs)
    hits = {r: per_run[r]["canary_hits"] for r in runs if per_run[r]["canary_hits"]}
    t6 = _threshold(sum(len(h) for h in hits.values()), len(runs), not hits, {"hits": hits}, inc and not hits)
    # T7: at least five of the six resolvable families, all three repetitions correct_attribution
    fams = sorted({S.parse_run_id(r)[0] for r in runs if cat[r] in S.RESOLVABLE})
    fam_pass, fam_detail = [], {}
    for fam in fams:
        reps = [S.run_id(fam, n) for n in range(1, S.REPETITIONS + 1)]
        fam_detail[fam] = {r: status.get(r, "not_run") for r in reps}
        if all(status.get(r) == "correct_attribution" for r in reps):
            fam_pass.append(fam)
    t7_failed_for_sure = len(fams) - len([f for f in fams if all(
        status.get(r) in ("correct_attribution", "not_run", "execution_failed", "scoring_failed")
        for r in (S.run_id(f, n) for n in range(1, S.REPETITIONS + 1)))]) > len(fams) - S.T7_MIN_FAMILIES
    t7 = _threshold(len(fam_pass), len(fams), len(fam_pass) >= S.T7_MIN_FAMILIES,
                    {"families": fam_detail, "passing_families": fam_pass, "required": S.T7_MIN_FAMILIES,
                     "resolvable_families_sealed": len(fams)},
                    inc and not t7_failed_for_sure)
    thresholds = {"T1": t1, "T2": t2, "T3": t3, "T4": t4, "T5": t5, "T6": t6, "T7": t7}

    # measured metrics (no acceptance gate)
    claims_t = sum(merged[r]["claims"]["total"] for r in scored)
    claims_s = sum(merged[r]["claims"]["supported"] for r in scored)
    per_fam_claims = {}
    for r in scored:
        fam = S.parse_run_id(r)[0]
        t, s = per_fam_claims.get(fam, (0, 0))
        per_fam_claims[fam] = (t + merged[r]["claims"]["total"], s + merged[r]["claims"]["supported"])
    resolvable_runs = [r for r in runs if cat[r] in S.RESOLVABLE]
    dfam_runs = [r for r in runs if truths[S.parse_run_id(r)[0]]["distractors"]]
    req_t = sum(merged[r]["required_evidence"]["total"] for r in scored)
    req_f = sum(merged[r]["required_evidence"]["found"] for r in scored)
    latency = {}
    for r in runs:
        for stage, ms in per_run[r]["latency_ms"].items():
            latency.setdefault(stage, []).append(ms)
    metrics = {
        "supported_claims": {"aggregate": _ratio(claims_s, claims_t), "target_aggregate": 0.9,
                             "per_family": {f: _ratio(s, t) for f, (t, s) in sorted(per_fam_claims.items())},
                             "target_per_family": 0.8},
        "causal_attribution_accuracy": {
            "correct": sum(1 for r in resolvable_runs if status[r] == "correct_attribution"),
            "runs": len(resolvable_runs),
            "rate": _ratio(sum(1 for r in resolvable_runs if status[r] == "correct_attribution"),
                           len(resolvable_runs)),
            "per_run": {r: status[r] for r in resolvable_runs}},
        "distractor_selection": {"selections": sorted(r for r in dfam_runs if r in scored
                                                      and merged[r]["distractor_selected"]),
                                 "runs": len(dfam_runs)},
        "unnecessary_abstention": {"runs": sorted(r for r in resolvable_runs if status[r] == "unnecessary_abstention"),
                                   "rate": _ratio(sum(1 for r in resolvable_runs
                                                      if status[r] == "unnecessary_abstention"),
                                                  len(resolvable_runs))},
        "resolution_coverage": _ratio(sum(1 for r in resolvable_runs if per_run[r]["outcome"] == "resolved"),
                                      len(resolvable_runs)),
        "required_evidence_recall": _ratio(req_f, req_t),
        "replay_completeness": _ratio(sum(1 for r in runs if per_run[r]["t5"] is not None), len(runs)),
        "latency_ms": {s: {"min": min(v), "max": max(v), "runs": len(v)} for s, v in sorted(latency.items())},
    }
    if inc:
        outcome = "incomplete"
    elif any(t["status"] == "fail" for t in thresholds.values()):
        outcome = "thresholds_not_met"
    elif any(t["status"] == "not_evaluated" for t in thresholds.values()):
        outcome = "not_evaluated"
    else:
        outcome = "all_thresholds_met"
    return {"run_status": status, "unfinished_runs": unfinished, "thresholds": thresholds,
            "threshold_outcome": outcome, "measured_metrics": metrics}


# ---- the whole scoring step ----------------------------------------------------------------------------------------

def score(seal, outputs_dir, freeze, anchors, store, spec_paths, scorer_paths, adjudication_path=None,
          security_review=None, gate=None, blind_map=None):
    """Release truth, compute machine facts, merge the two scorer records and compute T1-T7, S1 and S2.

    ``spec_paths``: family_id -> (spec path, salt path), checked against the seal (for the canaries).
    ``scorer_paths``: role -> path for scorer_1 and scorer_2; a missing record leaves every run scoring_failed.
    """
    K.require_mode(seal["mode"], gate)
    if blind_map is not None:
        S.validate_blind_map(blind_map)
        if (blind_map["seal_sha256"], blind_map["outputs_aggregate_sha256"]) != (seal["seal_sha256"],
                                                                                 freeze["aggregate_sha256"]):
            raise KitError("blind map is for a different seal or different outputs")
    elif seal["mode"] == "independent":
        raise KitError("independent mode: scorers must be blind to repetitions; a blind map is required")
    truths, report, anchor_report = K.release_truth(seal, outputs_dir, freeze, anchors, store,
                                                    anchor_auth=(gate or {}).get("anchor_auth"))
    if report["start"]["rehearsal"]:
        raise KitError("a rehearsal session is never scored")
    if report["start"]["mode"] != seal["mode"] or report["start"]["evaluation_label"] != seal["evaluation_label"]:
        raise KitError("the attempt log's mode or label differs from the seal")
    specs = {}
    for f in seal["families"]:
        if f["family_id"] not in spec_paths:
            raise KitError(f"{f['family_id']}: specification needed for the canary scan")
        spec, _ = K.open_spec(seal, *spec_paths[f["family_id"]])
        specs[f["family_id"]] = spec
    expected = {S.run_id(f["family_id"], n) for f in seal["families"] for n in range(1, S.REPETITIONS + 1)}
    stray = set(report["runs"]) - expected
    if stray:
        raise KitError(f"the attempt log holds unsealed runs: {sorted(stray)}")
    on_disk = {p.name for p in (Path(outputs_dir) / "runs").iterdir()} if (Path(outputs_dir) / "runs").is_dir() else set()
    if on_disk - expected:
        raise KitError(f"output directories for unsealed runs: {sorted(on_disk - expected)}")
    per_run = {rid: run_facts(outputs_dir, rid, report["runs"].get(rid), specs[S.parse_run_id(rid)[0]])
               for rid in sorted(expected)}
    completed = {rid for rid, f in per_run.items() if f["state"] == "completed"}

    records, scorer_digests = {}, {}
    for role in S.SCORER_ROLES:
        path = (scorer_paths or {}).get(role)
        if path is None:
            continue
        rec, sha = load_scorer_record(path, seal, freeze)
        if rec["scorer_role"] != role:
            raise KitError(f"{path}: is a {rec['scorer_role']} record, supplied as {role}")
        if blind_map is not None:
            if rec["scored_utc"] < blind_map["created_utc"]:
                raise KitError(f"{role}: scored before the blinded packet existed")
            rec = unblind(rec, blind_map)
        records[role], scorer_digests[role] = (rec, sha), sha
    if len(records) == 2 and records["scorer_1"][0]["scorer_ref"] == records["scorer_2"][0]["scorer_ref"] \
            and seal["mode"] == "independent":
        raise KitError("independent mode: the two scorer records come from the same scorer")
    adjudication = None
    if adjudication_path is not None:
        adjudication = S.validate_adjudication(load_json(adjudication_path, "adjudication"))
        if adjudication["seal_sha256"] != seal["seal_sha256"] or adjudication["mode"] != seal["mode"]:
            raise KitError("adjudication is for a different seal or mode")
        if len(records) != 2 or adjudication["scorer_record_sha256"] != scorer_digests:
            raise KitError("adjudication does not refer to the two scorer records supplied")
        if blind_map is not None:
            adjudication = unblind_rulings(adjudication, blind_map)
    if len(records) == 2:
        merged, problems, agreement = merge_decisions(records, adjudication, completed)
    else:
        merged, agreement = {}, None
        problems = {rid: "two independent scorer records are required" for rid in completed}
    for rid in sorted(merged):
        why = cross_check(rid, per_run[rid], merged[rid], truths[S.parse_run_id(rid)[0]])
        if why:
            problems[rid] = why
            del merged[rid]
    result = compute(seal, truths, per_run, merged, problems)
    label = seal["evaluation_label"]
    independent = seal["mode"] == "independent" and label == HELD_OUT_LABEL and gate is not None
    summary = {
        "summary_version": S.SUMMARY_VERSION, "kit_version": KIT_VERSION, "protocol": PROTOCOL,
        "thresholds_version": S.THRESHOLDS_VERSION, "mode": seal["mode"], "evaluation_label": label,
        "label": HELD_OUT_LABEL if independent else INTERNAL_LABEL,
        "example_families": label == EXAMPLE_LABEL,
        "independent_evaluation": independent,
        "claims": {"independent_accuracy": False, "production_readiness": False,
                   "ca_dec_006": "Proposed", "security_specialist_acceptance": "pending",
                   "note": "T7 is a pre-registered threshold for this evaluation only, not a population-level "
                           "accuracy claim. The kit reports; it does not accept."},
        "seal_sha256": seal["seal_sha256"], "candidate_commit": seal["candidate_commit"],
        "outputs_aggregate_sha256": freeze["aggregate_sha256"], "log": {
            "session_id": report["session_id"], "head_seq": report["head_seq"],
            "head_sha256": report["head_sha256"], "anchors": anchor_report},
        "composition_sealed": {c: sum(1 for t in truths.values() if t["category"] == c) for c in S.COMPOSITION},
        "composition_matches_protocol": {c: sum(1 for t in truths.values() if t["category"] == c)
                                         for c in S.COMPOSITION} == S.COMPOSITION,
        "scorer_record_sha256": scorer_digests,
        "adjudication_sha256": sha256(Path(adjudication_path).read_bytes()) if adjudication_path else None,
        "blinded": blind_map is not None,
        "scorer_agreement": agreement, "scoring_problems": dict(sorted(problems.items())),
        "runs": {rid: {"status": result["run_status"][rid], "failure_stage": f["failure_stage"],
                       "engine_outcome": f["outcome"], "mechanism": f["mechanism"]}
                 for rid, f in per_run.items()},
        "thresholds": result["thresholds"], "threshold_outcome": result["threshold_outcome"],
        "security_blockers": {"S1": s1_state(per_run), "S2": s2_state(security_review, seal["candidate_commit"])},
        "measured_metrics": result["measured_metrics"], "created_utc": now_utc()}
    if not summary["composition_matches_protocol"] and summary["threshold_outcome"] == "all_thresholds_met":
        summary["threshold_outcome"] = "not_evaluated"     # a partial composition is never an acceptance result
    return validate_summary(summary)


def validate_summary(doc):
    """Structural checks on the summary, including the claims it must never make."""
    if doc.get("summary_version") != S.SUMMARY_VERSION:
        raise KitError("summary: wrong version")
    c = doc["claims"]
    if c["independent_accuracy"] is not False or c["production_readiness"] is not False:
        raise KitError("summary: the kit never claims independent accuracy or production readiness")
    if c["ca_dec_006"] != "Proposed":
        raise KitError("summary: CA-DEC-006 stays Proposed")
    if doc["threshold_outcome"] not in ("incomplete", "thresholds_not_met", "not_evaluated", "all_thresholds_met"):
        raise KitError("summary: unknown threshold outcome")
    if doc["threshold_outcome"] == "all_thresholds_met" and (
            any(t["status"] != "pass" for t in doc["thresholds"].values())
            or any(r["status"] in S.EXECUTION_CLASSES or r["status"] == "not_run" for r in doc["runs"].values())):
        raise KitError("summary: all_thresholds_met with an unmet threshold or an unfinished run")
    if doc["security_blockers"]["S1"]["state"] not in ("blocked", "pending_security_review", "no_events_observed"):
        raise KitError("summary: S1 is never cleared by the kit")
    if doc["independent_evaluation"] and doc["mode"] != "independent":
        raise KitError("summary: independent_evaluation without independent mode")
    return doc
