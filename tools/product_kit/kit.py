"""CA-P2-007c product kit 0.4-product: command line (standard library only).

Every subcommand prints one JSON document and exits 0, or prints ``KIT ERROR: ...`` and exits 1. Every record is
written exclusively (an existing file is never overwritten). Mode is always explicit, and independent mode fails
closed unless the independence gate passes. See docs/phase2/ca-p2-007/ca-p2-007c-kit.md.

  describe-candidate   build a candidate manifest from a clean candidate checkout
  verify-candidate     run every candidate and toolkit isolation check
  commit               salted commitments to one family's specification and truth (both outside Git)
  independence-gate    authenticate and check appointments, declarations and restrictions (fails closed)
  verify-signature     verify one signed custody file against the trust root and signer registry
  seal                 seal the commitments with the candidate and toolkit manifests
  execute              run the sealed session (isolation verified per run)
  rehearse             the same path on developer EXAMPLE families, never isolated, never scored
  freeze-outputs       freeze every output file after session_end
  anchor               the custodian's anchor of the attempt-log head (seal-bound, to be signed, if independent)
  scorer-packet        copy the frozen outputs for the scorers under shuffled repetition labels
  score                release truth and compute T1-T7, S1, S2 and the measured metrics
"""

import argparse
import json
import sys
from pathlib import Path

KIT_DIR = Path(__file__).resolve().parent
TOOLKIT_ROOT = KIT_DIR.parent.parent
RESTRICTIONS = KIT_DIR / "author-restrictions.json"
if str(KIT_DIR) not in sys.path:
    sys.path.insert(0, str(KIT_DIR))     # python -I leaves the script directory off the path

import pk_candidate as C  # noqa: E402
import pk_custody as K  # noqa: E402
import pk_log as L  # noqa: E402
import pk_schemas as S  # noqa: E402
import pk_scoring as P  # noqa: E402
import pk_sign as G  # noqa: E402
from pk_common import KitError, digest, load_json, write_exclusive  # noqa: E402


def emit(doc):
    sys.stdout.write(json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n")


def save(path, doc):
    write_exclusive(Path(path), (json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
                    .encode("utf-8"))


def restrictions():
    return S.validate_restrictions(load_json(RESTRICTIONS, "author restrictions"))


def gate_from(args, binding):
    """Run the independence gate when independent mode is asked for; never fall back to internal. The command line
    never accepts synthetic test material. ``binding()`` returns the candidate commit and toolkit manifest digest
    the custody material must be bound to; it is called only once appointments are given."""
    if args.mode != "independent":
        return None
    decls = {}
    for item in args.declaration or []:
        role, _, path = item.partition("=")
        if role not in S.ROLES or not path:
            raise KitError(f"--declaration {item!r}: expected ROLE=PATH with ROLE in {S.ROLES}")
        decls[role] = path
    if args.appointments is None:
        return K.independence_gate(None, decls, restrictions())
    candidate_commit, toolkit_manifest_sha256 = binding()
    ctx = G.custody(args.trust_root, args.owner_fingerprint, args.registry, candidate_commit,
                    toolkit_manifest_sha256, allow_test=False)
    return K.independence_gate(args.appointments, decls, restrictions(), ctx)


def specs_for(seal, specs_dir):
    out = {}
    for f in seal["families"]:
        fam = f["family_id"]
        out[fam] = K.open_spec(seal, Path(specs_dir) / f"{fam}.spec.json", Path(specs_dir) / f"{fam}.spec.salt")
    return out


def verifier(args, manifest):
    def verify():
        return C.verify_candidate(args.candidate, TOOLKIT_ROOT, manifest, args.interpreter, args.db_site,
                                  args.db_wheels)
    return verify


# ---- subcommands ------------------------------------------------------------------------------------------------

def cmd_describe_candidate(args):
    emit(C.describe_candidate(args.candidate, args.interpreter))


def cmd_verify_candidate(args):
    manifest = C.load_candidate_manifest(args.manifest)
    report = C.verify_candidate(args.candidate, TOOLKIT_ROOT, manifest, args.interpreter, args.db_site,
                                args.db_wheels)
    emit({k: v for k, v in report.items() if k != "toolkit_manifest"})


def cmd_commit(args):
    doc = K.commit_family(args.spec, args.truth, args.salt_dir)
    save(args.out, doc)
    emit(doc)


def cmd_independence_gate(args):
    args.mode = "independent"
    gate = gate_from(args, lambda: (C.load_candidate_manifest(args.manifest)["candidate_commit"],
                                    digest(C.toolkit_manifest(TOOLKIT_ROOT))))
    # Verification only: a passed gate never unlocks independent mode while prerequisites are unresolved.
    emit(dict(gate, independent_mode_lock=K.independent_mode_lock_status()))


def cmd_verify_signature(args):
    """Verify one signed custody file. The signer's key comes from the owner-signed registry, never the file."""
    root = G.load_trust_root(args.trust_root, args.owner_fingerprint)
    data, sig = G.read_signed(args.file, "signed file")
    if args.kind in ("registry", "appointments"):
        emit(G.verify_signature(data, sig, root["owner_principal"], G.NAMESPACES[args.kind], root["public_key"]))
        return
    if not args.principal or not args.role:
        raise KitError(f"--principal and --role are required for a {args.kind}")
    chain = G.load_registry_chain(root, [G.read_signed(p, "signer registry") for p in args.registry or []])
    entry = G.registered(chain, args.principal, args.role)
    emit(G.verify_signature(data, sig, args.principal, G.NAMESPACES[args.kind], entry["public_key"],
                            chain["revoked"].values()))


def cmd_seal(args):
    manifest = C.load_candidate_manifest(args.manifest)
    built = {}

    def binding():
        built["toolkit"] = C.toolkit_manifest(TOOLKIT_ROOT)
        return manifest["candidate_commit"], digest(built["toolkit"])
    gate = gate_from(args, binding)
    K.require_mode(args.mode, gate)
    toolkit = built.get("toolkit") or C.toolkit_manifest(TOOLKIT_ROOT)
    commitments = [S.validate_commitment(load_json(p, "commitment")) for p in args.commitment]
    seal = K.make_seal(commitments, manifest, toolkit, args.mode, args.label, args.sealed_by,
                       gate["appointments_sha256"] if gate else None)
    save(args.out, seal)
    emit(seal)


def _execute(args, rehearsal):
    import pk_executor as X
    seal = K.load_seal(args.seal)
    gate = gate_from(args, lambda: (seal["candidate_commit"], seal["toolkit_manifest_sha256"]))
    K.require_mode(args.mode, gate)
    if args.mode != seal["mode"]:
        raise KitError("--mode differs from the seal's mode")
    if gate and gate["appointments_sha256"] != seal["appointments_sha256"]:
        raise KitError("the seal was made under different appointments")
    manifest = C.load_candidate_manifest(args.manifest)
    if digest(manifest) != seal["candidate_manifest_sha256"]:
        raise KitError("candidate manifest differs from the sealed one")
    cfg = load_json(args.config, "executor config")
    cfg.update(candidate_root=args.candidate, interpreter=args.interpreter, db_site=args.db_site)
    verify = verifier(args, manifest)

    def verify_sealed():
        report = verify()
        if report["toolkit_manifest_sha256"] != seal["toolkit_manifest_sha256"]:
            raise KitError("toolkit differs from the sealed toolkit manifest")
        return report
    ex = X.Executor(cfg, X.SystemRunner(), seal, specs_for(seal, args.specs_dir), args.outputs, manifest,
                    verify_sealed, rehearsal=rehearsal)
    records = ex.run_session()
    emit({"session_outputs": str(args.outputs), "rehearsal": rehearsal,
          "runs": {r["run_id"]: {"status": r["status"], "failure_stage": r["failure_stage"]} for r in records}})


def cmd_execute(args):
    _execute(args, rehearsal=False)


def cmd_rehearse(args):
    _execute(args, rehearsal=True)


def cmd_freeze_outputs(args):
    seal = K.load_seal(args.seal)
    doc = K.freeze_outputs(args.outputs, seal)
    save(args.out, doc)
    emit(doc)


def cmd_anchor(args):
    seal = K.load_seal(args.seal)
    report = L.verify_log(Path(args.outputs) / "attempts.log", seal)
    agg = None
    if args.freeze:
        freeze = S.validate_output_freeze(load_json(args.freeze, "output freeze"))
        if (freeze["log_head_seq"], freeze["log_head_sha256"]) != (report["head_seq"], report["head_sha256"]):
            raise KitError("the freeze does not cover the current attempt-log head")
        agg = freeze["aggregate_sha256"]
    doc = L.make_anchor(report, args.custodian_ref, agg)
    if seal["mode"] == "independent":
        # The custodian signs this file (ssh-keygen -Y sign -n ca-pk-anchor) on the custodian's own machine.
        doc = G.make_signed_anchor_body(doc, seal)
    save(args.out, doc)
    emit(doc)


def cmd_scorer_packet(args):
    seal = K.load_seal(args.seal)
    freeze = S.validate_output_freeze(load_json(args.freeze, "output freeze"))
    K.require_outside_git(Path(args.map_out).parent, "the blind map")
    blind = P.make_scorer_packet(seal, args.outputs, freeze, args.packet)
    save(args.map_out, blind)
    emit({"packet": str(args.packet), "runs": len(blind["mapping"]),
          "blind_map": "written for the custodian only; never give it to a scorer"})


def cmd_score(args):
    seal = K.load_seal(args.seal)
    gate = gate_from(args, lambda: (seal["candidate_commit"], seal["toolkit_manifest_sha256"]))
    if args.mode != seal["mode"]:
        raise KitError("--mode differs from the seal's mode")
    if gate and gate["appointments_sha256"] != seal["appointments_sha256"]:
        raise KitError("the seal was made under different appointments")
    freeze = S.validate_output_freeze(load_json(args.freeze, "output freeze"))
    if gate:
        K.require_mode(args.mode, gate)
        anchors, gate["anchor_auth"] = G.verify_anchors(gate["custody"], seal,
                                                        [G.read_signed(p, "anchor") for p in args.anchor or []])
    else:
        anchors = [load_json(p, "anchor") for p in args.anchor or []]
    store = K.DirectoryTruthStore(args.truth_store)
    spec_paths = {f["family_id"]: (Path(args.specs_dir) / f"{f['family_id']}.spec.json",
                                   Path(args.specs_dir) / f"{f['family_id']}.spec.salt") for f in seal["families"]}
    scorers = {k: v for k, v in (("scorer_1", args.scorer_1), ("scorer_2", args.scorer_2)) if v}
    review = load_json(args.security_review, "security review") if args.security_review else None
    blind = load_json(args.blind_map, "blind map") if args.blind_map else None
    summary = P.score(seal, args.outputs, freeze, anchors, store, spec_paths, scorers, args.adjudication, review,
                      gate, blind)
    save(args.out, summary)
    emit(summary)


# ---- parser -------------------------------------------------------------------------------------------------------

def parser():
    p = argparse.ArgumentParser(prog="kit.py", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="command", required=True)

    def candidate_opts(sp, verify=True):
        sp.add_argument("--candidate", required=True, help="the candidate's own clean checkout")
        sp.add_argument("--interpreter", default=sys.executable)
        if verify:
            sp.add_argument("--manifest", default=str(C.CANDIDATE_MANIFEST))
            sp.add_argument("--db-site", default=None, help="hash-locked database driver tree (database mode)")
            sp.add_argument("--db-wheels", default=None,
                            help="the wheels the driver tree was installed from (trusted verification)")

    def custody_opts(sp):
        sp.add_argument("--appointments", default=None, help="owner-signed; signature at PATH.sig")
        sp.add_argument("--declaration", action="append",
                        help="ROLE=PATH, one per role, each signed by its appointee (PATH.sig)")
        sp.add_argument("--trust-root", default=None, help="the product owner's public key record")
        sp.add_argument("--owner-fingerprint", default=None,
                        help="the owner key's SHA256 fingerprint, obtained from the owner out of band")
        sp.add_argument("--registry", action="append",
                        help="owner-signed signer registry (PATH.sig), oldest first: the bound one, then newer")

    def mode_opts(sp):
        sp.add_argument("--mode", required=True, choices=S.MODES, help="always explicit")
        custody_opts(sp)

    sp = sub.add_parser("describe-candidate")
    candidate_opts(sp, verify=False)
    sp.set_defaults(fn=cmd_describe_candidate)
    sp = sub.add_parser("verify-candidate")
    candidate_opts(sp)
    sp.set_defaults(fn=cmd_verify_candidate)
    sp = sub.add_parser("commit")
    for a in ("--spec", "--truth", "--salt-dir", "--out"):
        sp.add_argument(a, required=True)
    sp.set_defaults(fn=cmd_commit)
    sp = sub.add_parser("independence-gate")
    custody_opts(sp)
    sp.add_argument("--manifest", default=str(C.CANDIDATE_MANIFEST))
    sp.set_defaults(fn=cmd_independence_gate)
    sp = sub.add_parser("verify-signature")
    sp.add_argument("--kind", required=True, choices=sorted(G.NAMESPACES))
    sp.add_argument("--file", required=True, help="the signed file; its signature at PATH.sig")
    sp.add_argument("--trust-root", required=True)
    sp.add_argument("--owner-fingerprint", required=True)
    sp.add_argument("--registry", action="append")
    sp.add_argument("--principal", default=None)
    sp.add_argument("--role", default=None, choices=S.ROLES)
    sp.set_defaults(fn=cmd_verify_signature)
    sp = sub.add_parser("seal")
    mode_opts(sp)
    sp.add_argument("--label", required=True, choices=S.LABELS)
    sp.add_argument("--commitment", action="append", required=True)
    sp.add_argument("--sealed-by", required=True)
    sp.add_argument("--manifest", default=str(C.CANDIDATE_MANIFEST))
    sp.add_argument("--out", required=True)
    sp.set_defaults(fn=cmd_seal)
    for name, fn in (("execute", cmd_execute), ("rehearse", cmd_rehearse)):
        sp = sub.add_parser(name)
        candidate_opts(sp)
        mode_opts(sp)
        for a in ("--seal", "--specs-dir", "--config", "--outputs"):
            sp.add_argument(a, required=True)
        sp.set_defaults(fn=fn)
    sp = sub.add_parser("freeze-outputs")
    for a in ("--seal", "--outputs", "--out"):
        sp.add_argument(a, required=True)
    sp.set_defaults(fn=cmd_freeze_outputs)
    sp = sub.add_parser("anchor")
    for a in ("--seal", "--outputs", "--custodian-ref", "--out"):
        sp.add_argument(a, required=True)
    sp.add_argument("--freeze", default=None)
    sp.set_defaults(fn=cmd_anchor)
    sp = sub.add_parser("scorer-packet")
    for a in ("--seal", "--outputs", "--freeze", "--packet", "--map-out"):
        sp.add_argument(a, required=True)
    sp.set_defaults(fn=cmd_scorer_packet)
    sp = sub.add_parser("score")
    mode_opts(sp)
    for a in ("--seal", "--outputs", "--freeze", "--truth-store", "--specs-dir", "--out"):
        sp.add_argument(a, required=True)
    sp.add_argument("--anchor", action="append")
    sp.add_argument("--scorer-1", default=None)
    sp.add_argument("--scorer-2", default=None)
    sp.add_argument("--adjudication", default=None)
    sp.add_argument("--security-review", default=None)
    sp.add_argument("--blind-map", default=None, help="the custodian's map from scorer labels to runs")
    sp.set_defaults(fn=cmd_score)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        args.fn(args)
    except KitError as exc:
        sys.stderr.write(f"KIT ERROR: {exc}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
