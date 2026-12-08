"""Hypothesis ledger over the explicit mechanism catalog ``ca-mechanism-catalog/0.1-provisional``.

Two mechanisms, each evaluated once per observed change (never per entity or per guess):

``config_limit_reduction`` -- a ConfigMap change lowers a mapped limit, a pod that mounts that
ConfigMap loads the new value (``CONFIG_LOADED``/``CONFIG_RELOADED`` with the same key and the
SHA-256 of the new value) strictly after the change, and that pod then logs the mapped symptom
strictly after loading it. Contradiction: a mapped symptom on a mounting pod strictly before
the change.

``rollout_limit_reduction`` -- a Deployment rollout whose typed ``field_changes`` lower a mapped
limit, and a pod of the new ReplicaSet logs the mapped symptom strictly after the rollout.
An image-only rollout maps to no mechanism and can never be supported. Contradiction: a
mapped symptom on any pod strictly before the rollout.

Scope. Pods, ConfigMaps and ReplicaSets are namespaced: every join (a pod mounting a
ConfigMap, a pod owned by a ReplicaSet, a log line from a pod) is made only inside one
registry-bound ``(cluster_id, namespace)``, which the evidence contract takes from the source
binding, never from the observation. A same-named object in another namespace or cluster is
a different object and is never joined. Log lines carry only a pod *name*, so a log is tied to
a pod only when exactly one pod instance (one ``source_uid``) of that name was observed in that
scope and all its records agree on the property in question; otherwise the association is
``unknown`` (``pod_identity_ambiguous``), never assumed.

Rules:
- Support needs every prerequisite ``satisfied`` with cited evidence. Closeness in time is
  never support: orderings come only from ``timeinterval.compare`` and an unknown order is
  ``unknown``, never assumed.
- A gap on any source that produces an observation kind a mechanism needs is a *limiting
  gap*: the hypothesis cannot be supported, and an ``unobserved_change`` placeholder records
  that a change of that kind may be missing.
- Log messages are free text from an untrusted source and are never read; only the typed
  ``template`` and ``fields`` are.
Status precedence: contradicted, then unresolved (limiting gap or unknown order), then
supported (all satisfied), else not_supported.

Mechanism catalog 0.2 (CA-P2-007c R2, decision D14 as amended; pinned only by rule profile 4) adds one
``config_limit_reduction`` prerequisite, ``consumption_consistent``, evaluated after the 0.1 ones and
changing none of them. Consumption lines are ``CONFIG_LOADED``/``CONFIG_RELOADED`` lines for the change's key
on pods that mount the ConfigMap in the change's scope; one whose ``value_sha256`` is not the new value's is
*conflicting*. A *chain* is a (load of the new value, symptom) pair that already satisfies
``symptom_after_load`` (change < load < symptom, strictly). Everything is judged at each chain's symptom.
1. Each chain, on its own pod: every conflicting line, including one whose time is before the change (never
   filtered out early, so a sequence/time conflict is always seen), is compared with the load and the symptom.
   A conflicting line strictly before the load is superseded and one strictly after the symptom is not in
   force at it; strictly between, the chain is *broken*; otherwise (an order that cannot be established) the
   chain is *unknown*.
2. A symptom is *supported* when one of its chains counts, *unknown* when none counts and one is unknown, else
   *broken*. No supported symptom: ``unknown`` (``consumption_order_unknown``) if any is unknown, else
   ``unsatisfied`` (``value_superseded_before_symptom``).
3. Every other trusted mounting pod, at each supported symptom, including pods with chains of their own and
   values loaded before the change: a conflicting line strictly after the symptom is not in force at it.
   Otherwise it is superseded only by a load of the new value on that pod strictly after it and strictly
   before the symptom; convergence after the symptom supersedes nothing. Every replacement is compared (no
   early exit), so a conflict with any of them is seen. Not superseded and strictly before
   the symptom (directly, or by being before the change) with no replacement that could precede the symptom:
   *mixed*. Anything else: *uncertain*.
4. Result, in this order: any sequence/time conflict, unknown symptom or uncertain line: ``unknown``
   (``consumption_order_unknown``). A broken symptom beside a supported one, or a mixed line:
   ``unknown`` (``mixed_configuration_consumption``); another pod's value is never a contradiction. A
   conflicting line on a mounting pod whose identity is ambiguous: ``unknown`` (``pod_identity_ambiguous``).
   Otherwise ``satisfied``.
Every pair the rule compares is cited with the ordering that decided it: chains, superseded lines and their
replacements, lines after the symptom, conflicting and uncertain lines, with the pod records they are bound
to. Lines for other keys or on pods that do not mount the ConfigMap are never considered.
Ordering inside this prerequisite (``_line_order``): ``timeinterval.compare`` as in 0.1. For two log lines of
one container instance (same source, pod UID, container and boot, both with the sequence envelope) with
different ``seq``: if time cannot order them, ``seq`` does (basis ``same_instance_sequence``, the instance's
append order, verified by the pod-log derivation, whose sequence gaps and conflicting duplicates are limiting
gaps); if strict time order agrees, time decides; if strict time order contradicts ``seq``, the pair is
``unordered`` with basis ``sequence_time_conflict`` and neither is preferred. Sequence order never orders two
instances, never orders the change, and says nothing about absolute time.
Plan-window scope, clock domains, contradictions and limiting gaps are exactly as in 0.1.
"""

from decimal import Decimal, InvalidOperation

from ..contracts import canonical
from ..contracts import timeinterval as ti
from ..contracts.evidence import kinds_for, source_kinds_of
from . import CATALOG_VERSION, CATALOG_VERSION_V2, CONSUMPTION_CONSISTENCY_CATALOGS, SCOPED_TIMELINE_RULES
from .timeline import event_order

SATISFIED, UNSATISFIED, CONTRADICTED, UNKNOWN, BLOCKED = (
    "satisfied", "unsatisfied", "contradicted", "unknown", "blocked_by_gap")
SUPPORTED, NOT_SUPPORTED, UNRESOLVED, CONTRADICTED_STATUS = "supported", "not_supported", "unresolved", "contradicted"

SYMPTOM_BY_CONFIG_KEY = {"pool.maxConnections": "POOL_EXHAUSTED"}
CONSUMPTION_TEMPLATES = ("CONFIG_LOADED", "CONFIG_RELOADED")
MECHANISMS = {
    "config_limit_reduction": {"change_kind": "configmap_change",
                               "needs_kinds": ("configmap_change", "pod", "log_line")},
    "rollout_limit_reduction": {"change_kind": "deployment_rollout",
                                "needs_kinds": ("deployment_rollout", "pod", "log_line")},
}
CATALOG = {"version": CATALOG_VERSION, "symptom_by_config_key": SYMPTOM_BY_CONFIG_KEY,
           "consumption_templates": list(CONSUMPTION_TEMPLATES),
           "mechanisms": {name: {"change_kind": m["change_kind"], "needs_kinds": list(m["needs_kinds"])}
                          for name, m in MECHANISMS.items()}}
# D14: the 0.2 record states the one added prerequisite; the 0.1 record is unchanged.
CATALOG_V2 = {**CATALOG, "version": CATALOG_VERSION_V2,
              "added_prerequisites": {"config_limit_reduction": ["consumption_consistent"]}}
CATALOGS = {CATALOG_VERSION: CATALOG, CATALOG_VERSION_V2: CATALOG_V2}
# Abstention reasons lifted from prerequisites into the outcome. The last two occur only under catalog 0.2.
LIFTED_REASONS = ("ordering_unknown", "pod_identity_ambiguous", "mixed_configuration_consumption",
                  "consumption_order_unknown")


# The ordering basis of two lines of one container instance compared by sequence number (catalog 0.2 only).
SEQUENCE_BASIS = "same_instance_sequence"
# The ordering basis of two lines of one container instance whose strict time order contradicts their sequence
# order (D14 amendment): the pair is unordered, never resolved in favour of either.
SEQUENCE_TIME_CONFLICT = "sequence_time_conflict"


def catalog_record(version):
    """The catalog record a result embeds for the catalog its plan pins."""
    return CATALOGS[version]


def _decimal(text):
    try:
        return Decimal(text)
    except (InvalidOperation, TypeError):
        return None


def _scope(evidence):
    """The registry-bound scope of a piece of evidence."""
    return (evidence.cluster_id, evidence.namespace)


def _pod_key(evidence, name):
    return (evidence.cluster_id, evidence.namespace, name)


class _Context:
    def __init__(self, inp):
        self.inp = inp
        self.catalog = dict(inp.plan.rule_versions)["mechanism-catalog"]   # as pinned by the plan
        if self.catalog not in CATALOGS:
            raise ValueError("unknown mechanism catalog")
        self.domains = inp.clock_domains
        self.by_kind = {}
        for member in inp.members:
            self.by_kind.setdefault(member.evidence.observation_kind, []).append(member.evidence)
        for items in self.by_kind.values():
            items.sort(key=lambda e: e.evidence_id)
        self.pods_by_key = {}  # (cluster_id, namespace, pod name) -> every pod record of that name
        for pod in self.by_kind.get("pod", []):
            self.pods_by_key.setdefault(_pod_key(pod, pod.entity["name"]), []).append(pod)
        self.logs_by_key = {}
        for log in self.by_kind.get("log_line", []):
            self.logs_by_key.setdefault(_pod_key(log, log.attributes["pod"]), []).append(log)
        # Which kinds each source kind can produce, from the kind registry the plan pins (CA-P2-005c).
        # Under 0.1-0.3 this is the 0.1 mapping plus kinds no mechanism needs, so limiting gaps are
        # unchanged; under 0.4 a ``kubernetes_api`` source also produces ``log_line`` (pods/log), so a
        # gap on it limits every mechanism that needs logs.
        kinds_by_source_kind = {}
        for spec in kinds_for(inp.plan.kind_registry_version).values():
            for source_kind in source_kinds_of(spec):
                kinds_by_source_kind.setdefault(source_kind, set()).add(spec.observation_kind)
        self.source_kinds = {s.source_id: kinds_by_source_kind.get(s.source_kind, set())
                             for s in inp.registry.sources}

    def in_scope(self, evidence):
        """Timeline rules 0.3: may this change or symptom establish a positive prerequisite? Only when it has an
        ``observed`` bracket lying entirely inside the plan window. Under 0.1 and 0.2 every observation may."""
        if self.inp.timeline_rules not in SCOPED_TIMELINE_RULES:
            return True
        plan = self.inp.plan
        return any(t.timestamp_kind == "observed" and t.local_lower_ms is not None
                   and plan.window_start_ms <= t.local_lower_ms and t.local_upper_ms < plan.window_end_ms
                   for t in evidence.times)

    def scoped(self, evidence):
        return [e for e in evidence if self.in_scope(e)]

    def order(self, a, b):
        return event_order(a, b, self.domains, self.inp.timeline_rules)

    def logs(self, key, templates):
        return [log for log in self.logs_by_key.get(key, []) if log.attributes["template"] in templates]

    def pods_where(self, anchor, predicate):
        """Pod keys in ``anchor``'s scope with a pod satisfying ``predicate``, split into
        (trusted, ambiguous). Trusted: one pod instance of that name, every record agreeing."""
        trusted, ambiguous = [], []
        for key in sorted(self.pods_by_key):
            if key[:2] != _scope(anchor):
                continue
            pods = self.pods_by_key[key]
            hits = [predicate(p) for p in pods]
            if not any(hits):
                continue
            if all(hits) and len({p.source_uid for p in pods}) == 1 and self._logs_bound_to(key, pods[0].source_uid):
                trusted.append(key)
            else:
                ambiguous.append(key)
        return trusted, ambiguous

    def _logs_bound_to(self, key, pod_uid):
        """CA-P2-005c: a log read through the Kubernetes API (it carries the sequence envelope) names the pod
        UID it was bound to by the collector. If any such log of this pod name names another UID, the name
        does not identify one pod, so the key is ambiguous. Logs without the envelope (0.1-0.3) are bound
        by name only, exactly as before."""
        return all(log.source_uid == pod_uid for log in self.logs_by_key.get(key, []) if "boot" in log.attributes)

    def limiting_gaps(self, mechanism):
        needed = set(MECHANISMS[mechanism]["needs_kinds"])
        return sorted(g["gap_id"] for g in self.inp.gaps if self.source_kinds.get(g["source_id"], set()) & needed)

    def symptom_templates(self):
        return tuple(sorted(set(SYMPTOM_BY_CONFIG_KEY.values())))


def _ordering(a, b, ordering):
    return {"a": a.evidence_id, "b": b.evidence_id, "order": ordering.order, "basis": ordering.basis}


def _prereq(key, result, evidence=(), reason=None, orderings=(), gap_ids=()):
    return {"key": key, "result": result, "reason": reason,
            "evidence_ids": sorted({e.evidence_id for e in evidence}),
            "orderings": sorted(orderings, key=lambda o: (o["a"], o["b"])), "gap_ids": sorted(set(gap_ids))}


def _limit_reduction(key, value_changes, evidence, unmapped_reason):
    """Prerequisite for a typed (config_key, before, after) change lowering a mapped limit."""
    result, reason = UNSATISFIED, unmapped_reason
    for config_key, before, after in value_changes:
        if config_key not in SYMPTOM_BY_CONFIG_KEY:
            continue
        b, a = _decimal(before), _decimal(after)
        if b is None or a is None:
            result, reason = UNSATISFIED, "non_numeric_value"
        elif a < b:
            return _prereq(key, SATISFIED, [evidence]), SYMPTOM_BY_CONFIG_KEY[config_key]
        else:
            result, reason = CONTRADICTED, "limit_not_reduced"
    return _prereq(key, result, [evidence], reason=reason), None


def _status(prereqs, contradictions, limiting):
    if contradictions or any(p["result"] == CONTRADICTED for p in prereqs):
        return CONTRADICTED_STATUS
    if limiting or any(p["result"] in (UNKNOWN, BLOCKED) for p in prereqs):
        return UNRESOLVED
    if all(p["result"] == SATISFIED for p in prereqs):
        return SUPPORTED
    return NOT_SUPPORTED


def _hypothesis(mechanism, change, prereqs, contradictions, limiting, catalog=CATALOG_VERSION):
    change_id = None if change is None else change.evidence_id
    hypothesis_id = canonical.digest({"catalog": catalog, "mechanism": mechanism, "change": change_id})
    return {"hypothesis_id": hypothesis_id, "mechanism": mechanism, "change_evidence_id": change_id,
            "entity": None if change is None else dict(change.entity),
            "status": _status(prereqs, contradictions, limiting), "prerequisites": prereqs,
            "contradictions": sorted(contradictions, key=lambda c: (c["key"], c["evidence_ids"])),
            "limiting_gap_ids": limiting}


def _ordered_chain(ctx, first, second):
    """Split (a, b) pairs into strictly ordered (a before b) and order-unknown pairs."""
    ordered, unknown = [], []
    for a, b in ((a, b) for a in first for b in second):
        o = ctx.order(a, b)
        if o.order == ti.BEFORE:
            ordered.append((a, b, o))
        elif o.order == ti.UNORDERED:
            unknown.append((a, b, o))
    return ordered, unknown


def _chain_prereq(key, ordered, unknown, missing_reason, extra=(), ambiguous=()):
    """``ambiguous``: evidence that would bear on this prerequisite but is tied to a pod whose
    identity is not trustworthy; it can only make the prerequisite unknown, never satisfied."""
    if ordered:
        return _prereq(key, SATISFIED, [x for a, b, _ in ordered for x in (a, b)] + list(extra),
                       orderings=[_ordering(a, b, o) for a, b, o in ordered])
    if unknown:
        return _prereq(key, UNKNOWN, [x for a, b, _ in unknown for x in (a, b)] + list(extra),
                       reason="ordering_unknown", orderings=[_ordering(a, b, o) for a, b, o in unknown])
    if ambiguous:
        return _prereq(key, UNKNOWN, list(ambiguous) + list(extra), reason="pod_identity_ambiguous")
    return _prereq(key, UNSATISFIED, list(extra), reason=missing_reason)


def _not_before(ctx, anchor, logs):
    """Logs not provably before ``anchor`` (they could still follow it)."""
    return [log for log in logs if ctx.order(anchor, log).order in (ti.BEFORE, ti.UNORDERED)]


def _with_pods(ctx, logs):
    """The logs plus every pod record of the (ambiguous) name each was attributed to."""
    return list(logs) + [p for log in logs for p in ctx.pods_by_key[_pod_key(log, log.attributes["pod"])]]


def evaluate_config_change(ctx, change):
    mechanism = "config_limit_reduction"
    attrs = change.attributes
    key = attrs["data_key"]
    mapped, template = _limit_reduction("limit_reduced", [(key, attrs["before_value"], attrs["after_value"])],
                                        change, "unmapped_config_key")
    # Only pods in the change's own cluster and namespace can mount that ConfigMap.
    mounting, mounting_ambiguous = ctx.pods_where(
        change, lambda p: any(v["configmap"] == change.entity["name"] for v in p.attributes["configmap_volumes"]))

    def loads_on(keys):
        return [log for k in keys for log in ctx.logs(k, CONSUMPTION_TEMPLATES)
                if log.attributes["fields"].get("config_key") == key
                and log.attributes["fields"].get("value_sha256") == attrs["after_value_sha256"]]

    consumed_ordered, consumed_unknown = _ordered_chain(ctx, [change], ctx.scoped(loads_on(mounting)))
    loaded_keys = sorted({_pod_key(b, b.attributes["pod"]) for _, b, _ in consumed_ordered + consumed_unknown})
    consumed = _chain_prereq("loaded_by_mounting_pod_after_change", consumed_ordered, consumed_unknown,
                             "no_load_of_new_value_observed",
                             extra=[p for k in loaded_keys for p in ctx.pods_by_key[k]],
                             ambiguous=_with_pods(ctx, _not_before(ctx, change, loads_on(mounting_ambiguous))))

    symptoms, pairs_ok = [], []
    if template is None:
        symptom = _prereq("symptom_after_load", UNSATISFIED, reason="no_mapped_symptom")
    else:
        pairs_unknown = []
        for _, load, load_order in consumed_ordered + consumed_unknown:
            for sym in ctx.scoped(ctx.logs(_pod_key(load, load.attributes["pod"]), (template,))):
                o = ctx.order(load, sym)
                if o.order == ti.BEFORE and load_order.order == ti.BEFORE:
                    pairs_ok.append((load, sym, o))
                elif o.order in (ti.BEFORE, ti.UNORDERED):
                    pairs_unknown.append((load, sym, o))
        ambiguous = [s for k in mounting_ambiguous for s in ctx.logs(k, (template,))]
        symptom = _chain_prereq("symptom_after_load", pairs_ok, pairs_unknown, "no_symptom_after_load",
                                ambiguous=_with_pods(ctx, _not_before(ctx, change, ambiguous)))
        symptoms = [s for k in mounting for s in ctx.logs(k, (template,))]

    contradictions = []
    for sym in symptoms:
        o = ctx.order(sym, change)
        if o.order == ti.BEFORE:
            contradictions.append({"key": "symptom_precedes_change",
                                   "evidence_ids": sorted([sym.evidence_id, change.evidence_id]),
                                   "orderings": [_ordering(sym, change, o)]})
    observed = _prereq("change_observed", SATISFIED, [change]) if ctx.in_scope(change) else         _prereq("change_observed", UNSATISFIED, [change], reason="outside_plan_window")
    prereqs = [observed, mapped, consumed, symptom]
    if ctx.catalog in CONSUMPTION_CONSISTENCY_CATALOGS:
        prereqs.append(_consumption_consistency(ctx, change, key, mounting, mounting_ambiguous, pairs_ok))
    return _hypothesis(mechanism, change, prereqs, contradictions, ctx.limiting_gaps(mechanism), ctx.catalog)


def _instance(log):
    """(source, pod UID, container, boot) of a log line carrying the sequence envelope, else None."""
    a = log.attributes
    if log.observation_kind != "log_line" or not all(k in a for k in ("container", "boot", "seq")):
        return None
    return (log.source_id, log.source_uid, a["container"], a["boot"])


def _line_order(ctx, a, b):
    """Catalog 0.2 (D14, amended): the order of two pieces of evidence inside ``consumption_consistent``.

    Time first: ``ctx.order`` exactly as in 0.1. For two lines of one container instance with different sequence
    numbers, the sequence order (the instance's append order) is used when time cannot order them, and agrees with
    time when time can. When strict time order contradicts the sequence order, the pair is ``unordered`` with
    basis ``sequence_time_conflict``: neither is preferred."""
    t = ctx.order(a, b)
    same = _instance(a)
    if same is None or same != _instance(b) or a.attributes["seq"] == b.attributes["seq"]:
        return t
    seq = ti.BEFORE if a.attributes["seq"] < b.attributes["seq"] else ti.AFTER
    if t.order in (ti.BEFORE, ti.AFTER):
        return t if t.order == seq else ti.Ordering(ti.UNORDERED, SEQUENCE_TIME_CONFLICT)
    return ti.Ordering(seq, SEQUENCE_BASIS)


def _consumption_consistency(ctx, change, key, mounting, mounting_ambiguous, chains):
    """Catalog 0.2 (D14, amended): ``consumption_consistent`` (see the module docstring)."""
    name = "consumption_consistent"
    new = change.attributes["after_value_sha256"]
    evidence, orderings, conflicts = [change], {}, []

    def note(a, b, ordering):
        """Cite a pair and the ordering that decided it; remember every sequence/time conflict."""
        evidence.extend((a, b))
        record = _ordering(a, b, ordering)
        orderings[(record["a"], record["b"], record["order"], record["basis"])] = record
        if ordering.basis == SEQUENCE_TIME_CONFLICT:
            conflicts.append((a, b))
        return ordering

    def lines(keys):
        return [log for k in keys for log in ctx.logs(k, CONSUMPTION_TEMPLATES)
                if log.attributes["fields"].get("config_key") == key]

    def conflicting(logs):
        return [log for log in logs if log.attributes["fields"].get("value_sha256") != new]

    def result(value, reason=None, extra=()):
        return _prereq(name, value, evidence + list(extra), reason=reason, orderings=list(orderings.values()))

    if not chains:
        return _prereq(name, UNSATISFIED, [change], reason="no_consumption_chain")

    # 1. Each chain on its own pod. Every conflicting line is compared with the load and the symptom, including
    #    one whose time is before the change: it is superseded by time order, unless its sequence number
    #    contradicts that order, which is a conflict (no early filter may hide it).
    status_by_symptom = {}
    for load, sym, chain_order in chains:
        note(load, sym, chain_order)
        own = _line_order(ctx, load, sym)
        status = "unknown" if note(load, sym, own).basis == SEQUENCE_TIME_CONFLICT else "counted"
        strict = possible = False
        pod = _pod_key(load, load.attributes["pod"])
        for other in conflicting(lines([pod])):
            before_load, after_load = _line_order(ctx, other, load), _line_order(ctx, load, other)
            before_sym, after_sym = _line_order(ctx, other, sym), _line_order(ctx, sym, other)
            if SEQUENCE_TIME_CONFLICT in {o.basis for o in (before_load, after_load, before_sym, after_sym)}:
                note(other, load, before_load)           # a conflict is never filtered out: cited, unknown
                note(other, sym, before_sym)
                possible = True
                continue
            if before_load.order == ti.BEFORE:
                note(other, load, before_load)           # superseded by this load
                continue
            if after_sym.order == ti.BEFORE:
                note(sym, other, after_sym)              # after this symptom
                continue
            note(load, other, after_load)
            note(other, sym, before_sym)
            if after_load.order == ti.BEFORE and before_sym.order == ti.BEFORE:
                strict = True                            # another value was in force at this symptom
            else:
                possible = True
        if status != "unknown":
            status = "broken" if strict else "unknown" if possible else "counted"
        status_by_symptom.setdefault(sym.evidence_id, (sym, pod, set()))[2].add(status)

    supported = [(sym, pod) for sym, pod, st in status_by_symptom.values() if "counted" in st]
    unknown_symptoms = [sym for sym, _, st in status_by_symptom.values() if "counted" not in st and "unknown" in st]
    broken_symptoms = [sym for sym, _, st in status_by_symptom.values() if st == {"broken"}]
    if not supported:
        if conflicts or unknown_symptoms:
            return result(UNKNOWN, "consumption_order_unknown")
        return result(UNSATISFIED, "value_superseded_before_symptom")

    # 2. Every other trusted mounting pod, at each supported symptom: a conflicting value (including one loaded
    #    before the change and never replaced) counts as superseded only when a load of the new value on that pod
    #    is strictly after it and strictly before the symptom. Convergence after the symptom supersedes nothing.
    mixed, uncertain = [], []
    for sym, sym_pod in sorted(supported, key=lambda item: item[0].evidence_id):
        for pod in mounting:
            if pod == sym_pod:
                continue
            pod_lines = lines([pod])
            renewed = [log for log in pod_lines if log.attributes["fields"].get("value_sha256") == new]
            for other in conflicting(pod_lines):
                after_sym = ctx.order(sym, other)
                if after_sym.order == ti.BEFORE:
                    note(sym, other, after_sym)          # loaded after this symptom: not in force at it
                    continue
                superseded, could_be = False, False
                for later in renewed:
                    o1, o2 = _line_order(ctx, other, later), ctx.order(later, sym)
                    if o1.basis == SEQUENCE_TIME_CONFLICT:
                        note(other, later, o1)           # recorded even when this replacement is ruled out
                    if o1.order == ti.BEFORE and o2.order == ti.BEFORE:
                        note(other, later, o1)
                        note(later, sym, o2)
                        superseded = True        # no early exit: every replacement is compared (D14)
                    if o1.order != ti.AFTER and o2.order != ti.AFTER:
                        note(other, later, o1)
                        note(later, sym, o2)
                        could_be = True                  # a replacement that cannot be ordered either way
                if superseded:
                    continue
                before_sym = ctx.order(other, sym)
                if before_sym.order != ti.BEFORE:
                    history = ctx.order(other, change)   # before the change, so before the chain's symptom
                    if history.order == ti.BEFORE:
                        note(other, change, history)
                        before_sym = history
                    else:
                        note(other, sym, before_sym)
                else:
                    note(other, sym, before_sym)
                (mixed if before_sym.order == ti.BEFORE and not could_be else uncertain).append(other)

    ambiguous = conflicting(_not_before(ctx, change, lines(mounting_ambiguous)))
    if conflicts or unknown_symptoms or uncertain:
        return result(UNKNOWN, "consumption_order_unknown", _with_pods(ctx, uncertain) + unknown_symptoms)
    if broken_symptoms or mixed:
        return result(UNKNOWN, "mixed_configuration_consumption", _with_pods(ctx, mixed) + broken_symptoms)
    if ambiguous:
        return result(UNKNOWN, "pod_identity_ambiguous", _with_pods(ctx, ambiguous))
    return result(SATISFIED)


def evaluate_rollout(ctx, rollout):
    mechanism = "rollout_limit_reduction"
    attrs = rollout.attributes
    changes = [(fc["config_key"], fc["before_value"], fc["after_value"]) for fc in attrs.get("field_changes", ())]
    mapped, template = _limit_reduction("changed_field_lowers_mapped_limit", changes, rollout,
                                        "no_mechanism_maps_changed_fields")
    templates = (template,) if template else ctx.symptom_templates()
    # Only pods in the rollout's own cluster and namespace can belong to its new ReplicaSet.
    new_pods, new_ambiguous = ctx.pods_where(
        rollout, lambda p: p.attributes["owner_replicaset"] == attrs["new_replicaset"])
    new_symptoms = ctx.scoped([s for k in new_pods for s in ctx.logs(k, templates)])
    ordered, unknown = _ordered_chain(ctx, [rollout], new_symptoms)
    ambiguous = [s for k in new_ambiguous for s in ctx.logs(k, templates)]
    symptom = _chain_prereq("symptom_on_new_revision_after_rollout", ordered, unknown,
                            "no_symptom_on_new_revision",
                            ambiguous=_with_pods(ctx, _not_before(ctx, rollout, ambiguous)))
    contradictions = []
    for k in sorted(k for k in ctx.pods_by_key if k[:2] == _scope(rollout)):  # any observed pod in scope
        for sym in ctx.logs(k, templates):
            o = ctx.order(sym, rollout)
            if o.order == ti.BEFORE:
                contradictions.append({"key": "symptom_precedes_rollout",
                                       "evidence_ids": sorted([sym.evidence_id, rollout.evidence_id]),
                                       "orderings": [_ordering(sym, rollout, o)]})
    observed = _prereq("rollout_observed", SATISFIED, [rollout]) if ctx.in_scope(rollout) else \
        _prereq("rollout_observed", UNSATISFIED, [rollout], reason="outside_plan_window")
    prereqs = [observed, mapped, symptom]
    return _hypothesis(mechanism, rollout, prereqs, contradictions, ctx.limiting_gaps(mechanism), ctx.catalog)


def _unobserved(ctx, mechanism, limiting):
    prereq = _prereq("change_observed", BLOCKED, reason="change_evidence_may_be_missing", gap_ids=limiting)
    return _hypothesis(mechanism, None, [prereq], [], limiting, ctx.catalog)


def evaluate(inp):
    """Return (hypotheses, outcome) for a verified ``InvestigationInput``."""
    ctx = _Context(inp)
    hypotheses = [evaluate_config_change(ctx, c) for c in ctx.by_kind.get("configmap_change", [])]
    hypotheses += [evaluate_rollout(ctx, r) for r in ctx.by_kind.get("deployment_rollout", [])]
    for mechanism in sorted(MECHANISMS):
        limiting = ctx.limiting_gaps(mechanism)
        if limiting:
            hypotheses.append(_unobserved(ctx, mechanism, limiting))
    hypotheses.sort(key=lambda h: h["hypothesis_id"])

    symptom_seen = any(log.attributes["template"] in ctx.symptom_templates()
                       for log in ctx.by_kind.get("log_line", [])) or bool(ctx.by_kind.get("alert_firing"))
    supported = [h for h in hypotheses if h["status"] == SUPPORTED]
    unresolved = [h for h in hypotheses if h["status"] == UNRESOLVED]
    if symptom_seen and len(supported) == 1 and not unresolved:
        chosen = supported[0]
        cited = sorted({e for p in chosen["prerequisites"] for e in p["evidence_ids"]})
        return hypotheses, {"status": "resolved", "hypothesis_id": chosen["hypothesis_id"],
                            "mechanism": chosen["mechanism"], "change_evidence_id": chosen["change_evidence_id"],
                            "evidence_ids": cited, "reasons": [], "gap_ids": []}
    reasons = set()
    if not symptom_seen:
        reasons.add("no_symptom_observed")
    reasons.add("multiple_supported_hypotheses" if len(supported) > 1 else
                "unresolved_competing_hypotheses" if supported else "no_supported_hypothesis")
    if unresolved:
        reasons.add("unresolved_hypotheses_present")
    for reason in LIFTED_REASONS:
        if any(p["reason"] == reason for h in hypotheses for p in h["prerequisites"]):
            reasons.add(reason)
    if any(h["contradictions"] for h in hypotheses):
        reasons.add("contradicting_evidence_present")
    gap_ids = sorted({g for h in hypotheses for g in h["limiting_gap_ids"]})
    if gap_ids:
        reasons.add("limiting_evidence_gaps")
    return hypotheses, {"status": "abstained", "hypothesis_id": None, "mechanism": None, "change_evidence_id": None,
                        "evidence_ids": [], "reasons": sorted(reasons), "gap_ids": gap_ids}
