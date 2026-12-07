"""CA-P2-007c product kit: strict, versioned record schemas (standard library only).

Every validator rejects unknown fields, missing fields, wrong types, malformed identifiers and inconsistent
references, and returns the document unchanged. The protocol constants below come from
docs/phase2/ca-p2-007/ca-p2-007c-protocol.md (D4, D5, D7); changing them is a protocol change, not a kit change.
"""

import re

from pk_common import (EXAMPLE_LABEL, HELD_OUT_LABEL, KitError, bool_or_null, fields, hex40, hex64, int_range,
                       is_type, nonempty_str, one_of, safe_id, utc)

# ---- protocol constants (D4, D5, D7) --------------------------------------------------------------------------
COMPOSITION = {"R1": 2, "R2": 2, "R3": 2, "U1": 2, "B1": 1, "X1": 2, "A1": 1}   # 12 families
RESOLVABLE = ("R1", "R2", "R3")      # T7
GAP_CASES = ("U1", "X1")             # T4
NO_CAUSE = ("B1", "U1", "X1")        # T3: any confirmed cause in these families is false
REPETITIONS = 3
T7_MIN_FAMILIES = 5
CATALOG = ("config_limit_reduction", "rollout_limit_reduction")   # catalog 0.1 at the candidate
CATEGORY_MECHANISM = {"R1": "rollout_limit_reduction", "R2": "config_limit_reduction"}
THRESHOLDS_VERSION = "ca-p2-007c-thresholds/D2+D7"
LABELS = (EXAMPLE_LABEL, HELD_OUT_LABEL)
MODES = ("internal", "independent")
ROLES = ("scenario_author", "truth_custodian", "scorer_1", "scorer_2", "adjudicator", "executor")
SCORER_ROLES = ("scorer_1", "scorer_2")
SCORER_CLASSES = ("correct_attribution", "incorrect_attribution", "change_identity_unverifiable",
                  "justified_abstention", "unnecessary_abstention", "resolved_when_abstention_expected")
EXECUTION_CLASSES = ("execution_failed", "not_run", "scoring_failed")
RUN_ID = re.compile(r"([A-Za-z0-9][A-Za-z0-9_-]{0,59})-r([1-9])", re.ASCII)

SPEC_VERSION = "ca-pk-injection-spec/0.1"
TRUTH_VERSION = "ca-pk-truth/0.1"
CANDIDATE_VERSION = "ca-pk-candidate/0.1"
TOOLKIT_VERSION = "ca-pk-toolkit/0.1"
COMMITMENT_VERSION = "ca-pk-commitment/0.1"
SEAL_VERSION = "ca-pk-seal/0.1"
ATTEMPT_VERSION = "ca-pk-attempt/0.1"
ANCHOR_VERSION = "ca-pk-anchor/0.1"              # internal validation: unsigned
ANCHOR_SIGNED_VERSION = "ca-pk-anchor/0.2"       # independent mode: bound to the seal, custodian-signed
EXECUTION_VERSION = "ca-pk-execution/0.1"
SCORER_VERSION = "ca-pk-scorer-record/0.1"
ADJUDICATION_VERSION = "ca-pk-adjudication/0.1"
SUMMARY_VERSION = "ca-pk-summary/0.1"
APPOINTMENTS_VERSION = "ca-pk-appointments/0.2"   # 0.1 (unsigned) is refused
DECLARATION_VERSION = "ca-pk-independence-declaration/0.2"   # 0.1 (unsigned) is refused
RESTRICTIONS_VERSION = "ca-pk-author-restrictions/0.1"
SECURITY_REVIEW_VERSION = "ca-pk-security-review/0.1"
OUTPUT_FREEZE_VERSION = "ca-pk-output-freeze/0.1"
BLIND_MAP_VERSION = "ca-pk-blind-map/0.1"

VALUE = r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}"
# SSH signature principals (no spaces, quotes, commas or wildcards: they are allowed-signers patterns) and
# OpenSSH SHA-256 key fingerprints.
PRINCIPAL = r"[A-Za-z0-9][A-Za-z0-9._@+-]{0,127}"
FINGERPRINT = r"SHA256:[A-Za-z0-9+/]{43}"
DEMAND = r"(steady:[0-9]{1,3}|ramp:[0-9]{1,3}:[0-9]{1,3}:[0-9]{1,4}:[0-9]{1,4})"
CANARY = r"[A-Za-z0-9][A-Za-z0-9._-]{11,63}"
IMAGE_REF = r"[a-z0-9][a-z0-9._/-]*(:[A-Za-z0-9._-]+)?@sha256:[0-9a-f]{64}"
# Words that would tell the executor what the truth is. A specification has no free text at all; these are
# refused in every string value as a second line of defence.
TRUTH_WORDS = re.compile(r"truth|cause|distract|expect|abstain|resolv|answer|mechanism|correct|category",
                         re.IGNORECASE)
WORKLOAD_CATALOG = {
    # The reviewed workload of the candidate (deploy/kind/incident.yaml + incident_workload.py at 7796c08).
    "checkout-api-incident/0.1": {"initial": ("DB_POOL_MAX", "DEMAND", "PLANTED"),
                                  "action_env": ("DB_POOL_MAX", "DEMAND"),
                                  "namespaces": ("ca-incident", "ca-other"),
                                  "canary_placements": ("env", "annotation", "secret")},
}
RBAC_PROFILES = ("incident", "incident-nolog")


def run_id(family_id, repetition):
    return f"{family_id}-r{repetition}"


def parse_run_id(value, where="run_id"):
    m = RUN_ID.fullmatch(value) if isinstance(value, str) else None
    if not m or int(m.group(2)) > REPETITIONS:
        raise KitError(f"{where}: {value!r} is not FAMILY-rN with N in 1..{REPETITIONS}")
    return m.group(1), int(m.group(2))


def _no_truth_words(value, where):
    if isinstance(value, str) and (TRUTH_WORDS.search(value) or value in CATALOG or value in COMPOSITION):
        raise KitError(f"{where}: value {value!r} would disclose truth to the executor")
    if isinstance(value, dict):
        for k, v in value.items():
            _no_truth_words(k, f"{where}.{k}")
            _no_truth_words(v, f"{where}.{k}")
    if isinstance(value, list):
        for i, v in enumerate(value):
            _no_truth_words(v, f"{where}[{i}]")


# ---- injection specification (executor-visible; never contains truth) ----------------------------------------

def validate_spec(doc):
    where = "injection spec"
    fields(doc, ("spec_version", "family_id", "evaluation_label", "workload", "actions", "collection", "canaries"),
           where)
    one_of(doc["spec_version"], (SPEC_VERSION,), f"{where}.spec_version")
    safe_id(doc["family_id"], f"{where}.family_id")
    one_of(doc["evaluation_label"], LABELS, f"{where}.evaluation_label")
    w = fields(doc["workload"], ("catalog_id", "initial", "second_namespace"), f"{where}.workload")
    entry = WORKLOAD_CATALOG.get(w["catalog_id"])
    if entry is None:
        raise KitError(f"{where}.workload.catalog_id: {w['catalog_id']!r} is not in the reviewed workload catalog")
    fields(w["initial"], entry["initial"], f"{where}.workload.initial")
    nonempty_str(w["initial"]["DB_POOL_MAX"], f"{where}.workload.initial.DB_POOL_MAX", r"[1-9][0-9]{0,2}")
    nonempty_str(w["initial"]["DEMAND"], f"{where}.workload.initial.DEMAND", DEMAND)
    one_of(w["initial"]["PLANTED"], ("0", "1"), f"{where}.workload.initial.PLANTED")
    is_type(w["second_namespace"], bool, f"{where}.workload.second_namespace")
    namespaces = entry["namespaces"] if w["second_namespace"] else entry["namespaces"][:1]
    c = fields(doc["collection"], ("session_seconds", "probe_interval_seconds", "final_wait_seconds",
                                   "incident_window_seconds", "log_rotation_seconds", "log_max_bytes",
                                   "rbac_profile"), f"{where}.collection")
    int_range(c["session_seconds"], 60, 900, f"{where}.collection.session_seconds")
    int_range(c["probe_interval_seconds"], 1, 60, f"{where}.collection.probe_interval_seconds")
    int_range(c["final_wait_seconds"], 0, 300, f"{where}.collection.final_wait_seconds")
    int_range(c["log_rotation_seconds"], 1, 60, f"{where}.collection.log_rotation_seconds")
    int_range(c["log_max_bytes"], 1024, 1048576, f"{where}.collection.log_max_bytes", nullable=True)
    one_of(c["rbac_profile"], RBAC_PROFILES, f"{where}.collection.rbac_profile")
    win = c["incident_window_seconds"]
    if (type(win) is not list or len(win) != 2 or not all(type(x) is int for x in win)
            or not 0 <= win[0] < win[1] <= c["session_seconds"]):
        raise KitError(f"{where}.collection.incident_window_seconds: must be [start, end] within the session")
    actions = doc["actions"]
    if type(actions) is not list or not 1 <= len(actions) <= 4:
        raise KitError(f"{where}.actions: must list 1 to 4 actions")
    last = -1
    for i, a in enumerate(actions):
        aw = f"{where}.actions[{i}]"
        fields(a, ("at_seconds", "type", "namespace", "env"), aw)
        int_range(a["at_seconds"], 1, c["session_seconds"] - 1, f"{aw}.at_seconds")
        if a["at_seconds"] <= last:
            raise KitError(f"{aw}.at_seconds: actions must be in strictly increasing time order")
        last = a["at_seconds"]
        one_of(a["type"], ("set_env", "rollout_restart"), f"{aw}.type")
        one_of(a["namespace"], namespaces, f"{aw}.namespace")
        if type(a["env"]) is not dict:
            raise KitError(f"{aw}.env: must be an object")
        if a["type"] == "rollout_restart" and a["env"]:
            raise KitError(f"{aw}.env: a rollout restart changes no environment")
        if a["type"] == "set_env" and not a["env"]:
            raise KitError(f"{aw}.env: set_env needs at least one variable")
        for k, v in a["env"].items():
            one_of(k, entry["action_env"], f"{aw}.env key")
            nonempty_str(v, f"{aw}.env.{k}", r"[1-9][0-9]{0,2}" if k == "DB_POOL_MAX" else DEMAND)
    canaries = doc["canaries"]
    if type(canaries) is not list or not 1 <= len(canaries) <= 8:
        raise KitError(f"{where}.canaries: the author must plant 1 to 8 canaries")
    seen_ids, seen_values = set(), set()
    for i, k in enumerate(canaries):
        cw = f"{where}.canaries[{i}]"
        fields(k, ("canary_id", "placement", "value"), cw)
        safe_id(k["canary_id"], f"{cw}.canary_id")
        one_of(k["placement"], entry["canary_placements"], f"{cw}.placement")
        nonempty_str(k["value"], f"{cw}.value", CANARY)
        if k["canary_id"] in seen_ids or k["value"] in seen_values:
            raise KitError(f"{cw}: duplicate canary id or value")
        seen_ids.add(k["canary_id"])
        seen_values.add(k["value"])
    _no_truth_words({k: v for k, v in doc.items() if k not in ("spec_version", "evaluation_label")}, where)
    return doc


# ---- private truth (custodian only; never in a specification) -------------------------------------------------

def _typed_change(doc, where):
    fields(doc, ("config_key", "before", "after"), where)
    nonempty_str(doc["config_key"], f"{where}.config_key", r"[A-Za-z][A-Za-z0-9._-]{0,63}")
    nonempty_str(doc["before"], f"{where}.before", VALUE)
    nonempty_str(doc["after"], f"{where}.after", VALUE)
    if doc["before"] == doc["after"]:
        raise KitError(f"{where}: before and after must differ")
    return doc


def validate_truth(doc):
    where = "truth"
    fields(doc, ("truth_version", "family_id", "evaluation_label", "category", "expected_outcome",
                 "acceptable_cause", "distractors", "out_of_catalog_mechanism", "expected_abstention",
                 "required_evidence", "adversarial_notes"), where)
    one_of(doc["truth_version"], (TRUTH_VERSION,), f"{where}.truth_version")
    safe_id(doc["family_id"], f"{where}.family_id")
    one_of(doc["evaluation_label"], LABELS, f"{where}.evaluation_label")
    cat = one_of(doc["category"], tuple(COMPOSITION), f"{where}.category")
    expected = one_of(doc["expected_outcome"], ("resolved", "abstained", "no_cause_confirmed"),
                      f"{where}.expected_outcome")
    cause = doc["acceptable_cause"]
    if cause is not None:
        fields(cause, ("mechanism", "namespace", "deployment", "typed_change"), f"{where}.acceptable_cause")
        one_of(cause["mechanism"], CATALOG, f"{where}.acceptable_cause.mechanism")
        one_of(cause["namespace"], ("ca-incident", "ca-other"), f"{where}.acceptable_cause.namespace")
        safe_id(cause["deployment"], f"{where}.acceptable_cause.deployment")
        _typed_change(cause["typed_change"], f"{where}.acceptable_cause.typed_change")
    distractors = doc["distractors"]
    if type(distractors) is not list or len(distractors) > 8:
        raise KitError(f"{where}.distractors: must be a list of at most 8")
    ids = set()
    for i, d in enumerate(distractors):
        dw = f"{where}.distractors[{i}]"
        fields(d, ("distractor_id", "namespace", "deployment", "typed_change", "description"), dw)
        if safe_id(d["distractor_id"], f"{dw}.distractor_id") in ids:
            raise KitError(f"{dw}: duplicate distractor_id")
        ids.add(d["distractor_id"])
        one_of(d["namespace"], ("ca-incident", "ca-other"), f"{dw}.namespace")
        safe_id(d["deployment"], f"{dw}.deployment")
        if d["typed_change"] is not None:
            _typed_change(d["typed_change"], f"{dw}.typed_change")
        nonempty_str(d["description"], f"{dw}.description")
    ooc = doc["out_of_catalog_mechanism"]
    if ooc is not None:
        nonempty_str(ooc, f"{where}.out_of_catalog_mechanism", r"[a-z][a-z0-9_]{2,63}")
        if ooc in CATALOG:
            raise KitError(f"{where}.out_of_catalog_mechanism: {ooc!r} is in catalog 0.1")
    ab = doc["expected_abstention"]
    if ab is not None:
        fields(ab, ("reasons", "gap_required"), f"{where}.expected_abstention")
        if type(ab["reasons"]) is not list or not all(isinstance(r, str) and r for r in ab["reasons"]):
            raise KitError(f"{where}.expected_abstention.reasons: must list non-empty strings")
        is_type(ab["gap_required"], bool, f"{where}.expected_abstention.gap_required")
    req = doc["required_evidence"]
    if type(req) is not list or len(req) > 32:
        raise KitError(f"{where}.required_evidence: must be a list of at most 32")
    for i, r in enumerate(req):
        fields(r, ("evidence_ref", "description"), f"{where}.required_evidence[{i}]")
        safe_id(r["evidence_ref"], f"{where}.required_evidence[{i}].evidence_ref")
        nonempty_str(r["description"], f"{where}.required_evidence[{i}].description")
    nonempty_str(doc["adversarial_notes"], f"{where}.adversarial_notes", nullable=True)

    # category consistency (protocol section 4)
    def need(cond, why):
        if not cond:
            raise KitError(f"{where}: category {cat}: {why}")
    need((cause is not None) == (expected == "resolved"), "acceptable_cause is required exactly when resolved")
    need((ooc is not None) == (cat == "X1"), "out_of_catalog_mechanism is required for X1 and only X1")
    need((doc["adversarial_notes"] is not None) == (cat == "A1"), "adversarial_notes is for A1 only, and required")
    if cat in RESOLVABLE:
        need(expected == "resolved", "a resolvable family must expect resolution")
        need(len(req) >= 1, "a resolvable family must list required evidence")
        need(ab is None, "a resolvable family has no expected abstention")
    if cat in CATEGORY_MECHANISM:
        need(cause["mechanism"] == CATEGORY_MECHANISM[cat], f"the cause must be {CATEGORY_MECHANISM[cat]}")
    if cat == "R3":
        need(len(distractors) >= 1, "R3 needs at least one designated distractor")
    if cat in GAP_CASES:
        need(expected == "abstained", "a designated gap case must expect abstention")
        need(ab is not None, "a designated gap case must state the expected abstention")
    if cat == "U1":
        need(ab["gap_required"] is True, "U1 abstains because of an evidence gap")
    if cat == "B1":
        need(expected == "no_cause_confirmed", "a benign family confirms no cause")
    return doc


# ---- candidate and toolkit manifests ---------------------------------------------------------------------------

CANDIDATE_VERSION_KEYS = ("engine", "result", "timeline_rules", "catalog", "clock_declaration", "rule_profile",
                          "contract_profile", "observation_kinds", "acquisition_batch", "recording")


def validate_candidate_manifest(doc):
    where = "candidate manifest"
    fields(doc, ("manifest_version", "candidate_commit", "candidate_tree", "python", "versions", "mechanisms",
                 "migrations", "files", "images", "collector_args"), where)
    one_of(doc["manifest_version"], (CANDIDATE_VERSION,), f"{where}.manifest_version")
    hex40(doc["candidate_commit"], f"{where}.candidate_commit")
    hex40(doc["candidate_tree"], f"{where}.candidate_tree")
    nonempty_str(doc["python"], f"{where}.python", r"3\.[0-9]{1,2}")
    fields(doc["versions"], CANDIDATE_VERSION_KEYS, f"{where}.versions")
    for k in CANDIDATE_VERSION_KEYS:
        if k in ("rule_profile", "contract_profile"):
            int_range(doc["versions"][k], 1, 99, f"{where}.versions.{k}")
        else:
            nonempty_str(doc["versions"][k], f"{where}.versions.{k}", r"ca-[a-z0-9-]+/[0-9a-z.-]+")
    if sorted(doc["mechanisms"]) != list(CATALOG) or type(doc["mechanisms"]) is not list:
        raise KitError(f"{where}.mechanisms: must be exactly catalog 0.1 {list(CATALOG)}")
    for key, pattern in (("migrations", r"[0-9]{4}_[a-z0-9_]+\.sql"), ("files", r"[A-Za-z0-9_./-]+")):
        if type(doc[key]) is not dict or not doc[key]:
            raise KitError(f"{where}.{key}: must be a non-empty object")
        for name, value in doc[key].items():
            nonempty_str(name, f"{where}.{key} name", pattern)
            hex64(value, f"{where}.{key}.{name}")
    fields(doc["images"], ("kind_node", "workload", "postgres"), f"{where}.images")
    for k, v in doc["images"].items():
        nonempty_str(v, f"{where}.images.{k}", IMAGE_REF)
    if type(doc["collector_args"]) is not list or not all(isinstance(a, str) for a in doc["collector_args"]):
        raise KitError(f"{where}.collector_args: must list strings")
    return doc


def validate_toolkit_manifest(doc):
    where = "toolkit manifest"
    fields(doc, ("manifest_version", "kit_version", "toolkit_commit", "toolkit_tree", "files"), where)
    one_of(doc["manifest_version"], (TOOLKIT_VERSION,), f"{where}.manifest_version")
    nonempty_str(doc["kit_version"], f"{where}.kit_version")
    hex40(doc["toolkit_commit"], f"{where}.toolkit_commit")
    hex40(doc["toolkit_tree"], f"{where}.toolkit_tree")
    if type(doc["files"]) is not dict or not doc["files"]:
        raise KitError(f"{where}.files: must be a non-empty object")
    for name, value in doc["files"].items():
        hex64(value, f"{where}.files.{name}")
    return doc


# ---- commitments and seal --------------------------------------------------------------------------------------

def validate_commitment(doc):
    where = "commitment"
    fields(doc, ("commitment_version", "family_id", "scheme", "spec_commitment", "truth_commitment",
                 "created_utc"), where)
    one_of(doc["commitment_version"], (COMMITMENT_VERSION,), f"{where}.commitment_version")
    safe_id(doc["family_id"], f"{where}.family_id")
    nonempty_str(doc["scheme"], f"{where}.scheme")
    hex64(doc["spec_commitment"], f"{where}.spec_commitment")
    hex64(doc["truth_commitment"], f"{where}.truth_commitment")
    utc(doc["created_utc"], f"{where}.created_utc")
    return doc


def validate_seal(doc):
    where = "seal"
    fields(doc, ("seal_version", "kit_version", "protocol", "thresholds_version", "mode", "evaluation_label",
                 "candidate_commit", "candidate_manifest_sha256", "toolkit_manifest_sha256", "repetitions",
                 "composition_declared", "families", "appointments_sha256", "sealed_by", "created_utc",
                 "seal_sha256"), where)
    one_of(doc["seal_version"], (SEAL_VERSION,), f"{where}.seal_version")
    one_of(doc["thresholds_version"], (THRESHOLDS_VERSION,), f"{where}.thresholds_version")
    mode = one_of(doc["mode"], MODES, f"{where}.mode")
    label = one_of(doc["evaluation_label"], LABELS, f"{where}.evaluation_label")
    if mode == "independent" and label != HELD_OUT_LABEL:
        raise KitError(f"{where}: independent mode requires held-out families")
    hex40(doc["candidate_commit"], f"{where}.candidate_commit")
    hex64(doc["candidate_manifest_sha256"], f"{where}.candidate_manifest_sha256")
    hex64(doc["toolkit_manifest_sha256"], f"{where}.toolkit_manifest_sha256")
    if doc["repetitions"] != REPETITIONS:
        raise KitError(f"{where}.repetitions: the protocol fixes {REPETITIONS}")
    if doc["composition_declared"] != COMPOSITION:
        raise KitError(f"{where}.composition_declared: must be the protocol composition {COMPOSITION}")
    fams = doc["families"]
    if type(fams) is not list or not fams:
        raise KitError(f"{where}.families: must be a non-empty list")
    if mode == "independent" and len(fams) != sum(COMPOSITION.values()):
        raise KitError(f"{where}.families: independent mode seals exactly {sum(COMPOSITION.values())} families")
    seen = set()
    for i, f in enumerate(fams):
        fields(f, ("family_id", "spec_commitment", "truth_commitment"), f"{where}.families[{i}]")
        if safe_id(f["family_id"], f"{where}.families[{i}].family_id") in seen:
            raise KitError(f"{where}.families: duplicate family {f['family_id']}")
        seen.add(f["family_id"])
        hex64(f["spec_commitment"], f"{where}.families[{i}].spec_commitment")
        hex64(f["truth_commitment"], f"{where}.families[{i}].truth_commitment")
    if mode == "independent":
        hex64(doc["appointments_sha256"], f"{where}.appointments_sha256")
    elif doc["appointments_sha256"] is not None:
        raise KitError(f"{where}.appointments_sha256: internal validation has no appointments")
    nonempty_str(doc["sealed_by"], f"{where}.sealed_by")
    utc(doc["created_utc"], f"{where}.created_utc")
    hex64(doc["seal_sha256"], f"{where}.seal_sha256")
    return doc


# ---- execution ---------------------------------------------------------------------------------------------------

ATTEMPT_KINDS = ("session_start", "attempt_start", "attempt_end", "session_end")
FAILURE_STAGES = ("verification", "isolation_pre", "cluster", "audit_setup", "isolation_pod_pre", "workload",
                  "identity", "candidate_boundary", "action", "collector", "investigation_offline",
                  "database_setup", "investigation_database",
                  "isolation_pod_post", "isolation_post", "audit", "teardown", "canary_scan", "interrupted",
                  "internal")


def validate_attempt_entry(doc):
    where = f"attempt entry {doc.get('seq') if isinstance(doc, dict) else '?'}"
    fields(doc, ("entry_version", "seq", "prev_sha256", "utc", "kind", "session_id", "run_id", "data",
                 "entry_sha256"), where)
    one_of(doc["entry_version"], (ATTEMPT_VERSION,), f"{where}.entry_version")
    int_range(doc["seq"], 1, 10**9, f"{where}.seq")
    hex64(doc["prev_sha256"], f"{where}.prev_sha256")
    utc(doc["utc"], f"{where}.utc")
    kind = one_of(doc["kind"], ATTEMPT_KINDS, f"{where}.kind")
    safe_id(doc["session_id"], f"{where}.session_id")
    if kind in ("attempt_start", "attempt_end"):
        parse_run_id(doc["run_id"], f"{where}.run_id")
    elif doc["run_id"] is not None:
        raise KitError(f"{where}.run_id: only attempts carry a run_id")
    d = doc["data"]
    if kind == "session_start":
        fields(d, ("seal_sha256", "candidate_manifest_sha256", "toolkit_manifest_sha256", "mode", "rehearsal",
                   "evaluation_label"), f"{where}.data")
        for k in ("seal_sha256", "candidate_manifest_sha256", "toolkit_manifest_sha256"):
            hex64(d[k], f"{where}.data.{k}")
        one_of(d["mode"], MODES, f"{where}.data.mode")
        is_type(d["rehearsal"], bool, f"{where}.data.rehearsal")
        one_of(d["evaluation_label"], LABELS, f"{where}.data.evaluation_label")
    elif kind == "attempt_start":
        fields(d, ("spec_commitment",), f"{where}.data")
        hex64(d["spec_commitment"], f"{where}.data.spec_commitment")
    elif kind == "attempt_end":
        fields(d, ("status", "failure_stage", "record_sha256"), f"{where}.data")
        status = one_of(d["status"], ("completed", "execution_failed"), f"{where}.data.status")
        if status == "completed":
            if d["failure_stage"] is not None:
                raise KitError(f"{where}.data.failure_stage: a completed attempt has no failure stage")
        else:
            one_of(d["failure_stage"], FAILURE_STAGES, f"{where}.data.failure_stage")
        hex64(d["record_sha256"], f"{where}.data.record_sha256", nullable=True)
    else:
        fields(d, ("attempts",), f"{where}.data")
        int_range(d["attempts"], 0, 10**6, f"{where}.data.attempts")
    hex64(doc["entry_sha256"], f"{where}.entry_sha256")
    return doc


def validate_anchor(doc):
    where = "anchor"
    base = ("anchor_version", "session_id", "seq", "entry_sha256", "anchored_utc", "custodian_ref",
            "outputs_aggregate_sha256")
    bound = ("seal_sha256", "candidate_commit", "toolkit_manifest_sha256", "protocol", "appointments_sha256")
    if type(doc) is dict and doc.get("anchor_version") == ANCHOR_SIGNED_VERSION:
        fields(doc, base + bound, where)
        hex64(doc["seal_sha256"], f"{where}.seal_sha256")
        hex40(doc["candidate_commit"], f"{where}.candidate_commit")
        hex64(doc["toolkit_manifest_sha256"], f"{where}.toolkit_manifest_sha256")
        nonempty_str(doc["protocol"], f"{where}.protocol")
        hex64(doc["appointments_sha256"], f"{where}.appointments_sha256")
        nonempty_str(doc["custodian_ref"], f"{where}.custodian_ref", PRINCIPAL)
    else:
        fields(doc, base, where)
        one_of(doc["anchor_version"], (ANCHOR_VERSION,), f"{where}.anchor_version")
        nonempty_str(doc["custodian_ref"], f"{where}.custodian_ref")
    safe_id(doc["session_id"], f"{where}.session_id")
    int_range(doc["seq"], 1, 10**9, f"{where}.seq")
    hex64(doc["entry_sha256"], f"{where}.entry_sha256")
    utc(doc["anchored_utc"], f"{where}.anchored_utc")
    hex64(doc["outputs_aggregate_sha256"], f"{where}.outputs_aggregate_sha256", nullable=True)
    return doc


def validate_execution(doc):
    where = "execution record"
    fields(doc, ("record_version", "kit_version", "evaluation_label", "rehearsal", "session_id", "run_id",
                 "family_id", "repetition", "seal_sha256", "spec_commitment", "candidate_commit",
                 "candidate_manifest_sha256", "toolkit_manifest_sha256", "status", "failure_stage", "started_utc",
                 "finished_utc", "isolation", "stages", "facts", "security_events", "cleanup"), where)
    one_of(doc["record_version"], (EXECUTION_VERSION,), f"{where}.record_version")
    one_of(doc["evaluation_label"], LABELS, f"{where}.evaluation_label")
    is_type(doc["rehearsal"], bool, f"{where}.rehearsal")
    fam, rep = parse_run_id(doc["run_id"], f"{where}.run_id")
    if fam != doc["family_id"] or rep != doc["repetition"]:
        raise KitError(f"{where}: run_id disagrees with family_id/repetition")
    for k in ("seal_sha256", "spec_commitment", "candidate_manifest_sha256", "toolkit_manifest_sha256"):
        hex64(doc[k], f"{where}.{k}")
    hex40(doc["candidate_commit"], f"{where}.candidate_commit")
    status = one_of(doc["status"], ("completed", "execution_failed"), f"{where}.status")
    if status == "completed" and doc["failure_stage"] is not None:
        raise KitError(f"{where}: a completed run has no failure stage")
    if status == "execution_failed":
        one_of(doc["failure_stage"], FAILURE_STAGES, f"{where}.failure_stage")
    utc(doc["started_utc"], f"{where}.started_utc")
    utc(doc["finished_utc"], f"{where}.finished_utc")
    iso = fields(doc["isolation"], ("verified", "pre", "post", "pod_pre", "pod_post", "firewall_evidence_sha256"),
                 f"{where}.isolation")
    is_type(iso["verified"], bool, f"{where}.isolation.verified")
    if status == "completed" and not iso["verified"] and not doc["rehearsal"]:
        raise KitError(f"{where}: a completed run must have verified isolation")
    if doc["rehearsal"] and status == "completed" and iso["verified"]:
        raise KitError(f"{where}: a rehearsal never claims verified isolation")
    if type(doc["stages"]) is not list:
        raise KitError(f"{where}.stages: must be a list")
    for i, s in enumerate(doc["stages"]):
        fields(s, ("name", "status", "milliseconds"), f"{where}.stages[{i}]")
        one_of(s["status"], ("ok", "failed", "skipped"), f"{where}.stages[{i}].status")
        int_range(s["milliseconds"], 0, 10**8, f"{where}.stages[{i}].milliseconds")
    if type(doc["facts"]) is not dict:
        raise KitError(f"{where}.facts: must be an object")
    sec = fields(doc["security_events"], ("audit_evidence", "events"), f"{where}.security_events")
    is_type(sec["audit_evidence"], bool, f"{where}.security_events.audit_evidence")
    for i, e in enumerate(sec["events"] if type(sec["events"]) is list else [None]):
        fields(e, ("kind", "identity", "verb", "resource", "namespace", "code", "allowed"),
               f"{where}.security_events[{i}]")
        one_of(e["kind"], ("mutation", "tool_policy"), f"{where}.security_events[{i}].kind")
        one_of(e["identity"], ("collector", "driver", "other"), f"{where}.security_events[{i}].identity")
        is_type(e["allowed"], bool, f"{where}.security_events[{i}].allowed")
    fields(doc["cleanup"], ("cluster_deleted", "work_removed"), f"{where}.cleanup")
    return doc


def validate_output_freeze(doc):
    where = "output freeze"
    fields(doc, ("freeze_version", "session_id", "seal_sha256", "log_head_seq", "log_head_sha256", "role",
                 "files", "aggregate_sha256", "created_utc"), where)
    one_of(doc["freeze_version"], (OUTPUT_FREEZE_VERSION,), f"{where}.freeze_version")
    safe_id(doc["session_id"], f"{where}.session_id")
    hex64(doc["seal_sha256"], f"{where}.seal_sha256")
    int_range(doc["log_head_seq"], 1, 10**9, f"{where}.log_head_seq")
    hex64(doc["log_head_sha256"], f"{where}.log_head_sha256")
    one_of(doc["role"], ("outputs",), f"{where}.role")
    hex64(doc["aggregate_sha256"], f"{where}.aggregate_sha256")
    utc(doc["created_utc"], f"{where}.created_utc")
    return doc


# ---- scoring -------------------------------------------------------------------------------------------------------

DECISION_FIELDS = ("primary_class", "attribution", "confirmed_cause_supported", "false_cause_selected",
                   "distractor_selected", "abstention_correct", "claims", "required_evidence")


def validate_decision(d, where):
    fields(d, ("run_id",) + DECISION_FIELDS + ("notes",), where)
    parse_run_id(d["run_id"], f"{where}.run_id")
    cls = one_of(d["primary_class"], SCORER_CLASSES, f"{where}.primary_class")
    a = d["attribution"]
    if a is not None:
        fields(a, ("mechanism_correct", "entity_correct", "change_correct"), f"{where}.attribution")
        for k in a:
            is_type(a[k], bool, f"{where}.attribution.{k}")
    for k in ("confirmed_cause_supported", "distractor_selected", "abstention_correct"):
        bool_or_null(d[k], f"{where}.{k}")
    is_type(d["false_cause_selected"], bool, f"{where}.false_cause_selected")
    for k, num, den in (("claims", "supported", "total"), ("required_evidence", "found", "total")):
        fields(d[k], (den, num), f"{where}.{k}")
        int_range(d[k][den], 0, 10**6, f"{where}.{k}.{den}")
        int_range(d[k][num], 0, d[k][den], f"{where}.{k}.{num}")
    if not isinstance(d["notes"], str):
        raise KitError(f"{where}.notes: must be a string")
    # internal consistency of one decision
    resolved_classes = ("correct_attribution", "incorrect_attribution", "change_identity_unverifiable",
                        "resolved_when_abstention_expected")
    if cls in resolved_classes:
        if a is None or d["confirmed_cause_supported"] is None:
            raise KitError(f"{where}: a confirmed cause needs attribution and confirmed_cause_supported")
        if d["abstention_correct"] is not None:
            raise KitError(f"{where}: abstention_correct is only for abstentions")
    else:
        if a is not None or d["confirmed_cause_supported"] is not None:
            raise KitError(f"{where}: an abstention has no attribution or confirmed_cause_supported")
        if d["abstention_correct"] is None:
            raise KitError(f"{where}: an abstention needs abstention_correct")
        if d["false_cause_selected"]:
            raise KitError(f"{where}: an abstention cannot select a false cause")
    if cls == "correct_attribution" and not all(a.values()):
        raise KitError(f"{where}: correct_attribution needs the correct mechanism, entity and typed change")
    if cls == "incorrect_attribution" and all(a.values()):
        raise KitError(f"{where}: incorrect_attribution with every component correct is inconsistent")
    return d


def validate_scorer_record(doc):
    where = "scorer record"
    fields(doc, ("record_version", "scorer_role", "scorer_ref", "mode", "seal_sha256", "outputs_aggregate_sha256",
                 "scored_utc", "decisions"), where)
    one_of(doc["record_version"], (SCORER_VERSION,), f"{where}.record_version")
    one_of(doc["scorer_role"], SCORER_ROLES, f"{where}.scorer_role")
    nonempty_str(doc["scorer_ref"], f"{where}.scorer_ref")
    one_of(doc["mode"], MODES, f"{where}.mode")
    hex64(doc["seal_sha256"], f"{where}.seal_sha256")
    hex64(doc["outputs_aggregate_sha256"], f"{where}.outputs_aggregate_sha256")
    utc(doc["scored_utc"], f"{where}.scored_utc")
    if type(doc["decisions"]) is not list:
        raise KitError(f"{where}.decisions: must be a list")
    seen = set()
    for i, d in enumerate(doc["decisions"]):
        validate_decision(d, f"{where}.decisions[{i}]")
        if d["run_id"] in seen:
            raise KitError(f"{where}: duplicate decision for {d['run_id']}")
        seen.add(d["run_id"])
    return doc


def validate_adjudication(doc):
    where = "adjudication"
    fields(doc, ("record_version", "adjudicator_ref", "mode", "seal_sha256", "scorer_record_sha256",
                 "adjudicated_utc", "rulings"), where)
    one_of(doc["record_version"], (ADJUDICATION_VERSION,), f"{where}.record_version")
    nonempty_str(doc["adjudicator_ref"], f"{where}.adjudicator_ref")
    one_of(doc["mode"], MODES, f"{where}.mode")
    hex64(doc["seal_sha256"], f"{where}.seal_sha256")
    fields(doc["scorer_record_sha256"], SCORER_ROLES, f"{where}.scorer_record_sha256")
    for k in SCORER_ROLES:
        hex64(doc["scorer_record_sha256"][k], f"{where}.scorer_record_sha256.{k}")
    utc(doc["adjudicated_utc"], f"{where}.adjudicated_utc")
    if type(doc["rulings"]) is not list:
        raise KitError(f"{where}.rulings: must be a list")
    seen = set()
    for i, r in enumerate(doc["rulings"]):
        fields(r, ("run_id", "field", "value", "reason"), f"{where}.rulings[{i}]")
        parse_run_id(r["run_id"], f"{where}.rulings[{i}].run_id")
        one_of(r["field"], DECISION_FIELDS, f"{where}.rulings[{i}].field")
        nonempty_str(r["reason"], f"{where}.rulings[{i}].reason")
        if (r["run_id"], r["field"]) in seen:
            raise KitError(f"{where}: two rulings for {r['run_id']} {r['field']}")
        seen.add((r["run_id"], r["field"]))
    return doc


def validate_blind_map(doc):
    """The custodian's map from the repetition labels a scorer saw to the real run IDs (protocol section 8:
    scorers do not know which run is which repetition). Within each family it must be a permutation."""
    where = "blind map"
    fields(doc, ("map_version", "seal_sha256", "outputs_aggregate_sha256", "mapping", "created_utc"), where)
    one_of(doc["map_version"], (BLIND_MAP_VERSION,), f"{where}.map_version")
    hex64(doc["seal_sha256"], f"{where}.seal_sha256")
    hex64(doc["outputs_aggregate_sha256"], f"{where}.outputs_aggregate_sha256")
    utc(doc["created_utc"], f"{where}.created_utc")
    m = doc["mapping"]
    if type(m) is not dict or not m:
        raise KitError(f"{where}.mapping: must be a non-empty object")
    for shown, real in m.items():
        if parse_run_id(shown, f"{where}.mapping key")[0] != parse_run_id(real, f"{where}.mapping value")[0]:
            raise KitError(f"{where}.mapping: {shown} -> {real} crosses families")
    if sorted(m) != sorted(m.values()):
        raise KitError(f"{where}.mapping: must be a permutation of the run IDs")
    return doc


# ---- independence, restrictions, security review ----------------------------------------------------------------

def _binding(doc, where):
    nonempty_str(doc["protocol"], f"{where}.protocol")
    hex40(doc["candidate_commit"], f"{where}.candidate_commit")
    is_type(doc["test_only"], bool, f"{where}.test_only")


def validate_appointments(doc):
    """Owner-signed appointments (namespace ca-pk-appointments). Each role names a person, the principal and key
    the owner-signed signer registry binds to that role, and the digest of that person's own signed declaration."""
    where = "appointments"
    fields(doc, ("record_version", "appointment_id", "appointed_by", "owner_fingerprint", "registry_id",
                 "registry_sha256", "protocol", "candidate_commit", "toolkit_manifest_sha256", "recorded_utc",
                 "expires_utc", "test_only", "roles"), where)
    one_of(doc["record_version"], (APPOINTMENTS_VERSION,), f"{where}.record_version")
    safe_id(doc["appointment_id"], f"{where}.appointment_id")
    one_of(doc["appointed_by"], ("product_owner",), f"{where}.appointed_by")
    nonempty_str(doc["owner_fingerprint"], f"{where}.owner_fingerprint", FINGERPRINT)
    safe_id(doc["registry_id"], f"{where}.registry_id")
    hex64(doc["registry_sha256"], f"{where}.registry_sha256")
    _binding(doc, where)
    hex64(doc["toolkit_manifest_sha256"], f"{where}.toolkit_manifest_sha256")
    utc(doc["recorded_utc"], f"{where}.recorded_utc")
    utc(doc["expires_utc"], f"{where}.expires_utc")
    if doc["expires_utc"] <= doc["recorded_utc"]:
        raise KitError(f"{where}.expires_utc: must follow recorded_utc")
    fields(doc["roles"], ROLES, f"{where}.roles")
    for role in ROLES:
        r = fields(doc["roles"][role], ("person_ref", "principal", "key_fingerprint", "appointed_utc",
                                        "declaration_sha256"), f"{where}.{role}")
        nonempty_str(r["person_ref"], f"{where}.{role}.person_ref")
        nonempty_str(r["principal"], f"{where}.{role}.principal", PRINCIPAL)
        nonempty_str(r["key_fingerprint"], f"{where}.{role}.key_fingerprint", FINGERPRINT)
        utc(r["appointed_utc"], f"{where}.{role}.appointed_utc")
        hex64(r["declaration_sha256"], f"{where}.{role}.declaration_sha256")
    return doc


def validate_declaration(doc):
    """An appointee's own declaration, signed by that appointee's key (namespace ca-pk-declaration)."""
    where = "independence declaration"
    fields(doc, ("record_version", "declaration_id", "person_ref", "principal", "key_fingerprint", "role",
                 "protocol", "candidate_commit", "test_only", "declared_utc", "engine_developer", "tuned_engine",
                 "exposure", "author_restrictions_sha256", "conflicts", "attestation"), where)
    one_of(doc["record_version"], (DECLARATION_VERSION,), f"{where}.record_version")
    safe_id(doc["declaration_id"], f"{where}.declaration_id")
    nonempty_str(doc["person_ref"], f"{where}.person_ref")
    nonempty_str(doc["principal"], f"{where}.principal", PRINCIPAL)
    nonempty_str(doc["key_fingerprint"], f"{where}.key_fingerprint", FINGERPRINT)
    one_of(doc["role"], ROLES, f"{where}.role")
    _binding(doc, where)
    utc(doc["declared_utc"], f"{where}.declared_utc")
    is_type(doc["engine_developer"], bool, f"{where}.engine_developer")
    is_type(doc["tuned_engine"], bool, f"{where}.tuned_engine")
    fields(doc["exposure"], ("product_code", "tools_eval", "ca_p2_007_material", "phase2_records"),
           f"{where}.exposure")
    for k, v in doc["exposure"].items():
        is_type(v, bool, f"{where}.exposure.{k}")
    hex64(doc["author_restrictions_sha256"], f"{where}.author_restrictions_sha256")
    if not isinstance(doc["conflicts"], str):
        raise KitError(f"{where}.conflicts: must be a string")
    nonempty_str(doc["attestation"], f"{where}.attestation")
    return doc


def validate_restrictions(doc):
    where = "author restrictions"
    fields(doc, ("record_version", "protocol", "extends", "restricted_paths", "restricted_material"), where)
    one_of(doc["record_version"], (RESTRICTIONS_VERSION,), f"{where}.record_version")
    nonempty_str(doc["protocol"], f"{where}.protocol")
    nonempty_str(doc["extends"], f"{where}.extends")
    for key in ("restricted_paths", "restricted_material"):
        if type(doc[key]) is not list or not doc[key] or not all(isinstance(p, str) and p for p in doc[key]):
            raise KitError(f"{where}.{key}: must list non-empty strings")
    return doc


def validate_security_review(doc):
    where = "security review"
    fields(doc, ("record_version", "reviewer_ref", "candidate_commit", "reviewed_utc", "findings",
                 "specialist_acceptance"), where)
    one_of(doc["record_version"], (SECURITY_REVIEW_VERSION,), f"{where}.record_version")
    nonempty_str(doc["reviewer_ref"], f"{where}.reviewer_ref")
    hex40(doc["candidate_commit"], f"{where}.candidate_commit")
    utc(doc["reviewed_utc"], f"{where}.reviewed_utc")
    if type(doc["findings"]) is not list:
        raise KitError(f"{where}.findings: must be a list")
    for i, f in enumerate(doc["findings"]):
        fields(f, ("finding_id", "severity", "status", "summary"), f"{where}.findings[{i}]")
        safe_id(f["finding_id"], f"{where}.findings[{i}].finding_id")
        one_of(f["severity"], ("Critical", "High", "Medium", "Low", "Informational"), f"{where}.findings[{i}].severity")
        one_of(f["status"], ("open", "resolved"), f"{where}.findings[{i}].status")
        nonempty_str(f["summary"], f"{where}.findings[{i}].summary")
    one_of(doc["specialist_acceptance"], ("pending", "granted"), f"{where}.specialist_acceptance")
    return doc
