"""Job document in, ``ca-adapter-protocol/0.3`` result document out: AWS Stage 2 (CA-MS-06, restricted synthetic).

Provisional, unreviewed, synthetic only, in-process only. Nothing here is reachable from the worker, the
scheduler, an agent or the runtime entry-point table (which still runs the 0.2 path). ``acquire_selected`` is
the explicit selection: a 0.2 job goes to ``adapter.acquire``, a 0.3 job of adapter version ``0.1.0`` to the
WP4-A ``adapter_v3.acquire``, a 0.3 job of adapter version ``0.2.0`` here; anything else is refused. Both
earlier paths are unchanged.

**Scope.** Eight types: the four EC2 types, acquired exactly as by WP4-A (``adapter._list_*``, ``adapter._health``),
and ``aws.autoscaling.group``, ``aws.elbv2.loadBalancer``, ``aws.elbv2.targetGroup`` and ``aws.rds.dbInstance``
(``specs_stage2``). One generalized acquisition path, not four: every read goes through ``adapter.Caller`` (read
allowlist, retry and throttling budget, strict bodies) with the operation's own pagination token field
(``NextToken``, ``NextMarker``, ``Marker``); every item is projected and scope-checked by ``specs_stage2``;
relationships are derived by ``relationships_stage2``; events are grouped and bounded as in WP4-A.

**Target groups.** Instance members come from ``DescribeTargetHealth``: one unpaginated call per instance target
group, at most ``MAX_HEALTH_CALLS`` per job, only when the job requests target-group relationships. A failed,
skipped (bound reached) or unrequested call leaves the group without ``Targets``; a group of another target
type keeps its targets withheld (``resource_type_unsupported``). Either way the group's relationships are not
``complete``: an empty or missing instance projection is never read as "no targets". Target health states are
projected per member as provider-reported metadata; target-group health is not a supported capability.

**Health.** Unsupported (operation-less declaration) for the four Stage 2 types: no group, load-balancer,
target-group or database health is derived from capacity, provider state or status. EC2 instance health is the
WP4-A rule.

**Changes** (CloudTrail ``LookupEvents``, once per watch job, for the types whose changes are requested). The
reviewed ``CHANGE_TABLE`` maps one accepted call to one ``requested`` change of one type; a failed call is an
event with no change; nothing is a completed transition, and nothing is inferred from absence. References:

* EC2: the WP4-A rule unchanged (including ``PLAIN_ID_ASSUMPTION`` for synthetic fixtures).
* ELBv2 and Auto Scaling: a resource is resolved only by an in-scope ARN of its type, which is its identity
  (``specs_stage2.ARN_IDENTITY_ASSUMPTION``). A plain name is never resolved; an ARN elsewhere is withheld and
  counted (``event_resource_out_of_scope``); an ARN both in and out of scope is contested.
* RDS (D-S2-2): names and ARNs are scope assertions only (reusable aliases). A change is bound only when the
  record states the immutable ``dbiResourceId`` with an in-scope ``dBInstanceArn`` in its response elements
  (``RDS_BINDING_ASSUMPTION``); otherwise the event is kept with no change. An RDS ARN of the event outside the
  scope contests the binding. Nothing is ever bound by name, by ARN or by matching a listed instance.
* Unresolved references are counted in the adapter (``Stream.refusals["reference_unresolved"]``); they are not
  withheld events, so ``event_unresolved`` stays a count of withheld events only.

Request parameters, response elements, identities, addresses, user agents and error messages never leave the
adapter: the response elements are read for the two RDS fields above and nothing else.
"""

from . import adapter as A
from . import adapter_v3 as V
from . import relationships_stage2 as RL2
from . import specs as S
from . import specs_stage2 as S2

PROTOCOL_VERSION = V.PROTOCOL_VERSION
ADAPTER_ID, ADAPTER_VERSION = "aws-ec2", "0.2.0"
WP4A_ADAPTER_VERSION = "0.1.0"
MAX_HEALTH_CALLS = 50       # PROVISIONAL: DescribeTargetHealth calls per job (one per instance target group)
EC2, ELB, AUTOSCALING, RDS = ("ec2.amazonaws.com", "elasticloadbalancing.amazonaws.com",
                              "autoscaling.amazonaws.com", "rds.amazonaws.com")
# Reviewed lifecycle table: (service, call) -> (type, change); every accepted call supports ``requested`` only.
CHANGE_TABLE = {
    **{(EC2, name): (S.INSTANCE, change) for name, change in V.CHANGE_TABLE.items()},
    (ELB, "CreateLoadBalancer"): (S2.LOAD_BALANCER, "added"),
    (ELB, "DeleteLoadBalancer"): (S2.LOAD_BALANCER, "deleted"),
    (ELB, "ModifyLoadBalancerAttributes"): (S2.LOAD_BALANCER, "modified"),
    (ELB, "SetSecurityGroups"): (S2.LOAD_BALANCER, "modified"),
    (ELB, "SetSubnets"): (S2.LOAD_BALANCER, "modified"),
    (ELB, "CreateTargetGroup"): (S2.TARGET_GROUP, "added"),
    (ELB, "DeleteTargetGroup"): (S2.TARGET_GROUP, "deleted"),
    (ELB, "ModifyTargetGroup"): (S2.TARGET_GROUP, "modified"),
    (ELB, "RegisterTargets"): (S2.TARGET_GROUP, "modified"),
    (ELB, "DeregisterTargets"): (S2.TARGET_GROUP, "modified"),
    (AUTOSCALING, "CreateAutoScalingGroup"): (S2.ASG, "added"),
    (AUTOSCALING, "DeleteAutoScalingGroup"): (S2.ASG, "deleted"),
    (AUTOSCALING, "UpdateAutoScalingGroup"): (S2.ASG, "modified"),
    (AUTOSCALING, "SetDesiredCapacity"): (S2.ASG, "modified"),
    (RDS, "CreateDBInstance"): (S2.DB_INSTANCE, "added"),
    (RDS, "DeleteDBInstance"): (S2.DB_INSTANCE, "deleted"),
    (RDS, "ModifyDBInstance"): (S2.DB_INSTANCE, "modified"),
    (RDS, "RebootDBInstance"): (S2.DB_INSTANCE, "modified"),
    (RDS, "StartDBInstance"): (S2.DB_INSTANCE, "modified"),
    (RDS, "StopDBInstance"): (S2.DB_INSTANCE, "modified"),
}
SERVICES = (AUTOSCALING, EC2, ELB, RDS)
MUTATING = frozenset(name for _service, name in CHANGE_TABLE)
EFFECT = V.EFFECT
SERVICE_TYPES = {EC2: (S.INSTANCE,), ELB: (S2.LOAD_BALANCER, S2.TARGET_GROUP), AUTOSCALING: (S2.ASG,),
                 RDS: (S2.DB_INSTANCE,)}
CLOUDTRAIL_TYPES = {"AWS::ElasticLoadBalancingV2::LoadBalancer": S2.LOAD_BALANCER,
                    "AWS::ElasticLoadBalancingV2::TargetGroup": S2.TARGET_GROUP,
                    "AWS::AutoScaling::AutoScalingGroup": S2.ASG, "AWS::RDS::DBInstance": S2.DB_INSTANCE}
RDS_BINDING_ASSUMPTION = ("synthetic: an accepted RDS call's CloudTrail record states the instance's dbiResourceId "
                          "and dBInstanceArn in its response elements")
_SKIP = A._SKIP


class Caller(V.Caller):
    """The WP4-A caller over the Stage 2 catalogue (the EC2 reads plus exactly the five Stage 2 reads)."""

    CATALOGUE = S2.READ_OPERATIONS


class Context(V.Context):
    """The parts of a Stage 2 job this adapter uses, checked before any request is made.

    The class attributes are one exact version's closed configuration: a later version's subclass names its own
    protocol pair, reviewed types, order, caller catalogue and excluded-item codes. The Stage 2 values are pinned
    by its output baseline."""

    PROTOCOL, VERSION, LABEL = PROTOCOL_VERSION, ADAPTER_VERSION, "Stage 2"  # one exact pair per subclass
    SPECS, ORDER, EXCLUDED_CODES, CALLER = S2.SPECS, S2.ORDER, S2.EXCLUDED_CODES, Caller

    def __init__(self, job):  # noqa: C901 - one linear checklist
        if not isinstance(job, dict) or job.get("contract_version") != self.PROTOCOL or job.get("kind") != "job":
            raise ValueError(f"not a {self.PROTOCOL} job")
        if (job.get("adapter_id"), job.get("adapter_version")) != (ADAPTER_ID, self.VERSION):
            raise ValueError(f"not a {self.LABEL} job (adapter version {self.VERSION})")
        if job.get("actor_policy") != V.ACTOR_POLICY:
            raise ValueError("restricted-1: only the withhold actor policy is supported")
        scope, types, ops = job.get("scope"), job.get("resource_types"), job.get("operations")
        if job.get("acquisition_scope") != "cluster" or job.get("sub_scopes") != [] or job.get("mode") not in \
                ("scan", "watch") or not isinstance(scope, list) or len(scope) != 2:
            raise ValueError("an AWS job is one account and one region, without sub-scopes")
        self.account, self.region = scope
        self.partition = job.get("partition")
        if S.text(self.account, S.ACCOUNT) is None or S.text(self.region, S.REGION) is None or \
                S.text(self.partition, S2.PARTITION) is None:
            raise ValueError("job scope is not an AWS partition, account and region")
        self.scope = S2.Scope(self.partition, self.account, self.region)
        if not isinstance(types, list) or not types or not all(isinstance(t, str) and t in self.SPECS for t in types):
            raise ValueError("job names a type this adapter does not support")
        if not isinstance(ops, list) or not all(isinstance(o, str) for o in ops):
            raise ValueError("job operations are malformed")
        if any(self.SPECS[t].list_operation not in ops for t in types):
            raise ValueError("every requested type needs its listing operation")
        self.types = frozenset(types)
        self.caps = {t: set() for t in types}
        for item in job.get("requested_capabilities") or ():
            t, cap = (item.get("type"), item.get("capability")) if isinstance(item, dict) else (None, None)
            if t not in self.caps or cap not in V.CAPABILITIES:
                raise ValueError("requested capability is outside the job")
            self.caps[t].add(cap)
        if any("inventory" not in caps for caps in self.caps.values()):
            raise ValueError("every type needs the inventory capability")
        self.health = "health" in self.caps.get(S.INSTANCE, set())
        if self.health and S.STATUS_OPERATION not in ops:
            raise ValueError("health is requested without its status operation")
        self.members = "relationships" in self.caps.get(S2.TARGET_GROUP, set())
        if self.members and S2.TARGET_HEALTH_OPERATION not in ops:
            raise ValueError("target-group relationships need the target health operation")
        self.change_types = frozenset(t for t, caps in self.caps.items() if "changes" in caps)
        self.changes = bool(self.change_types)
        self.start_us = self.end_us = None
        if self.changes:
            window = job.get("time_window")
            if job["mode"] != "watch" or S.EVENT_SOURCE not in ops or not isinstance(window, dict):
                raise ValueError("changes need a watch job with the event source and a time window")
            start, end = (S.parse_timestamp(window.get(k)) for k in ("start_raw", "end_raw"))
            if start is None or end is None or start.micros >= end.micros:
                raise ValueError("time window is not two supported UTC timestamps, start before end")
            self.start_us, self.end_us = start.micros, end.micros + end.unit - 1
        self.contested = set()
        self.refusals = {k: 0 for k in V.REFUSAL_CODES}

    def project(self, type_key, item):
        """The reviewed projection of one listed item (``specs_stage2``), or ``S.ItemInvalid``. A version may
        narrow it (the 0.4 path keeps an absent reference list absent); the Stage 2 0.3 projection is unchanged."""
        return S2.PROJECTORS[type_key](item, self.scope)

    def relationship_gaps(self, stream):
        """Extra gap reasons on ``stream``'s relationships unit. None in Stage 2 0.3 (the 0.4 path adds one for
        an absent reference list)."""
        return []

    def list_subject(self, spec):
        """The transport subject of a type's listing request, or ``None`` (every Stage 2 listing)."""
        return None


def _exclude(stream, code):
    """An item of a kind outside the reviewed subset (an excluded or unknown RDS engine): never projected, counted,
    and the listing is not complete (``resource_type_unsupported``, not ``invalid_response``)."""
    stream.counts["refused"] += 1
    stream.refusals[code] = stream.refusals.get(code, 0) + 1
    stream.gap("resource_type_unsupported")


def _list(caller, spec, stream, ctx):
    pages = caller.pages(spec.list_operation, stream, spec.items_field, spec.token_field, ctx.list_subject(spec))
    if pages is None:
        return
    for page in pages:
        for item in page:
            if not isinstance(item, dict):
                stream.refuse("item_invalid")
                continue
            try:
                native = ctx.project(spec.type_key, item)
            except S.ItemInvalid as exc:
                if exc.code in ctx.EXCLUDED_CODES:
                    _exclude(stream, exc.code)
                else:
                    stream.refuse(exc.code)
                continue
            stream.counts["fields_dropped"] += A._dropped(item, native)
            stream.accept(native[spec.id_field], native)
    stream.listed = True


def _members(caller, groups, members):
    """Instance members of the listed target groups (``DescribeTargetHealth``), bounded per job. Every reduction
    is a gap on ``members``, which only target-group relationships read."""
    calls = 0
    for arn in sorted(groups.items):
        native = groups.items[arn]
        if native["TargetType"] != "instance":
            members.gap("resource_type_unsupported")  # IP, Lambda and ALB targets are withheld, never projected
            continue
        if calls >= MAX_HEALTH_CALLS:
            members.gap("limit_reached")
            continue
        calls += 1
        pages = caller.pages(S2.TARGET_HEALTH_OPERATION, members, "TargetHealthDescriptions", None, arn)
        if pages is None:
            continue  # the typed gap is recorded; the group keeps no Targets
        seen = {}
        for entry in pages[0]:
            try:
                target = S2.project_target(entry)
            except S.ItemInvalid as exc:
                members.refuse(exc.code)  # withheld target: invalid_response
                continue
            key = (target["Id"], target.get("Port", 0))
            if key not in seen:
                seen[key] = target
            elif seen[key] is None or seen[key] != target:
                seen[key] = None
                members.gap("invalid_response")
            else:
                members.counts["duplicates"] += 1
        targets = sorted((t for t in seen.values() if t is not None), key=lambda t: (t["Id"], t.get("Port", 0)))
        if len(targets) >= S2.MAX_TARGETS:  # at the bound a full list cannot be told from a truncated one (B-2)
            targets = targets[:S2.MAX_TARGETS]
            members.gap("limit_reached")
        native["Targets"] = targets


# --------------------------------------------------------------------------------------------- events

def _scoped_refs(entry, record, ctx, service):
    """``{type: (in-scope ARNs, out-of-scope (scope, ARN) pairs, name count)}`` of an ELBv2, Auto Scaling or RDS
    event, from the outer ``Resources`` and the embedded record's optional ``resources``; or ``S.ItemInvalid``."""
    resources, embedded = entry.get("Resources", []), record.get("resources")
    if not isinstance(resources, list) or not (embedded is None or isinstance(embedded, list)):
        A._reject("event_resources_invalid")
    found = {t: (set(), 0) for t in SERVICE_TYPES[service]}
    for res in resources:
        if not isinstance(res, dict):
            A._reject("event_resources_invalid")
        t = CLOUDTRAIL_TYPES.get(res.get("ResourceType"))
        if t not in found:
            continue
        value = res.get("ResourceName")
        if not isinstance(value, str) or not value:
            A._reject("event_resources_invalid")
        if not value.startswith("arn:"):
            refs, names = found[t]
            found[t] = (refs, names + 1)  # a name: never resolved (names are not identities)
            continue
        scope = S2.arn_scope(value, t)
        if scope is None:
            A._reject("event_resource_id_invalid")
        found[t][0].add((scope, value))
    for res in embedded or ():
        if not isinstance(res, dict):
            A._reject("event_resources_invalid")
        t = CLOUDTRAIL_TYPES.get(res.get("type"))
        if t not in found:
            continue
        scope = S2.arn_scope(res.get("ARN"), t)
        if scope is None:
            A._reject("event_resource_id_invalid")
        owner = res.get("accountId", scope[2])
        if S.text(owner, S.ACCOUNT) is None:
            A._reject("event_resources_invalid")
        found[t][0].add((scope, res["ARN"]))
        if owner != scope[2]:
            found[t][0].add(((scope[0], scope[1], owner), res["ARN"]))  # the stated owner disagrees with the ARN
    home = (ctx.partition, ctx.region, ctx.account)
    return {t: ({arn for sc, arn in refs if sc == home}, {(sc, arn) for sc, arn in refs if sc != home}, names)
            for t, (refs, names) in found.items()}


def _rds_identity(record, ctx):
    """``(dbiResourceId or None, out-of-scope pair or None)`` from the record's response elements (D-S2-2)."""
    response = record.get("responseElements")
    if response is None:
        return None, None
    if not isinstance(response, dict):
        A._reject("event_resources_invalid")
    dbi, arn = response.get("dbiResourceId"), response.get("dBInstanceArn")
    if dbi is None:
        return None, None
    if S.text(dbi, S2.DBI_RESOURCE_ID) is None:
        A._reject("event_resource_id_invalid")
    if arn is None:
        return None, None  # no scope assertion: not bound
    scope = S2.arn_scope(arn, S2.DB_INSTANCE)
    if scope is None:
        A._reject("event_resource_id_invalid")
    if scope != (ctx.partition, ctx.region, ctx.account):
        return None, (scope, arn)
    return dbi, None


def _references(service, entry, record, ctx):
    """``((type, resolved, out_of_scope, contested, unresolved), ...)`` of an accepted event (sorted, hashable)."""
    if service == EC2:
        inside, outside, contested = V._references(entry, record, ctx)
        return ((S.INSTANCE, inside, outside, contested, 0),)
    refs = _scoped_refs(entry, record, ctx, service)
    out = []
    for t in sorted(refs):
        inside, outside, names = refs[t]
        if t == S2.DB_INSTANCE:
            dbi, foreign = _rds_identity(record, ctx)
            if foreign is not None:
                outside = outside | {foreign}
            # ARNs and names only assert scope; a binding is contested by any RDS ARN of the event elsewhere.
            resolved = {dbi} if dbi is not None else set()
            contested = resolved if outside else set()
            unresolved = names + len(inside) if dbi is None else 0
            out.append((t, tuple(sorted(resolved - contested)), tuple(sorted(outside)), tuple(sorted(contested)),
                        unresolved))
            continue
        contested = inside & {arn for _sc, arn in outside}
        out.append((t, tuple(sorted(inside - contested)), tuple(sorted(outside)), tuple(sorted(contested)), names))
    return tuple(out)


def project_event(entry, ctx):
    """The projected content of one ``LookupEvents`` entry, ``_SKIP`` for an entry outside the reviewed projection
    or the requested change types, or ``S.ItemInvalid(code)``. Every AWS-GPT-001 to 004 check runs first."""
    event_id, name, when, record = A.consistent_record(entry, ctx.account, ctx.region, ctx.start_us, ctx.end_us,
                                                       sources=SERVICES, mutating=MUTATING)
    service = entry["EventSource"]
    mapped = CHANGE_TABLE.get((service, name))
    if record["readOnly"] or record["eventType"] != "AwsApiCall" or mapped is None or \
            mapped[0] not in ctx.change_types:
        return _SKIP
    failed = record.get("errorCode") is not None
    refs = () if failed else _references(service, entry, record, ctx)
    content = (service, name, entry["EventTime"], "failed" if failed else "accepted", V._availability(record), refs)
    return {"id": event_id, "micros": when.micros, "content": content, "actor_dropped": "userIdentity" in record}


def _lookup(caller, stream, ctx):
    """As ``adapter_v3._lookup`` (WP4A-GPT-002 delivery preservation), over the Stage 2 projection."""
    stream.gap("continuity_gap")
    pages = caller.pages(S.EVENT_SOURCE, stream, "Events")
    if pages is None:
        return None
    copies, previous = {}, None
    for page_no, (page, (lower, upper)) in enumerate(zip(pages, caller.brackets[S.EVENT_SOURCE]), 1):
        for position, entry in enumerate(page):
            try:
                parsed = project_event(entry, ctx)
            except S.ItemInvalid as exc:
                stream.refuse(exc.code)
                ctx.refusals[V.refusal_code(exc.code)] += 1
                continue
            if parsed is _SKIP:
                continue
            if previous is not None and parsed["micros"] > previous:
                stream.counts["ordering_anomalies"] += 1
            previous = parsed["micros"]
            copies.setdefault(parsed["id"], []).append(((page_no, position, lower, upper), parsed))
    accepted = []
    for event_id in sorted(copies):
        group = copies[event_id]
        if len({p["content"] for _d, p in group}) > 1:
            ctx.refusals["event_conflicting_duplicate"] += len(group)
            stream.counts["refused"] += len(group)
            stream.gap("invalid_response")
            continue
        stream.counts["duplicates"] += len(group) - 1
        parsed = group[0][1]
        for t, _resolved, outside, contested, unresolved in parsed["content"][5]:
            ctx.refusals["event_resource_out_of_scope"] += len(outside)  # once per provider event
            if contested:
                ctx.contested.add(t)
            if unresolved:
                stream.refusals["reference_unresolved"] = stream.refusals.get("reference_unresolved", 0) + unresolved
        stream.counts["fields_dropped"] += 1 if parsed["actor_dropped"] else 0
        accepted.append((sorted(d for d, _p in group), parsed))
    accepted.sort(key=lambda a: (a[1]["micros"], a[1]["id"]))
    return accepted


# --------------------------------------------------------------------------------------------- acquisition

def acquire(job, transport, clock, sleep):
    """Acquire one Stage 2 job. ``clock()`` returns milliseconds; ``sleep(ms)`` waits (both injected)."""
    return _acquire(job, transport, clock, sleep, Context, _stage2_edges)


def _stage2_edges(objects, ctx):
    return RL2.derive(objects)


def _acquire(job, transport, clock, sleep, context, derive):
    """The Stage 2 acquisition for one exact (protocol, adapter version) pair: ``context`` checks the job and
    ``derive(objects, ctx)`` is that pair's relationship rule. Requests and projections are identical."""
    ctx = context(job)
    start = clock()
    budget = max(1, job["limits"]["max_runtime_ms"] - A.RUNTIME_MARGIN_MS)
    caller = ctx.CALLER(job, transport, clock, sleep, start + budget)
    streams = ctx.streams = [A.Stream(t) for t in ctx.ORDER if t in ctx.types]  # kept for a version's edge rule
    health, history, members = A.Stream(S.INSTANCE), A.Stream(S.INSTANCE), A.Stream(S2.TARGET_GROUP)
    for stream in streams:
        t = stream.type_key
        if clock() >= start + budget:
            stream.gap("timeout")
            continue
        if t == S.INSTANCE:
            A._list_instances(caller, S.SPECS[t], stream, ctx.account, ctx.region)
            if stream.listed and ctx.health:
                health.items = stream.items
                A._health(caller, health)
        elif t in S.SPECS:
            A._list_network(caller, S.SPECS[t], stream, ctx.account, ctx.region)
        else:
            _list(caller, ctx.SPECS[t], stream, ctx)
            if t == S2.TARGET_GROUP and stream.listed and ctx.members:
                _members(caller, stream, members)
    events = None
    if ctx.changes:
        window = min(job["watch_window_ms"], max(0, start + budget - clock()))
        sleep(window)
        events = _lookup(caller, history, ctx)
    return _assemble(job, ctx, caller, streams, health, history, members, events, derive)


def _coverage(ctx, caller, streams, health, history, members, resources, edge_cut, events, changes_dropped):
    coverage, gaps = [], []

    def report(t, cap, outcome, basis, reasons):
        coverage.append(V._unit(t, cap, outcome, basis))
        gaps.extend({"type": t, "sub_scope": None, "capability": cap, "reason": r} for r in reasons)

    for stream in streams:
        t, caps, listed = stream.type_key, ctx.caps[stream.type_key], stream.listed
        reasons = list(stream.gaps)
        report(t, "inventory", *V._scanned(listed, reasons), reasons)
        if "relationships" in caps:
            rel = V._merge(reasons, members.gaps if t == S2.TARGET_GROUP else [],
                           ["limit_reached"] if edge_cut else [], ctx.relationship_gaps(stream))
            report(t, "relationships", *V._scanned(listed, rel), rel)
        if "health" in caps:
            if t != S.INSTANCE:
                report(t, "health", "unsupported", "none", [])
            else:
                hr = V._merge(reasons, health.gaps)
                if not listed or not caller.completed.get(S.STATUS_OPERATION):
                    report(t, "health", "unknown", "none", hr or ["adapter_error"])
                else:
                    unread = any(r["native"]["StatusChecks"] == V._UNREAD for r in resources
                                 if r["type"] == S.INSTANCE)
                    hr = V._merge(hr, ["invalid_response"] if unread else [])
                    report(t, "health", *V._scanned(True, hr), hr)
        if "changes" in caps and t not in ctx.change_types:  # declared without operations (no Stage 2 type)
            report(t, "changes", "unsupported", "none", [])
        elif "changes" in caps:
            cr = V._merge(history.gaps, ["invalid_response"] if t in ctx.contested else [],
                          ["limit_reached"] if changes_dropped else [])
            if events is None or changes_dropped:
                report(t, "changes", "unknown", "none", cr)
            else:
                report(t, "changes", "partial", "query_window", cr)
    return coverage, gaps


def _event_doc(key, delivery, parsed, ctx):
    doc = V._event_doc(key, delivery, {"id": parsed["id"], "content": parsed["content"][1:5]}, ctx)
    doc["api"]["service"] = parsed["content"][0]
    return doc


def _change(operation, key, type_key, ident, change, effect, sequence):
    return {"type": type_key, "operation": operation, "event_key": key, "change": change, "effect": effect,
            "basis": "observed", "segment": 0, "sequence": sequence, "state_version": None,
            "native": {S2.SPECS[type_key].id_field: ident}}


def _history(ctx, history, events, resources, max_resources):
    """As ``adapter_v3._history``: whole units in order, then repeated deliveries; every change cites a kept
    event; any reduction adds ``limit_reached``."""
    units = []
    for deliveries, parsed in events or ():
        service, name, outcome = parsed["content"][0], parsed["content"][1], parsed["content"][3]
        mapped_type, change = CHANGE_TABLE[(service, name)]
        claims = [] if outcome != "accepted" else [
            (S.EVENT_SOURCE, t, ident, change, EFFECT)
            for t, resolved, _out, _contested, _unresolved in parsed["content"][5] if t == mapped_type
            for ident in resolved]
        units.append((deliveries, parsed, claims))
    if S.INSTANCE in ctx.change_types:
        listing = S.SPECS[S.INSTANCE].list_operation
        for r in resources:
            if r["type"] == S.INSTANCE and r["native"]["State"] == V.TERMINATED:
                units.append((None, None, [(listing, S.INSTANCE, r["native"]["InstanceId"], "deleted",
                                            "observed_state")]))
    event_cap = min(A.MAX_EVENTS, max_resources)
    kept, n_events, n_changes = [], 0, 0
    for deliveries, parsed, claims in units:
        if n_events + (deliveries is not None) > event_cap or n_changes + len(claims) > max_resources:
            history.gap("limit_reached")
            break
        kept.append([deliveries[:1] if deliveries else None, deliveries, parsed, claims])
        n_events += deliveries is not None
        n_changes += len(claims)
    for unit in kept:
        if unit[1] is None or len(unit[1]) == 1:
            continue
        room = max(0, event_cap - n_events)
        extra = unit[1][1:room + 1]
        if len(extra) < len(unit[1]) - 1:
            history.gap("limit_reached")
        unit[0] = unit[0] + extra
        n_events += len(extra)
    docs, changes, sequence = [], [], 0
    for chosen, _all, parsed, claims in kept:
        key = None
        for delivery in chosen or ():
            docs.append(_event_doc(f"e{len(docs) + 1}", delivery, parsed, ctx))
            key = key or docs[-1]["event_key"]
        for operation, type_key, ident, change, effect in claims:
            sequence += 1
            changes.append(_change(operation, key, type_key, ident, change, effect, sequence))
    return docs, changes


def _assemble(job, ctx, caller, streams, health, history, members, events, derive):
    max_resources = job["limits"]["max_resources"]
    resources, diag = [], {k: 0 for k in A.DIAGNOSTICS}
    for stream in streams:
        spec = ctx.SPECS[stream.type_key]
        cap = min(spec.max_items, max_resources - len(resources))
        ids = sorted(stream.items)
        if len(ids) > cap:
            ids = ids[:max(0, cap)]
            stream.gap("limit_reached")
        resources.extend({"type": stream.type_key, "operation": spec.list_operation, "native": stream.items[i]}
                         for i in ids)
    for stream in streams + [health, history, members]:
        for key in ("duplicates", "fields_dropped", "list_restarts", "ordering_anomalies"):
            diag[key] += stream.counts[key]
        diag["retry_after_ms"] = max(diag["retry_after_ms"], stream.retry_after_ms)
    related = {t for t in ctx.types if "relationships" in ctx.caps[t]}
    edges = [e for e in derive([(r["type"], r["native"]) for r in resources], ctx) if e["source"]["type"] in related]
    edge_cut = len(edges) > 8 * max_resources
    edges = edges[:8 * max_resources]
    docs, changes = _history(ctx, history, events, resources, max_resources)

    def build(docs, changes, dropped):
        coverage, gaps = _coverage(ctx, caller, streams, health, history, members, resources, edge_cut, events,
                                   dropped)
        evidence = resources or docs or changes or edges
        if not gaps and all(c["outcome"] in ("complete", "unsupported") for c in coverage):
            status = "complete" if all(c["outcome"] == "complete" for c in coverage) else "partial"
        elif not evidence and all(c["outcome"] in ("unknown", "unsupported") for c in coverage):
            status, coverage = "failed", []
        else:
            status = "partial"
        return V._envelope(job, ctx, status, resources, coverage, gaps, changes, edges, diag, docs)

    doc = build(docs, changes, False)
    limit = job["limits"]["max_output_bytes"]
    if len(A.encode(doc)) > limit and (docs or changes):
        doc = build([], [], True)
    if len(A.encode(doc)) > limit:
        doc = V.failed(job, ctx, "limit_reached")
        doc["diagnostics"] = diag
    return doc


def acquire_selected(job, transport, clock, sleep):
    """Explicit, exact selection by protocol and adapter version (in-process only; not used by the runtime)."""
    version = job.get("contract_version") if isinstance(job, dict) else None
    if version == A.PROTOCOL_VERSION:
        return A.acquire(job, transport, clock, sleep)
    if version == PROTOCOL_VERSION and job.get("adapter_version") == WP4A_ADAPTER_VERSION:
        return V.acquire(job, transport, clock, sleep)
    if version == PROTOCOL_VERSION and job.get("adapter_version") == ADAPTER_VERSION:
        return acquire(job, transport, clock, sleep)
    raise ValueError("unsupported protocol or adapter version")


encode = A.encode
