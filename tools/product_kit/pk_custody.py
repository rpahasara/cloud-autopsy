"""CA-P2-007c product kit: commitments, seal, external truth storage, output freezing and the mode gate.

Order of custody (protocol sections 3 and 6): appointments (independent mode only) -> commitments -> seal ->
execution -> output freeze -> custodian anchor -> truth release -> scoring. Truth is opened only by
``release_truth``, and only after the outputs are frozen and the final custodian anchor covers them.
"""

import secrets
from pathlib import Path

import pk_log as L
import pk_schemas as S
from pk_common import (HELD_OUT_LABEL, KIT_VERSION, PROTOCOL, KitError, digest, freeze_dir, hex64, inside,
                       load_json, now_utc, require_outside_git, sha256, strict_json, verify_freeze, write_exclusive)

SPEC_PREFIX = b"ca-pk-spec-commit/0.1\x00"
TRUTH_PREFIX = b"ca-pk-truth-commit/0.1\x00"
SCHEME = "sha256(prefix + salt32 + file_bytes); prefixes ca-pk-spec-commit/0.1 and ca-pk-truth-commit/0.1"


def _salted(prefix, salt, data):
    return sha256(prefix + salt + data)


def read_salt(path):
    try:
        salt = bytes.fromhex(Path(path).read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        raise KitError(f"{path}: unreadable salt") from None
    if len(salt) != 32:
        raise KitError(f"{path}: a salt must be 32 bytes")
    return salt


def truth_leaks_into_spec(spec_bytes, truth):
    """Truth strings that must never appear in the executor's specification."""
    text = spec_bytes.decode("utf-8")
    needles = {truth["category"], truth["expected_outcome"]}
    if truth["acceptable_cause"]:
        needles.add(truth["acceptable_cause"]["mechanism"])
    if truth["out_of_catalog_mechanism"]:
        needles.add(truth["out_of_catalog_mechanism"])
    needles |= {d["distractor_id"] for d in truth["distractors"]}
    needles |= {r["evidence_ref"] for r in truth["required_evidence"]}
    return sorted(n for n in needles if len(n) >= 2 and f'"{n}"' in text)


def commit_family(spec_path, truth_path, salt_dir):
    """Salted commitments to one family's specification and truth. Both files and the salts stay outside Git."""
    for what, p in (("the specification", spec_path), ("the truth", truth_path), ("the salts", salt_dir)):
        require_outside_git(p, what)
    spec_bytes, truth_bytes = Path(spec_path).read_bytes(), Path(truth_path).read_bytes()
    spec = S.validate_spec(strict_json(spec_bytes, "specification"))
    truth = S.validate_truth(strict_json(truth_bytes, "truth"))
    if spec["family_id"] != truth["family_id"] or spec["evaluation_label"] != truth["evaluation_label"]:
        raise KitError("specification and truth disagree on family_id or evaluation_label")
    leaks = truth_leaks_into_spec(spec_bytes, truth)
    if leaks:
        raise KitError(f"truth leaks into the specification: {leaks}")
    fam = spec["family_id"]
    spec_salt, truth_salt = secrets.token_bytes(32), secrets.token_bytes(32)
    write_exclusive(Path(salt_dir) / f"{fam}.spec.salt", (spec_salt.hex() + "\n").encode("ascii"))
    write_exclusive(Path(salt_dir) / f"{fam}.truth.salt", (truth_salt.hex() + "\n").encode("ascii"))
    return S.validate_commitment({
        "commitment_version": S.COMMITMENT_VERSION, "family_id": fam, "scheme": SCHEME,
        "spec_commitment": _salted(SPEC_PREFIX, spec_salt, spec_bytes),
        "truth_commitment": _salted(TRUTH_PREFIX, truth_salt, truth_bytes), "created_utc": now_utc()})


def make_seal(commitments, candidate_manifest, toolkit_manifest, mode, label, sealed_by, appointments_sha256=None):
    S.validate_candidate_manifest(candidate_manifest)
    S.validate_toolkit_manifest(toolkit_manifest)
    if mode == "independent" and appointments_sha256 is None:
        raise KitError("an independent seal needs the verified appointments (run the independence gate first)")
    families = []
    for c in commitments:
        S.validate_commitment(c)
        families.append({"family_id": c["family_id"], "spec_commitment": c["spec_commitment"],
                         "truth_commitment": c["truth_commitment"]})
    body = {"seal_version": S.SEAL_VERSION, "kit_version": KIT_VERSION, "protocol": PROTOCOL,
            "thresholds_version": S.THRESHOLDS_VERSION, "mode": mode, "evaluation_label": label,
            "candidate_commit": candidate_manifest["candidate_commit"],
            "candidate_manifest_sha256": digest(candidate_manifest),
            "toolkit_manifest_sha256": digest(toolkit_manifest), "repetitions": S.REPETITIONS,
            "composition_declared": dict(S.COMPOSITION), "families": sorted(families, key=lambda f: f["family_id"]),
            "appointments_sha256": appointments_sha256, "sealed_by": sealed_by, "created_utc": now_utc()}
    return S.validate_seal(dict(body, seal_sha256=digest(body)))


def load_seal(path):
    doc = load_json(path, "seal")
    S.validate_seal(doc)
    if digest({k: v for k, v in doc.items() if k != "seal_sha256"}) != doc["seal_sha256"]:
        raise KitError("seal: does not match its own digest")
    return doc


def open_spec(seal, spec_path, salt_path):
    """The executor's view of one family: the specification, checked against the seal. No truth."""
    data = Path(spec_path).read_bytes()
    spec = S.validate_spec(strict_json(data, "specification"))
    fam = {f["family_id"]: f for f in seal["families"]}.get(spec["family_id"])
    if fam is None:
        raise KitError(f"{spec['family_id']}: not a sealed family")
    if _salted(SPEC_PREFIX, read_salt(salt_path), data) != fam["spec_commitment"]:
        raise KitError(f"{spec['family_id']}: specification or salt does not match the seal")
    if spec["evaluation_label"] != seal["evaluation_label"]:
        raise KitError(f"{spec['family_id']}: evaluation_label differs from the seal")
    return spec, fam["spec_commitment"]


class DirectoryTruthStore:
    """External truth storage: ``<root>/<family>.truth.json`` and ``<root>/<family>.truth.salt``.

    The root must be outside every Git work tree. The store is opened only by ``release_truth``.
    """

    def __init__(self, root):
        self.root = Path(root)
        require_outside_git(self.root, "the truth store")
        if not self.root.is_dir():
            raise KitError(f"{self.root}: truth store directory missing")

    def open(self, family_id, commitment):
        data = (self.root / f"{family_id}.truth.json").read_bytes()
        if _salted(TRUTH_PREFIX, read_salt(self.root / f"{family_id}.truth.salt"), data) != commitment:
            raise KitError(f"{family_id}: truth or salt does not match the sealed commitment")
        truth = S.validate_truth(strict_json(data, f"{family_id} truth"))
        if truth["family_id"] != family_id:
            raise KitError(f"{family_id}: truth file names another family")
        return truth


def freeze_outputs(outputs_dir, seal):
    """Freeze every output file once the session has ended. Written by the executor, anchored by the custodian."""
    report = L.verify_log(Path(outputs_dir) / "attempts.log", seal)
    if not report["session_ended"]:
        raise KitError("outputs cannot be frozen before session_end is logged")
    record = freeze_dir(outputs_dir, "outputs")
    return S.validate_output_freeze({
        "freeze_version": S.OUTPUT_FREEZE_VERSION, "session_id": report["session_id"],
        "seal_sha256": seal["seal_sha256"], "log_head_seq": report["head_seq"],
        "log_head_sha256": report["head_sha256"], "role": "outputs", "files": record["files"],
        "aggregate_sha256": record["aggregate_sha256"], "created_utc": now_utc()})


def release_truth(seal, outputs_dir, freeze, anchors, store):
    """Open every sealed family's truth, only if the frozen outputs, the log and the custodian anchors agree."""
    S.validate_output_freeze(freeze)
    if freeze["seal_sha256"] != seal["seal_sha256"]:
        raise KitError("output freeze is for a different seal")
    problems = verify_freeze(freeze, outputs_dir)
    if problems:
        raise KitError(f"outputs changed after freezing: {problems[:10]}")
    report = L.verify_log(Path(outputs_dir) / "attempts.log", seal)
    if (report["head_seq"], report["head_sha256"]) != (freeze["log_head_seq"], freeze["log_head_sha256"]):
        raise KitError("the attempt log differs from the one that was frozen")
    anchor_report = L.check_anchors(report, anchors, freeze["aggregate_sha256"])
    if max(a["anchored_utc"] for a in anchors) < freeze["created_utc"]:
        raise KitError("the final custodian anchor predates the output freeze it claims to cover")
    if report["start_utc"] < seal["created_utc"]:
        raise KitError("the session started before the seal was made")
    if inside(store.root, outputs_dir) or inside(outputs_dir, store.root):
        raise KitError("the truth store and the outputs must be separate directories")
    truths = {f["family_id"]: store.open(f["family_id"], f["truth_commitment"]) for f in seal["families"]}
    for fam, truth in truths.items():
        if truth["evaluation_label"] != seal["evaluation_label"]:
            raise KitError(f"{fam}: truth evaluation_label differs from the seal")
    return truths, report, anchor_report


# ---- independence gate ------------------------------------------------------------------------------------------

NOT_ENGINE = ("scenario_author", "truth_custodian", "scorer_1", "scorer_2", "adjudicator")


def independence_gate(appointments_path, declaration_paths, restrictions):
    """Fail closed unless every appointment, declaration and custody prerequisite is present and consistent.

    Never fabricates, defaults or relaxes anything. Returns the appointments digest and any author exposure
    (an exposed author's families are reported "not independent", never dropped).

    The gate checks consistency, not authenticity: a declaration is a document whose digest the product owner's
    appointments record names. Authenticity rests on how the custodian receives the appointments record (for
    example a signed commit or tag by the product owner); the kit cannot verify a signature with the standard
    library and does not pretend to.
    """
    problems = []
    if appointments_path is None:
        raise KitError("independent mode refused: no appointments record (D1: appointments pending)")
    require_outside_git(appointments_path, "the appointments record")
    appointments_bytes = Path(appointments_path).read_bytes()
    appointments = S.validate_appointments(strict_json(appointments_bytes, "appointments"))
    S.validate_restrictions(restrictions)
    restrictions_sha = digest(restrictions)
    declarations = {}
    for role in S.ROLES:
        path = (declaration_paths or {}).get(role)
        if path is None:
            problems.append(f"{role}: no independence declaration supplied")
            continue
        require_outside_git(path, f"the {role} declaration")
        data = Path(path).read_bytes()
        if sha256(data) != appointments["roles"][role]["declaration_sha256"]:
            problems.append(f"{role}: declaration does not match the appointments record")
            continue
        d = S.validate_declaration(strict_json(data, f"{role} declaration"))
        if d["role"] != role or d["person_ref"] != appointments["roles"][role]["person_ref"]:
            problems.append(f"{role}: declaration names a different role or person")
        if d["author_restrictions_sha256"] != restrictions_sha:
            problems.append(f"{role}: declaration does not acknowledge the current author-restriction manifest")
        if d["declared_utc"] < appointments["roles"][role]["appointed_utc"]:
            problems.append(f"{role}: declared before being appointed")
        declarations[role] = d
    for role in NOT_ENGINE:
        d = declarations.get(role)
        if d and (d["engine_developer"] or d["tuned_engine"]):
            problems.append(f"{role}: built or tuned the engine; cannot hold this role")
    person = {r: appointments["roles"][r]["person_ref"] for r in S.ROLES}
    # Protocol section 3, plus two that follow from it: the executor never holds truth (so is not the custodian),
    # and scorers are blind to which run is which repetition (so the executor, who ran them, is not a scorer).
    for a, b in (("scenario_author", "truth_custodian"), ("scorer_1", "scorer_2"), ("adjudicator", "scenario_author"),
                 ("adjudicator", "scorer_1"), ("adjudicator", "scorer_2"), ("scenario_author", "scorer_1"),
                 ("scenario_author", "scorer_2"), ("executor", "truth_custodian"), ("executor", "scorer_1"),
                 ("executor", "scorer_2"), ("executor", "adjudicator")):
        if person[a] == person[b]:
            problems.append(f"{a} and {b} must be different people")
    if problems:
        raise KitError("independent mode refused: " + "; ".join(problems))
    author = declarations["scenario_author"]
    exposure = sorted(k for k, v in author["exposure"].items() if v)
    return {"appointments_sha256": sha256(appointments_bytes), "author_exposure": exposure,
            "persons": person, "label": HELD_OUT_LABEL}


def require_mode(mode, gate):
    """Mode is always explicit. Independent mode requires a passed gate; there is no fallback to internal."""
    if mode not in S.MODES:
        raise KitError("mode must be given explicitly: internal or independent")
    if mode == "independent" and not gate:
        raise KitError("independent mode refused: the independence gate has not passed")
    return mode


def check_hex(value, what):
    return hex64(value, what)
