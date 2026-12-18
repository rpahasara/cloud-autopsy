"""WP4-A: the synthetic AWS EC2 adapter's restricted ``ca-adapter-protocol/0.3`` output (``restricted-1``).

Synthetic fixtures and deterministic doubles only: no AWS account, SDK, endpoint or credential. Every 0.3
result is produced in-process by ``aws_adapter.adapter_v3`` and accepted or refused by the integrated host
validator ``core.protocol_v3`` with a profile bound to the trusted binding. Expected outcomes come from
``docs/architecture/protocol-0.3`` (specification, reconciliation, p2-coverage, conformance-vectors,
wp4a-proposal), not from implementation output.

Protocol 0.2 byte identity is checked against digests captured on ``main`` ``0d2e0b6`` *before* any WP4-A
change (``V02_BASELINE``); the test never regenerates them from the changed implementation.
"""

import ast
import contextlib
import hashlib
import io
import itertools
import json
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for extra in (REPO / "src", REPO / "tools"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import aws_fixtures as AF  # noqa: E402
from cloud_autopsy.app import aws_profile as AP  # noqa: E402
from cloud_autopsy.app import aws_profile_v3 as AV  # noqa: E402
from cloud_autopsy.contracts import timeinterval as TI  # noqa: E402
from cloud_autopsy.core import errors as E  # noqa: E402
from cloud_autopsy.core import identity as I  # noqa: E402
from cloud_autopsy.core import protocol as P1  # noqa: E402
from cloud_autopsy.core import protocol_v2 as P2  # noqa: E402
from cloud_autopsy.core import protocol_v3 as P3  # noqa: E402
from cloud_autopsy.worker import runtime as RT  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import adapter as A  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import adapter_v3 as V  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import specs as S  # noqa: E402
from cloud_autopsy.worker.adapters.aws_adapter import transport as T  # noqa: E402

TENANT = "11111111-1111-4111-8111-111111111111"
BINDING_ID = "22222222-2222-4222-8222-222222222222"
JOB_ID = "33333333-3333-4333-8333-333333333333"
OTHER_JOB = "44444444-4444-4444-8444-444444444444"
ACCOUNT, OTHER, REGION = AF.ACCOUNT, AF.OTHER, AF.REGION
I1, I2, I3, I4 = AF.I1, AF.I2, AF.I3, AF.I4
REGISTRY = AP.load_registry()
MANIFEST2 = AP.load_manifest(REGISTRY)
MANIFEST3 = AV.load_manifest(REGISTRY)
ALL = tuple(sorted(S.SPECS))
LIST = S.SPECS[S.INSTANCE].list_operation
WINDOW = {"start_raw": "2026-01-01T00:00:00Z", "end_raw": "2026-01-01T00:01:00Z"}
LIMITS = {"max_resources": 2000, "max_output_bytes": 1_048_576, "max_runtime_ms": 120_000}
INSTANCE_KEY = "instance"


def binding(account=ACCOUNT, region=REGION):
    return I.Binding(TENANT, BINDING_ID, "aws", "aws", (account, region), frozenset())


def ops_for(types, mode, health=True):
    ops = {S.SPECS[t].list_operation for t in types}
    if S.INSTANCE in types:
        if health:
            ops.add(S.STATUS_OPERATION)
        if mode == "watch":
            ops.add(S.EVENT_SOURCE)
    return sorted(ops)


def caps_for(types, mode, health=True, relationships=True):
    out = []
    for t in sorted(types):
        for cap in sorted(MANIFEST3.capabilities[t]):
            if (cap == "changes" and mode != "watch") or (cap == "health" and not health) or \
                    (cap == "relationships" and not relationships):
                continue
            out.append({"type": t, "capability": cap})
    return out


def job3(types=ALL, mode="watch", health=True, relationships=True, window=WINDOW, limits=None, job_id=JOB_ID,
         watch_ms=20_000):
    b = binding()
    events = mode == "watch" and S.INSTANCE in types
    return P3.authorize_job(MANIFEST3, REGISTRY, b, job_id, list(types), ops_for(types, mode, health),
                            caps_for(types, mode, health, relationships), (), limits,
                            acquisition_scope="cluster", mode=mode, watch_window_ms=watch_ms if events else 0,
                            grant=P2.ClusterGrant(b.tenant_id, b.binding_id, frozenset(types)),
                            time_window=window if events else None)


def job2(types=ALL, mode="scan", health=True, window=0, limits=None):
    b = binding()
    return P2.authorize_job(MANIFEST2, REGISTRY, b, JOB_ID, types, ops_for(types, mode, health), (), limits=limits,
                            acquisition_scope="cluster", mode=mode, watch_window_ms=window,
                            grant=P2.ClusterGrant(b.tenant_id, b.binding_id, frozenset(types)))


def fixture(source):
    return source if isinstance(source, dict) else AF.SCENARIOS[source]()


def produce(source, document, fn=None):
    clock = T.FakeClock()
    tr = T.FixtureTransport(fixture(source), clock)
    return (fn or V.acquire)(document, tr, clock, clock.sleep), tr


def run3(source, j=None):
    """Adapter 0.3 in-process, then the integrated host validator with a profile bound to the binding."""
    j = j or job3()
    doc, tr = produce(source, j.document)
    raw = V.encode(doc)
    b = binding()
    return P3.decode_result(raw, j, MANIFEST3, REGISTRY, b, AV.PROFILE.for_binding(b)), doc, raw, tr


def validate3(doc, j):
    b = binding()
    return P3.validate_result(json.loads(json.dumps(doc)), j, MANIFEST3, REGISTRY, b, AV.PROFILE.for_binding(b))


def refusal(fn, *args):
    try:
        fn(*args)
    except E.PlatformError as exc:
        return exc
    return None


def guid(n):
    return f"{n:08x}-0000-4000-8000-{n:012x}"


def ev(n, name="StopInstances", when="2026-01-01T00:00:10.000Z", ids=(I1,), **kw):
    return AF.event(guid(n), name, when, list(ids), **kw)


def fx(*pages, instances=None, statuses=None, extra=None):
    """Standard network and instance listings plus ``LookupEvents`` pages (``NextToken`` chained)."""
    responses = {**AF.network(), **AF.instances_paged()}
    if instances is not None:
        responses["ec2:DescribeInstances"] = [AF.ok({"Reservations": [AF.reservation(instances)]})]
        responses.pop("ec2:DescribeInstances#page-2")
    if statuses is not None:
        responses["ec2:DescribeInstanceStatus"] = [AF.ok({"InstanceStatuses": statuses})]
    for i, page in enumerate(pages):
        body = {"Events": list(page)}
        if i + 1 < len(pages):
            body["NextToken"] = f"ct{i + 2}"
        responses["cloudtrail:LookupEvents" + (f"#ct{i + 1}" if i else "")] = [AF.ok(body)]
    responses.update(extra or {})
    return AF.doc("wp4a", "WP4-A synthetic scenario built by the test", responses)


def units(acc):
    return {(t.rsplit(".", 1)[1], cap): (outcome, basis) for t, _s, cap, outcome, basis in acc.coverage}


def gapset(acc):
    return {(t.rsplit(".", 1)[1] if t else None, cap, reason) for t, _s, cap, reason in acc.gaps}


def calls(acc):
    return sorted((e.record["api"]["name"], e.record["api"]["outcome"]) for e in acc.events)


def claims(acc):
    return sorted((c.native["InstanceId"], c.change, c.effect) for c in acc.changes)


def strings(value):
    """Every string (keys and values) of a decoded document: field-aware leak checks (issue #67)."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from strings(v)


V02_BASELINE = {
    "api_unavailable/scan-all": "ed5d2c94fa204444a0154cd132b35f7aa23718a21586fbc079dc78186b07107a",
    "api_unavailable/scan-all-nohealth": "ed5d2c94fa204444a0154cd132b35f7aa23718a21586fbc079dc78186b07107a",
    "api_unavailable/scan-limit-resources": "ed5d2c94fa204444a0154cd132b35f7aa23718a21586fbc079dc78186b07107a",
    "api_unavailable/watch-all": "eac7708d19a326366c7f28cc6ca72f0cb76efaf1c856f2d303f131ebf508b40e",
    "api_unavailable/watch-instance": "f84283c0d2f0e600fe4358022ae6adc5a1e0a5aba788b526f5339d500a2d3c00",
    "api_unavailable/watch-limit-bytes": "eac7708d19a326366c7f28cc6ca72f0cb76efaf1c856f2d303f131ebf508b40e",
    "api_unavailable/watch-limit-runtime": "1b22f7dea75183149b8399e83c76f17ed122bed8952bfabb88de6a1eb47950c9",
    "health_denied/scan-all": "5abac69c84654fc29c1d41ec23af9d8a8fc9a5df0df58658a6e08af8471d6498",
    "health_denied/scan-all-nohealth": "d84d1a3d0597052b84633b4c18f1a55f494654c4dd3379a8294529abc53fa932",
    "health_denied/scan-limit-resources": "4402650b4981c2cc9b5eccc7d67ce8e6cde0cb117575cfe108191150be82ea0d",
    "health_denied/watch-all": "22ed78bf087f12cef3b0187f19b0e68be51fd16668590b6fe08d306de87e9df4",
    "health_denied/watch-instance": "b04bdae899c947e28c58a533f2d3cf8db1fec676ddd80f573ca1f64011f1aa5e",
    "health_denied/watch-limit-bytes": "b43bd4d2ed3a6b6ef03b604a31bda1c46abd3f1af6e4c64f2ad675a9f5e3f1d3",
    "health_denied/watch-limit-runtime": "08c575a6a1131728c6a91ff266755bf186605533d95df94f9cfc22a4d4de9675",
    "invalid_items/scan-all": "d6c1d411774fa1f673c50a482728b31aa5c0dbf25b5725bf1c8ca598f14bbb5c",
    "invalid_items/scan-all-nohealth": "37ab6070a9f1f32e2c5ed18a16214816a525944ffa6e34e5b15aef0d9e848094",
    "invalid_items/scan-limit-resources": "d6c1d411774fa1f673c50a482728b31aa5c0dbf25b5725bf1c8ca598f14bbb5c",
    "invalid_items/watch-all": "135e5a358cd8381d8b816969787232322b09fcca50ffaaadefa7417e02a23ef5",
    "invalid_items/watch-instance": "9fe6490d96808984ef77de59691a673b31801998245d82f3d3935217cd082a9e",
    "invalid_items/watch-limit-bytes": "135e5a358cd8381d8b816969787232322b09fcca50ffaaadefa7417e02a23ef5",
    "invalid_items/watch-limit-runtime": "aa6c30878452bd5d1b0d33144d9af60f9052dfdec7df388138dcf9ef51b26535",
    "inventory/scan-all": "310fd6acb01eafbc004a0f056db08e29e1b37c9a808b712e7741ef05caff614b",
    "inventory/scan-all-nohealth": "d84d1a3d0597052b84633b4c18f1a55f494654c4dd3379a8294529abc53fa932",
    "inventory/scan-limit-resources": "915313a1337970d146a7ab794be25d0ded881cd9d6044daa7e089e75cc7d8e87",
    "inventory/watch-all": "97f100b5fa1d6814d14a1792d81ca4f180c7d85feefa2acb043343678c54e695",
    "inventory/watch-instance": "3b73e85472d61f781393a09e40e023f2a58619e5fcf4115f0dce0affd3506638",
    "inventory/watch-limit-bytes": "b43bd4d2ed3a6b6ef03b604a31bda1c46abd3f1af6e4c64f2ad675a9f5e3f1d3",
    "inventory/watch-limit-runtime": "1099c555bcc885e06e8c36e5ab8c6255f08900d5f91e03d318a8ef8d9f7acd8f",
    "malformed_body/scan-all": "290194d0f01ec2da3ad753e01a89964c2a4538f4e689d162b4d5a30c20df9a84",
    "malformed_body/scan-all-nohealth": "290194d0f01ec2da3ad753e01a89964c2a4538f4e689d162b4d5a30c20df9a84",
    "malformed_body/scan-limit-resources": "290194d0f01ec2da3ad753e01a89964c2a4538f4e689d162b4d5a30c20df9a84",
    "malformed_body/watch-all": "a57c6174c5eac20b266219fd48e0708df9e9d0511db9c90f29dcdf767e3577f2",
    "malformed_body/watch-instance": "f84283c0d2f0e600fe4358022ae6adc5a1e0a5aba788b526f5339d500a2d3c00",
    "malformed_body/watch-limit-bytes": "a57c6174c5eac20b266219fd48e0708df9e9d0511db9c90f29dcdf767e3577f2",
    "malformed_body/watch-limit-runtime": "1c5fb97c46242d59a60720a30f60de4a01d8f6c71e0bb945395ab84ab806547f",
    "oversized_response/scan-all": "82530317e27d380bf1312999e99dcbc5dfd0f2456b3f310a6fd947e30b1e9ee7",
    "oversized_response/scan-all-nohealth": "82530317e27d380bf1312999e99dcbc5dfd0f2456b3f310a6fd947e30b1e9ee7",
    "oversized_response/scan-limit-resources": "82530317e27d380bf1312999e99dcbc5dfd0f2456b3f310a6fd947e30b1e9ee7",
    "oversized_response/watch-all": "e903e3f5617f83b3dbe8db780222b2077b7178653addc25dfa22d4e78ad4e847",
    "oversized_response/watch-instance": "f84283c0d2f0e600fe4358022ae6adc5a1e0a5aba788b526f5339d500a2d3c00",
    "oversized_response/watch-limit-bytes": "e903e3f5617f83b3dbe8db780222b2077b7178653addc25dfa22d4e78ad4e847",
    "oversized_response/watch-limit-runtime": "d8bd4e02520fec95d75d584cde12898c436f34437fafd2c27fa6e2ab709e6aee",
    "partial_permission/scan-all": "5f6522fd71e0577affb838f3338668985f62553934ae9a5a18c465b26b7354c4",
    "partial_permission/scan-all-nohealth": "5f6522fd71e0577affb838f3338668985f62553934ae9a5a18c465b26b7354c4",
    "partial_permission/scan-limit-resources": "cb59d1acd2e9e25eb950c3424a81c74262d6c7022be528c5227b96f08248e03f",
    "partial_permission/watch-all": "4cd205a8dc66aba3bb97c33ba598201a8a727562155e56931923cb6889ed8179",
    "partial_permission/watch-instance": "a1dcedce516ce9d0eb40c0bd72bfc11568f5beff9b22f9312953c084275c4fae",
    "partial_permission/watch-limit-bytes": "4cd205a8dc66aba3bb97c33ba598201a8a727562155e56931923cb6889ed8179",
    "partial_permission/watch-limit-runtime": "1a2f977748d669ffee8b5897026bbbb3dd6fc24a51a176ef6faa35acaa6e9665",
    "permission_denied/scan-all": "418b9cded2910339b00afe9217b1448098006fc294f1e7bff465245fc17b7e36",
    "permission_denied/scan-all-nohealth": "418b9cded2910339b00afe9217b1448098006fc294f1e7bff465245fc17b7e36",
    "permission_denied/scan-limit-resources": "418b9cded2910339b00afe9217b1448098006fc294f1e7bff465245fc17b7e36",
    "permission_denied/watch-all": "ebf530dfa2ae59af8c461d8e52a21f23f62da6a89a6b71f58016eec67248b320",
    "permission_denied/watch-instance": "a1dcedce516ce9d0eb40c0bd72bfc11568f5beff9b22f9312953c084275c4fae",
    "permission_denied/watch-limit-bytes": "ebf530dfa2ae59af8c461d8e52a21f23f62da6a89a6b71f58016eec67248b320",
    "permission_denied/watch-limit-runtime": "e04fe4e984afcfa5e4faaf6a1783b5d404ed4a7a8db3331c2c830a881ada296d",
    "throttled/scan-all": "9c8b433caf2983f0fb7f892eb550a90c42a07a77ca18e62dbcf8e46dddbb03d1",
    "throttled/scan-all-nohealth": "9c8b433caf2983f0fb7f892eb550a90c42a07a77ca18e62dbcf8e46dddbb03d1",
    "throttled/scan-limit-resources": "9c8b433caf2983f0fb7f892eb550a90c42a07a77ca18e62dbcf8e46dddbb03d1",
    "throttled/watch-all": "0ab16fd2cb00cdd381e23dfcede03ffddd64b1bdcfa773e731c7f1e8e636722d",
    "throttled/watch-instance": "f84283c0d2f0e600fe4358022ae6adc5a1e0a5aba788b526f5339d500a2d3c00",
    "throttled/watch-limit-bytes": "0ab16fd2cb00cdd381e23dfcede03ffddd64b1bdcfa773e731c7f1e8e636722d",
    "throttled/watch-limit-runtime": "5176e7610b4fd73c49d7a97c900550ff3a4f37650952511eaa5a4cb7c0ff5d74",
    "throttled_recovers/scan-all": "ad1f6a1f096603b9eea59376ec7e07979bd8f01943e0ecba9ca4fca00a3a5753",
    "throttled_recovers/scan-all-nohealth": "ad1f6a1f096603b9eea59376ec7e07979bd8f01943e0ecba9ca4fca00a3a5753",
    "throttled_recovers/scan-limit-resources": "ad1f6a1f096603b9eea59376ec7e07979bd8f01943e0ecba9ca4fca00a3a5753",
    "throttled_recovers/watch-all": "c9a85451b7c5aa6f028b748fe0617e9021f5b8778e6af2aa91b8fed92cc0e2f1",
    "throttled_recovers/watch-instance": "f84283c0d2f0e600fe4358022ae6adc5a1e0a5aba788b526f5339d500a2d3c00",
    "throttled_recovers/watch-limit-bytes": "c9a85451b7c5aa6f028b748fe0617e9021f5b8778e6af2aa91b8fed92cc0e2f1",
    "throttled_recovers/watch-limit-runtime": "a573a7acd23000f018afb593b81fafe70027336428651bdaf50b930a3ec0f1c0",
    "token_expired/scan-all": "458f0498047c9f24fff0fbe7ceef37129dab8c99d63ecb3810fa6b044a014414",
    "token_expired/scan-all-nohealth": "458f0498047c9f24fff0fbe7ceef37129dab8c99d63ecb3810fa6b044a014414",
    "token_expired/scan-limit-resources": "458f0498047c9f24fff0fbe7ceef37129dab8c99d63ecb3810fa6b044a014414",
    "token_expired/watch-all": "e8191a8fa184ebc7ae610a6029f0092b81e2f24d855d987014fb30e602c8fa17",
    "token_expired/watch-instance": "f84283c0d2f0e600fe4358022ae6adc5a1e0a5aba788b526f5339d500a2d3c00",
    "token_expired/watch-limit-bytes": "e8191a8fa184ebc7ae610a6029f0092b81e2f24d855d987014fb30e602c8fa17",
    "token_expired/watch-limit-runtime": "135b2e958f47d6026fd4e1ba7588de18967bd38711822a29d069b154ba178ac4",
    "token_expired_twice/scan-all": "056f1fa3e6541a3d214be5655bd5678ed442c2db356bc73b580e02ba538ac83c",
    "token_expired_twice/scan-all-nohealth": "056f1fa3e6541a3d214be5655bd5678ed442c2db356bc73b580e02ba538ac83c",
    "token_expired_twice/scan-limit-resources": "056f1fa3e6541a3d214be5655bd5678ed442c2db356bc73b580e02ba538ac83c",
    "token_expired_twice/watch-all": "bc4e908ccff9f136051c310a9b24f265d4ea04f07e757b93cea15cb52910151c",
    "token_expired_twice/watch-instance": "f84283c0d2f0e600fe4358022ae6adc5a1e0a5aba788b526f5339d500a2d3c00",
    "token_expired_twice/watch-limit-bytes": "bc4e908ccff9f136051c310a9b24f265d4ea04f07e757b93cea15cb52910151c",
    "token_expired_twice/watch-limit-runtime": "bd7498fb7044b1852faf186b3a56a8217a57ae89124b518efe50a4aa25369434",
    "token_malformed/scan-all": "290194d0f01ec2da3ad753e01a89964c2a4538f4e689d162b4d5a30c20df9a84",
    "token_malformed/scan-all-nohealth": "290194d0f01ec2da3ad753e01a89964c2a4538f4e689d162b4d5a30c20df9a84",
    "token_malformed/scan-limit-resources": "290194d0f01ec2da3ad753e01a89964c2a4538f4e689d162b4d5a30c20df9a84",
    "token_malformed/watch-all": "a57c6174c5eac20b266219fd48e0708df9e9d0511db9c90f29dcdf767e3577f2",
    "token_malformed/watch-instance": "f84283c0d2f0e600fe4358022ae6adc5a1e0a5aba788b526f5339d500a2d3c00",
    "token_malformed/watch-limit-bytes": "a57c6174c5eac20b266219fd48e0708df9e9d0511db9c90f29dcdf767e3577f2",
    "token_malformed/watch-limit-runtime": "1c5fb97c46242d59a60720a30f60de4a01d8f6c71e0bb945395ab84ab806547f",
    "token_repeated/scan-all": "290194d0f01ec2da3ad753e01a89964c2a4538f4e689d162b4d5a30c20df9a84",
    "token_repeated/scan-all-nohealth": "290194d0f01ec2da3ad753e01a89964c2a4538f4e689d162b4d5a30c20df9a84",
    "token_repeated/scan-limit-resources": "290194d0f01ec2da3ad753e01a89964c2a4538f4e689d162b4d5a30c20df9a84",
    "token_repeated/watch-all": "a57c6174c5eac20b266219fd48e0708df9e9d0511db9c90f29dcdf767e3577f2",
    "token_repeated/watch-instance": "f84283c0d2f0e600fe4358022ae6adc5a1e0a5aba788b526f5339d500a2d3c00",
    "token_repeated/watch-limit-bytes": "a57c6174c5eac20b266219fd48e0708df9e9d0511db9c90f29dcdf767e3577f2",
    "token_repeated/watch-limit-runtime": "1c5fb97c46242d59a60720a30f60de4a01d8f6c71e0bb945395ab84ab806547f",
    "watch_changes/scan-all": "310fd6acb01eafbc004a0f056db08e29e1b37c9a808b712e7741ef05caff614b",
    "watch_changes/scan-all-nohealth": "d84d1a3d0597052b84633b4c18f1a55f494654c4dd3379a8294529abc53fa932",
    "watch_changes/scan-limit-resources": "915313a1337970d146a7ab794be25d0ded881cd9d6044daa7e089e75cc7d8e87",
    "watch_changes/watch-all": "99d280525c3a7aba65d27ff2f114aee3471d32a76fdea31afe71f18d759009a9",
    "watch_changes/watch-instance": "fd108744075533b7942e4602a2b0952c64cfcec18e69f9b305e2c3bec19da060",
    "watch_changes/watch-limit-bytes": "5324f81b3bfc81693c86bdf02612527c1f78265e394924783b36ad5e1c135726",
    "watch_changes/watch-limit-runtime": "1099c555bcc885e06e8c36e5ab8c6255f08900d5f91e03d318a8ef8d9f7acd8f",
    "watch_inconsistent_events/scan-all": "310fd6acb01eafbc004a0f056db08e29e1b37c9a808b712e7741ef05caff614b",
    "watch_inconsistent_events/scan-all-nohealth": "d84d1a3d0597052b84633b4c18f1a55f494654c4dd3379a8294529abc53fa932",
    "watch_inconsistent_events/scan-limit-resources": "915313a1337970d146a7ab794be25d0ded881cd9d6044daa7e089e75cc7d8e87",
    "watch_inconsistent_events/watch-all": "935a3e19a2fd6e85ea4af9c3a8064d09f561e8abdd13d2151b393a780b4cc234",
    "watch_inconsistent_events/watch-instance": "7dd1d0e53012502f3948e25aa82d0d2b6d44097ccae528add17eb7d3b5849954",
    "watch_inconsistent_events/watch-limit-bytes": "42c03ac865ac41a249dbd5292b1ee478c9964981939b7344aa251b6ef87a9834",
    "watch_inconsistent_events/watch-limit-runtime": "1099c555bcc885e06e8c36e5ab8c6255f08900d5f91e03d318a8ef8d9f7acd8f",
    "watch_invalid_events/scan-all": "310fd6acb01eafbc004a0f056db08e29e1b37c9a808b712e7741ef05caff614b",
    "watch_invalid_events/scan-all-nohealth": "d84d1a3d0597052b84633b4c18f1a55f494654c4dd3379a8294529abc53fa932",
    "watch_invalid_events/scan-limit-resources": "915313a1337970d146a7ab794be25d0ded881cd9d6044daa7e089e75cc7d8e87",
    "watch_invalid_events/watch-all": "af6b87cd45fdff3e8176d00f643566d8c58874bb7214b4f911309b5dce048f2a",
    "watch_invalid_events/watch-instance": "158e080d1f0dc9a450d72ca51d602000b64145be7b4b331bbe6d7591b6c0d66e",
    "watch_invalid_events/watch-limit-bytes": "9647644ebcdafde929af8adcd9a4654a0a247cf3b8fa0af6ff730f68fc276802",
    "watch_invalid_events/watch-limit-runtime": "1099c555bcc885e06e8c36e5ab8c6255f08900d5f91e03d318a8ef8d9f7acd8f",
}

V02_CONFIGS = {
    "scan-all": lambda: job2(),
    "scan-all-nohealth": lambda: job2(health=False),
    "watch-all": lambda: job2(mode="watch", window=20_000),
    "watch-instance": lambda: job2(types=(S.INSTANCE,), mode="watch", window=20_000),
    "scan-limit-resources": lambda: job2(limits=dict(LIMITS, max_resources=3)),
    "watch-limit-bytes": lambda: job2(mode="watch", window=20_000, limits=dict(LIMITS, max_output_bytes=4000)),
    "watch-limit-runtime": lambda: job2(mode="watch", window=20_000, limits=dict(LIMITS, max_runtime_ms=21_000)),
}
FAILED_SCENARIOS = {"api_unavailable", "malformed_body", "oversized_response", "permission_denied", "throttled",
                    "token_expired_twice", "token_malformed", "token_repeated"}


# --------------------------------------------------------------------------------------------- versions

class VersionSelectionTests(unittest.TestCase):
    def test_v02_jobs_take_the_existing_path_byte_identically(self):
        for name in sorted(AF.SCENARIOS):
            for j in (job2(), job2(mode="watch", window=20_000)):
                with self.subTest(name=name, mode=j.document["mode"]):
                    direct, _ = produce(name, j.document, A.acquire)
                    selected, _ = produce(name, j.document, V.acquire_selected)
                    self.assertEqual(A.encode(direct), A.encode(selected))
                    self.assertEqual(selected["contract_version"], P2.PROTOCOL_VERSION)

    def test_v03_jobs_take_the_restricted_path(self):
        j = job3()
        selected, _ = produce("watch_changes", j.document, V.acquire_selected)
        direct, _ = produce("watch_changes", j.document)
        self.assertEqual(V.encode(selected), V.encode(direct))
        self.assertEqual(selected["contract_version"], P3.PROTOCOL_VERSION)
        self.assertEqual(selected["principals"], [])

    def test_unsupported_versions_are_refused_before_any_request(self):
        base = job3().document
        for version in (P1.PROTOCOL_VERSION, "ca-adapter-protocol/0.4", "ca-adapter-protocol/0.30", None, 3, ["x"]):
            with self.subTest(version=version):
                doc = dict(base, contract_version=version)
                clock = T.FakeClock()
                tr = T.FixtureTransport(fixture("watch_changes"), clock)
                with self.assertRaises(ValueError):
                    V.acquire_selected(doc, tr, clock, clock.sleep)
                self.assertEqual(tr.requests, [])
        for bad in (None, [], "job", {k: v for k, v in base.items() if k != "contract_version"}):
            with self.subTest(job=type(bad).__name__), self.assertRaises(ValueError):
                produce("watch_changes", bad, V.acquire_selected)

    def test_no_automatic_upgrade_or_fallback(self):
        for fn, j in ((A.acquire, job3()), (V.acquire, job2(mode="watch", window=20_000))):
            clock = T.FakeClock()
            tr = T.FixtureTransport(fixture("watch_changes"), clock)
            with self.subTest(fn=fn.__module__), self.assertRaises(ValueError):
                fn(j.document, tr, clock, clock.sleep)
            self.assertEqual(tr.requests, [])

    def test_only_the_withhold_actor_policy_is_accepted(self):
        for policy in ("project", None, "WITHHOLD"):
            with self.subTest(policy=policy), self.assertRaises(ValueError):
                produce("watch_changes", dict(job3().document, actor_policy=policy))

    def test_runtime_entry_point_and_approved_table_are_unchanged(self):
        entry = Path(RT.AWS_EC2_ADAPTER).read_text(encoding="utf-8")
        self.assertNotIn("adapter_v3", entry)
        self.assertNotIn("adapter_v3", Path(RT.__file__).read_text(encoding="utf-8"))
        aws = [e for e in RT.APPROVED_ENTRY_POINTS.values() if e.adapter_id == "aws-ec2"]
        self.assertEqual(len(aws), len(RT.AWS_FIXTURES))
        self.assertTrue(all(e.script == RT.AWS_EC2_ADAPTER and e.args[0] == "fixture" for e in aws))
        # The unchanged entry point is a 0.2 adapter: a 0.3 job fails there and produces no result.
        proc = subprocess.run([sys.executable, "-I", "-S", "-B", RT.AWS_EC2_ADAPTER, "fixture", "watch_changes"],
                              input=json.dumps(job3().document).encode("utf-8"), capture_output=True, timeout=60)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, b"")

    def test_evidence_source_and_tables_match_the_reviewed_manifest_and_profile(self):
        source = MANIFEST3.evidence_sources[S.EVENT_SOURCE]
        self.assertEqual((source.source, source.id_scheme, source.timestamp_kinds, source.actor_schemes),
                         (AV.SOURCE, V.ID_SCHEME, (V.EVENT_TIME_KIND,), ()))
        self.assertEqual((V.ID_SCHEME, V.EVENT_TIME_KIND, V.SERVICE), (AV.ID_SCHEME, AV.EVENT_TIME, AV.SERVICE))
        self.assertEqual(V.REFUSAL_CODES, P3.REFUSAL_CODES)
        self.assertEqual(V.CAPABILITIES, P3.CAPABILITIES)
        self.assertEqual({n: frozenset({(S.INSTANCE, c, V.EFFECT)}) for n, c in V.CHANGE_TABLE.items()},
                         AV.CHANGE_SEMANTICS)
        self.assertEqual(set(V.CHANGE_TABLE), set(A.EVENT_CHANGES))
        self.assertEqual(V.CHANGE_TABLE["TerminateInstances"], "deleted")
        self.assertEqual(A.EVENT_CHANGES["TerminateInstances"], "modified")  # 0.2 mapping unchanged

    def test_manifests_and_adapter_version_keep_their_reviewed_pins(self):
        self.assertEqual(MANIFEST2.digest, AP.APPROVED_MANIFEST_DIGEST)
        self.assertEqual(MANIFEST3.digest, AV.APPROVED_MANIFEST_DIGEST)
        self.assertEqual(MANIFEST3.base.digest, AP.APPROVED_MANIFEST_DIGEST)
        self.assertEqual(MANIFEST2.document["adapter_version"], MANIFEST3.document["adapter_version"])
        self.assertEqual(job3().document["adapter_version"], MANIFEST2.document["adapter_version"])

    def test_the_isolated_adapter_imports_only_stdlib_and_its_own_package(self):
        tree = ast.parse(Path(V.__file__).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertIn(alias.name.split(".")[0], sys.stdlib_module_names, alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0:
                    self.assertIn(node.module.split(".")[0], sys.stdlib_module_names, node.module)
                else:
                    self.assertEqual((node.level, node.module), (1, None))
                    self.assertTrue({a.name for a in node.names} <= {"adapter", "relationships", "specs",
                                                                     "transport"})


# --------------------------------------------------------------------------------------------- 0.2 identity

class V02ByteIdentityTests(unittest.TestCase):
    def test_v02_outputs_are_byte_identical_to_the_pre_wp4a_baseline(self):
        got = {}
        for name in sorted(AF.SCENARIOS):
            for cfg in sorted(V02_CONFIGS):
                doc, _ = produce(name, V02_CONFIGS[cfg]().document, A.acquire)
                got[f"{name}/{cfg}"] = hashlib.sha256(A.encode(doc)).hexdigest()
        self.assertEqual(len(V02_BASELINE), 17 * 7)
        self.assertEqual(got, V02_BASELINE)

    def test_v02_termination_stays_modified(self):
        j = job2(mode="watch", window=20_000)
        doc, _ = produce(fx([ev(1, "TerminateInstances", ids=(I1,))]), j.document, A.acquire)
        self.assertEqual([(c["native"]["InstanceId"], c["change"]) for c in doc["changes"]], [(I1, "modified")])


# --------------------------------------------------------------------------------------------- every scenario

class ScenarioTests(unittest.TestCase):
    def test_every_existing_fixture_scenario_is_accepted_by_the_host_in_both_modes(self):
        for name in sorted(AF.SCENARIOS):
            for mode in ("scan", "watch"):
                with self.subTest(name=name, mode=mode):
                    acc, doc, _raw, _tr = run3(name, job3(mode=mode))
                    expected = "failed" if name in FAILED_SCENARIOS else "partial"
                    self.assertEqual(acc.status, expected)
                    if expected == "failed":
                        self.assertEqual(acc.coverage, ())
                        self.assertTrue(acc.gaps)
                    else:
                        self.assertEqual(len(acc.coverage), len(job3(mode=mode).requested_capabilities))
                    for _t, _s, cap, outcome, basis in acc.coverage:
                        self.assertNotIn(basis, ("event_continuity", "sampled"))
                        self.assertNotIn(outcome, ("sampled", "unsupported"))
                        if cap == "changes":
                            self.assertNotEqual(outcome, "complete")
                    self.assertTrue(all(g["capability"] is not None for g in doc["gaps"]))
                    self.assertEqual(doc["principals"], [])

    def test_relationships_follow_the_listing_they_derive_from(self):
        for name in sorted(AF.SCENARIOS):
            acc, *_ = run3(name, job3(mode="scan"))
            u = units(acc)
            for (t, cap), value in u.items():
                if cap == "relationships":
                    with self.subTest(name=name, type=t):
                        self.assertEqual(value, u[(t, "inventory")])


# --------------------------------------------------------------------------------------------- events

class EventProjectionTests(unittest.TestCase):
    def test_cloudtrail_events_are_projected_with_the_0_3_envelope(self):
        acc, doc, _raw, _tr = run3("watch_changes")
        self.assertEqual(calls(acc), [("RunInstances", "accepted"), ("StopInstances", "accepted"),
                                      ("TerminateInstances", "failed")])
        entries = AF.watch_changes()["responses"]["cloudtrail:LookupEvents"][0]["body"]["Events"]
        admitted = [(i, e) for i, e in enumerate(entries) if not e["EventName"].startswith("Describe")]
        # Every delivery of an admitted event is reported (WP4A-GPT-002), in presentation order per event.
        self.assertEqual(sorted((e["provenance"]["position"], e["provider_event"]["id"]) for e in doc["events"]),
                         sorted((i, e["EventId"]) for i, e in admitted))
        for e in doc["events"]:
            position = e["provenance"]["position"]
            entry = entries[position]
            self.assertEqual(e["scope"], [ACCOUNT, REGION])
            self.assertEqual(e["provider_event"]["status"], "present")
            self.assertEqual(e["api"]["service"], "ec2.amazonaws.com")
            self.assertEqual(e["time"]["occurred"], {"raw": entry["EventTime"], "timestamp_kind": V.EVENT_TIME_KIND})
            self.assertIsNone(e["time"]["recorded"])
            lower, upper = e["time"]["observed"]["lower_ms"], e["time"]["observed"]["upper_ms"]
            self.assertTrue(V.SYNTHETIC_EPOCH_MS <= lower <= upper)
            self.assertEqual(e["provenance"], {"page": 1, "position": position})
            self.assertEqual(e["native"], {})
            self.assertEqual(e["actor"], {"availability": "withheld", "attribution": "provider_recorded",
                                          "kind": "unknown", "principal": None, "issuer": None,
                                          "via_service": False})
        self.assertEqual(acc.diagnostics["duplicates"], 1)  # the repeated RunInstances delivery (adapter)
        self.assertEqual(acc.host_counters["events_collapsed"], 1)  # consolidated by the host
        self.assertTrue(all(e.provider_event_id is not None for e in acc.events))

    def test_failed_operation_is_an_event_without_a_change(self):
        acc, doc, *_ = run3(fx([ev(1, "TerminateInstances", ids=(I1, I2), error="Client.UnauthorizedOperation"),
                                ev(2, "RunInstances", ids=(I4,), error="InsufficientInstanceCapacity")]))
        self.assertEqual(calls(acc), [("RunInstances", "failed"), ("TerminateInstances", "failed")])
        self.assertEqual(acc.changes, ())
        self.assertEqual(doc["changes"], [])
        # Host side: a change citing a failed event is refused, never repaired.
        doc["changes"] = [{"type": S.INSTANCE, "operation": S.EVENT_SOURCE, "event_key": doc["events"][0]["event_key"],
                           "change": "deleted", "effect": "requested", "basis": "observed", "segment": 0,
                           "sequence": 1, "state_version": None, "native": {"InstanceId": I1}}]
        exc = refusal(validate3, doc, job3())
        self.assertEqual((exc.code, exc.reason), (E.CHANGE_REJECTED, "change_semantics_unsupported"))

    def test_lifecycle_table_for_the_five_operations(self):
        acc, *_ = run3(fx([ev(1, "RunInstances", "2026-01-01T00:00:01.000Z", (I4,)),
                           ev(2, "StartInstances", "2026-01-01T00:00:02.000Z", (I3,)),
                           ev(3, "StopInstances", "2026-01-01T00:00:03.000Z", (I2,)),
                           ev(4, "TerminateInstances", "2026-01-01T00:00:04.000Z", (I1,)),
                           ev(5, "ModifyInstanceAttribute", "2026-01-01T00:00:05.000Z", (I4,))]))
        self.assertEqual(claims(acc), sorted([(I4, "added", "requested"), (I3, "modified", "requested"),
                                              (I2, "modified", "requested"), (I1, "deleted", "requested"),
                                              (I4, "modified", "requested")]))
        self.assertEqual(len({c.rci for c in acc.changes}), 5)

    def test_an_accepted_termination_is_a_request_not_a_completed_deletion(self):
        acc, *_ = run3(fx([ev(1, "TerminateInstances", ids=(I1,))]))
        self.assertEqual(claims(acc), [(I1, "deleted", "requested")])
        self.assertFalse(any(c.effect in ("transitioned", "observed_state") for c in acc.changes))

    def test_a_listed_terminated_instance_supports_observed_state_deletion(self):
        instances = [AF.instance(I1, state="terminated"), AF.instance(I2)]
        acc, doc, *_ = run3(fx([], instances=instances, statuses=[AF.status(I2)]))
        self.assertEqual(claims(acc), [(I1, "deleted", "observed_state")])
        change = [c for c in doc["changes"] if c["effect"] == "observed_state"][0]
        self.assertEqual((change["event_key"], change["operation"]), (None, LIST))
        self.assertTrue(acc.changes[0].anchor.startswith(P3.OBSERVATION_ALGORITHM + ":"))
        # Without the changes capability no state claim is made.
        acc, *_ = run3(fx(instances=instances, statuses=[AF.status(I2)]), job3(mode="scan"))
        self.assertEqual(acc.changes, ())

    def test_no_deletion_is_inferred_from_missing_inventory_or_gaps(self):
        acc, *_ = run3(fx([ev(1, "StopInstances", ids=(I4,))]))  # I4 is not listed
        self.assertEqual(claims(acc), [(I4, "modified", "requested")])
        acc, *_ = run3("partial_permission")
        self.assertEqual(acc.changes, ())
        for name in sorted(AF.SCENARIOS):
            acc, *_ = run3(name)
            self.assertFalse([c for c in acc.changes if c.change == "deleted" and c.effect != "requested"], name)

    def test_read_only_other_types_and_unmapped_names_are_not_projected(self):
        read = ev(1, "DescribeInstances", read_only=True)
        service = AF._with_record(ev(2), eventType="AwsServiceEvent")
        unmapped = ev(3, "CreateTags")
        acc, *_ = run3(fx([read, service, unmapped]))
        self.assertEqual(acc.events, ())
        self.assertEqual(sum(acc.refusals.values()), 0)


# --------------------------------------------------------------------------------------------- time

class TemporalEvidenceTests(unittest.TestCase):
    def test_exact_window_boundaries_and_representations(self):
        window = {"start_raw": "2026-01-01T00:00:05Z", "end_raw": "2026-01-01T00:00:10Z"}
        events = [ev(1, when="2026-01-01T00:00:04.999999Z"), ev(2, when="2026-01-01T00:00:05Z"),
                  ev(3, when="2026-01-01T00:00:10.999999Z"), ev(4, when="2026-01-01T00:00:11Z"),
                  ev(5, when="2026-01-01T00:00:04Z"), ev(6, when="2026-01-01T00:00:07.5Z"),
                  ev(7, when="2026-01-01T00:00:07.500Z")]
        acc, doc, *_ = run3(fx(events), job3(window=window))
        kept = {e["provider_event"]["id"]: e["time"]["occurred"]["raw"] for e in doc["events"]}
        self.assertEqual(kept, {guid(2): "2026-01-01T00:00:05Z", guid(3): "2026-01-01T00:00:10.999999Z",
                                guid(6): "2026-01-01T00:00:07.5Z", guid(7): "2026-01-01T00:00:07.500Z"})
        self.assertEqual(acc.refusals["event_time_invalid"], 3)
        by_id = {e.record["provider_event"]["id"]: e.occurred for e in acc.events}
        self.assertEqual((by_id[guid(6)].local_lower_ms % 10_000, by_id[guid(6)].local_upper_ms % 10_000),
                         (7500, 7599))
        self.assertEqual((by_id[guid(7)].local_lower_ms % 10_000, by_id[guid(7)].local_upper_ms % 10_000),
                         (7500, 7500))

    def test_the_window_is_the_jobs_provider_time_window_not_the_local_clock(self):
        window = {"start_raw": "2026-06-01T00:00:00Z", "end_raw": "2026-06-02T00:00:00Z"}
        acc, *_ = run3(fx([ev(1, when="2026-06-01T12:00:00.000Z"), ev(2, when="2026-01-01T00:00:10.000Z")]),
                       job3(window=window))
        self.assertEqual([e.record["provider_event"]["id"] for e in acc.events], [guid(1)])
        self.assertEqual(acc.refusals["event_time_invalid"], 1)
        # Provider time far after the worker's observation: flagged by the host, never refused or rewritten.
        self.assertTrue(acc.events[0].apparent_clock_discrepancy)
        self.assertEqual(acc.host_counters["apparent_clock_discrepancies"], 1)
        self.assertEqual(acc.events[0].record["time"]["occurred"]["raw"], "2026-06-01T12:00:00.000Z")

    def test_delayed_delivery_and_per_page_observation_brackets(self):
        source = fx([ev(1, when="2026-01-01T00:00:30.000Z")], [ev(2, when="2026-01-01T00:00:01.000Z")])
        source["responses"]["cloudtrail:LookupEvents#ct2"].insert(0, AF.err(400, "ThrottlingException",
                                                                              {"Retry-After": "2"}))
        acc, doc, *_ = run3(source)
        brackets = {e["provider_event"]["id"]: (e["provenance"]["page"], e["time"]["observed"]) for e in doc["events"]}
        (p1, o1), (p2, o2) = brackets[guid(1)], brackets[guid(2)]
        self.assertEqual((p1, p2), (1, 2))
        self.assertGreaterEqual(o2["lower_ms"], o1["upper_ms"])
        self.assertGreaterEqual(o2["upper_ms"] - o1["upper_ms"], 2000)  # the throttled retry waited
        self.assertEqual(doc["events"][0]["time"]["occurred"]["raw"], "2026-01-01T00:00:01.000Z")
        self.assertFalse(any(e.apparent_clock_discrepancy for e in acc.events))
        self.assertEqual(acc.diagnostics["retry_after_ms"], 2000)

    def test_repeated_page_deliveries_are_reported_and_consolidated_by_the_host(self):
        acc, doc, *_ = run3(fx([ev(1), ev(2, ids=(I2,))], [ev(3, ids=(I3,)), ev(1)]))
        self.assertEqual(len(acc.events), 3)
        self.assertEqual(len(doc["events"]), 4)
        self.assertEqual(acc.diagnostics["duplicates"], 1)  # adapter: repeated delivery observed and reported
        first = [e for e in acc.events if e.record["provider_event"]["id"] == guid(1)][0]
        self.assertEqual([d[:2] for d in first.deliveries], [(1, 0), (2, 1)])
        self.assertEqual(acc.host_counters["events_collapsed"], 1)  # host consolidation (WP4A-GPT-002)
        self.assertEqual(len(acc.changes), 3)

    def test_equal_instants_stay_unordered_and_sequence_is_not_causal(self):
        when = "2026-01-01T00:00:10Z"
        acc_a, doc_a, *_ = run3(fx([ev(1, when=when, ids=(I1,)), ev(2, when=when, ids=(I2,))]))
        acc_b, doc_b, *_ = run3(fx([ev(2, when=when, ids=(I2,)), ev(1, when=when, ids=(I1,))]))
        a, b = acc_a.events
        self.assertEqual(TI.compare(a.occurred, b.occurred, {}).order, TI.UNORDERED)
        seq = [(c["native"]["InstanceId"], c["sequence"]) for c in doc_a["changes"]]
        self.assertEqual(seq, [(c["native"]["InstanceId"], c["sequence"]) for c in doc_b["changes"]])
        self.assertEqual({c.rci for c in acc_a.changes}, {c.rci for c in acc_b.changes})

    def test_a_window_the_adapter_cannot_read_refuses_the_job(self):
        doc = job3().document
        for window in ({"start_raw": "2026-01-01T00:00:00+00:00", "end_raw": "2026-01-01T00:01:00Z"}, None,
                       {"start_raw": "2026-01-01T00:01:00Z", "end_raw": "2026-01-01T00:00:00Z"}):
            clock = T.FakeClock()
            tr = T.FixtureTransport(fixture("watch_changes"), clock)
            with self.subTest(window=window), self.assertRaises(ValueError):
                V.acquire(dict(doc, time_window=window), tr, clock, clock.sleep)
            self.assertEqual(tr.requests, [])


# --------------------------------------------------------------------------------------------- scope (V03)

def arn(account, region, iid, partition="aws"):
    return f"arn:{partition}:ec2:{region}:{account}:instance/{iid}"


class ScopeTests(unittest.TestCase):
    def test_v03_adapter_withholds_the_foreign_reference_and_keeps_the_event(self):
        acc, doc, *_ = run3(fx([ev(1, ids=(I1, arn(OTHER, REGION, I2)))]))
        self.assertEqual(claims(acc), [(I1, "modified", "requested")])
        self.assertEqual(len(acc.events), 1)
        self.assertEqual(acc.refusals["event_resource_out_of_scope"], 1)
        # Field-aware (issue #67): the foreign ARN appears in no string field and no change names I2.
        self.assertFalse([s for s in strings(doc) if s.startswith("arn:")])
        self.assertNotIn(I2, [c["native"]["InstanceId"] for c in doc["changes"]])

    def test_arn_in_the_binding_scope_resolves_and_repeated_references_count_once(self):
        acc, *_ = run3(fx([ev(1, ids=(arn(ACCOUNT, REGION, I2),)), ev(2, ids=(I1, I1, arn(ACCOUNT, REGION, I1)))]))
        self.assertEqual(claims(acc), [(I1, "modified", "requested"), (I2, "modified", "requested")])

    def test_other_region_or_partition_is_withheld_and_the_event_may_have_no_change(self):
        acc, *_ = run3(fx([ev(1, ids=(arn(ACCOUNT, "eu-west-1", I2), arn(ACCOUNT, REGION, I3, "aws-cn")))]))
        self.assertEqual(len(acc.events), 1)
        self.assertEqual(acc.changes, ())
        self.assertEqual(acc.refusals["event_resource_out_of_scope"], 2)

    def test_malformed_references_refuse_the_event_without_a_crash(self):
        bad_list = ev(2, ids=(I1,))
        bad_list["Resources"].append({"ResourceType": "AWS::EC2::Instance", "ResourceName": ["x"]})
        bad_obj = ev(3, ids=(I1,))
        bad_obj["Resources"] = {"ResourceName": I1}
        acc, *_ = run3(fx([ev(1, ids=(I1, "i-NOTVALID")), bad_list, bad_obj, ev(4, ids=())]))
        # An event without instance references is valid with zero changes (WP4A-GPT-001); malformed ones refuse.
        self.assertEqual([e.record["provider_event"]["id"] for e in acc.events], [guid(4)])
        self.assertEqual(acc.changes, ())
        self.assertEqual(acc.refusals["event_record_inconsistent"], 3)
        self.assertIn((INSTANCE_KEY, "changes", "invalid_response"), gapset(acc))

    def test_non_instance_resources_are_ignored(self):
        entry = ev(1, ids=(I1,))
        entry["Resources"].append({"ResourceType": "AWS::EC2::SecurityGroup", "ResourceName": "sg-0c000001"})
        acc, *_ = run3(fx([entry]))
        self.assertEqual(claims(acc), [(I1, "modified", "requested")])

    def test_events_of_another_account_or_region_are_refused(self):
        acc, *_ = run3(fx([ev(1, account=OTHER), ev(2, region="eu-west-1"), ev(3)]))
        self.assertEqual([e.record["provider_event"]["id"] for e in acc.events], [guid(3)])
        self.assertEqual(acc.refusals["event_scope_mismatch"], 2)

    def test_one_event_supports_one_change_per_affected_instance(self):
        acc, *_ = run3(fx([ev(1, "RunInstances", ids=(I1, I2, I3))]))
        self.assertEqual(len(acc.events), 1)
        self.assertEqual(claims(acc), [(I1, "added", "requested"), (I2, "added", "requested"),
                                       (I3, "added", "requested")])
        self.assertEqual(len({c.rci for c in acc.changes}), 3)
        self.assertEqual({c.anchor for c in acc.changes}, {acc.events[0].identity})
        for c in acc.changes:  # identities come from the trusted binding only
            self.assertIn(ACCOUNT, c.identity.car)
            self.assertIn(REGION, c.identity.car)


# --------------------------------------------------------------------------------------------- duplicates (V05)

class DuplicateTests(unittest.TestCase):
    def test_identical_copies_collapse_in_any_number_and_across_pages(self):
        for pages in (([ev(1), ev(1)],), ([ev(1), ev(1), ev(1)],), ([ev(1)], [ev(1)], [ev(1)])):
            with self.subTest(pages=len(pages), copies=sum(len(p) for p in pages)):
                acc, *_ = run3(fx(*pages))
                self.assertEqual(len(acc.events), 1)
                self.assertEqual(acc.diagnostics["duplicates"], sum(len(p) for p in pages) - 1)
                self.assertEqual(sum(acc.refusals.values()), 0)

    def test_v05_conflicting_copies_are_all_withheld(self):
        acc, *_ = run3(fx([ev(1, "StopInstances"), ev(1, "StartInstances")]))
        self.assertEqual((acc.events, acc.changes), ((), ()))
        self.assertEqual(acc.refusals["event_conflicting_duplicate"], 2)
        self.assertIn((INSTANCE_KEY, "changes", "invalid_response"), gapset(acc))

    def test_three_or_more_conflicting_copies_and_a_valid_copy_after_a_conflict_in_every_order(self):
        a, b, c = ev(1, "StopInstances"), ev(1, "StartInstances"), ev(1, "ModifyInstanceAttribute")
        for copies in ((a, b, a), (a, b, c), (a, a, b, a)):
            for order in set(itertools.permutations(range(len(copies)))):
                with self.subTest(copies=len(copies), order=order):
                    acc, *_ = run3(fx([copies[i] for i in order]))
                    self.assertEqual(acc.events, ())
                    self.assertEqual(acc.refusals["event_conflicting_duplicate"], len(copies))

    def test_differences_in_references_or_time_text_are_conflicts(self):
        for first, second in ((ev(1, ids=(I1,)), ev(1, ids=(I1, I2))),
                              (ev(1, when="2026-01-01T00:00:10.5Z"), ev(1, when="2026-01-01T00:00:10.500Z")),
                              (ev(1, ids=(I1, arn(OTHER, REGION, I2))), ev(1, ids=(I1,)))):
            with self.subTest(first=first["EventTime"]):
                acc, *_ = run3(fx([first, second]))
                self.assertEqual(acc.events, ())
                self.assertEqual(acc.refusals["event_conflicting_duplicate"], 2)

    def test_a_duplicated_multi_instance_event_keeps_every_change(self):
        acc, *_ = run3(fx([ev(1, "RunInstances", ids=(I1, I2, I3))],
                          [ev(1, "RunInstances", ids=(I3, I1, I1, I2))]))
        self.assertEqual(len(acc.events), 1)
        self.assertEqual(len(acc.changes), 3)

    def test_v59_v60_properties_hold_for_acquisition_output_under_every_permutation(self):
        window = {"start_raw": "2026-01-01T00:00:00Z", "end_raw": "2026-01-01T01:00:00Z"}
        entries = [ev(1, "RunInstances", "2026-01-01T00:10:00.000Z", (I1, I2)),  # occurs after observation
                   ev(2, "StopInstances", "2026-01-01T00:00:02.000Z", (I3,)),
                   ev(2, "StopInstances", "2026-01-01T00:00:02.000Z", (I3,)),
                   ev(3, "TerminateInstances", "2026-01-01T00:00:03.000Z", (I1,), error="Client.Unauthorized"),
                   ev(4, "StopInstances", "2026-01-01T00:00:04.000Z", (I2,)),
                   ev(4, "StartInstances", "2026-01-01T00:00:04.000Z", (I2,))]
        j = job3(types=(S.INSTANCE,), window=window)
        layouts = [(order, None) for order in itertools.permutations(range(len(entries)))]
        layouts += [(tuple(range(k, len(entries))) + tuple(range(k)), 3) for k in range(len(entries))]
        signatures, deliveries = set(), set()
        for order, split in layouts:
            ordered = [entries[i] for i in order]
            acc, *_ = run3(fx(ordered[:split], ordered[split:]) if split else fx(ordered), j)
            signatures.add((tuple((e.identity, e.projection_digest, e.core_digest, e.apparent_clock_discrepancy)
                                  for e in acc.events),
                            tuple(c.rci for c in acc.changes), acc.quarantined_events,
                            tuple(sorted(acc.refusals.items())), tuple(sorted(acc.host_counters.items())),
                            acc.diagnostics["duplicates"]))
            deliveries.add(tuple(e.deliveries for e in acc.events))
        self.assertEqual(len(signatures), 1)  # evidence identity and conflict disposition never depend on order
        self.assertGreater(len(deliveries), 1)  # delivery metadata legitimately differs
        (events, rcis, quarantined, refusals, host, duplicates), = signatures
        self.assertEqual((len(events), len(rcis), quarantined), (3, 3, ()))
        self.assertEqual(dict(refusals)["event_conflicting_duplicate"], 2)
        self.assertEqual(sum(1 for e in events if e[3]), 1)
        self.assertEqual(dict(host)["apparent_clock_discrepancies"], 1)
        self.assertEqual(duplicates, 1)

    def test_no_unidentified_event_reaches_the_host(self):
        missing = ev(1)
        del missing["EventId"]
        unhashable = ev(2)
        unhashable["EventId"] = {"id": guid(2)}
        acc, *_ = run3(fx([missing, unhashable, ev(3)]))
        self.assertEqual(len(acc.events), 1)
        self.assertTrue(all(e.provider_event_id is not None for e in acc.events))
        self.assertEqual(acc.refusals["event_record_inconsistent"], 2)


# --------------------------------------------------------------------------------------------- WP4A-GPT-001

def embedded(entry, resources):
    """The entry with the embedded record's optional ``resources`` element set (0.3-only fixture data)."""
    return AF._with_record(entry, resources=resources)


class ResourceScopeGpt001Tests(unittest.TestCase):
    """The receiving scope is not proof of every resource's scope; contradictions are never ignored."""

    def outcome(self, entries):
        acc, doc, *_ = run3(fx(entries))
        return acc, claims(acc), acc.refusals["event_resource_out_of_scope"], gapset(acc)

    def test_plain_ids_resolve_only_under_the_stated_synthetic_assumption(self):
        self.assertIn("synthetic", V.PLAIN_ID_ASSUMPTION)
        acc, got, out, _g = self.outcome([ev(1, ids=(I1,))])
        self.assertEqual((got, out), ([(I1, "modified", "requested")], 0))

    def test_scoped_references_in_and_out_of_scope(self):
        acc, got, out, _g = self.outcome([ev(1, ids=(arn(ACCOUNT, REGION, I1),))])
        self.assertEqual((got, out), ([(I1, "modified", "requested")], 0))
        acc, got, out, _g = self.outcome([ev(1, ids=(arn(OTHER, REGION, I1),))])
        self.assertEqual((len(acc.events), got, out), (1, [], 1))

    def test_a_plain_id_contradicted_by_a_foreign_arn_produces_no_change(self):
        acc, got, out, g = self.outcome([ev(1, ids=(I1, arn(OTHER, REGION, I1)))])
        self.assertEqual((len(acc.events), got, out), (1, [], 1))
        self.assertIn((INSTANCE_KEY, "changes", "invalid_response"), g)

    def test_contradictory_scoped_references_produce_no_change(self):
        for foreign in (arn(OTHER, REGION, I1), arn(ACCOUNT, "eu-west-1", I1), arn(ACCOUNT, REGION, I1, "aws-cn")):
            with self.subTest(foreign=foreign):
                acc, got, out, g = self.outcome([ev(1, ids=(arn(ACCOUNT, REGION, I1), foreign))])
                self.assertEqual((len(acc.events), got, out), (1, [], 1))
                self.assertIn((INSTANCE_KEY, "changes", "invalid_response"), g)

    def test_repeated_consistent_references_count_once(self):
        acc, got, out, g = self.outcome([ev(1, ids=(I1, I1, arn(ACCOUNT, REGION, I1), arn(ACCOUNT, REGION, I1)))])
        self.assertEqual((got, out), ([(I1, "modified", "requested")], 0))
        self.assertNotIn((INSTANCE_KEY, "changes", "invalid_response"), g)

    def test_multi_resource_event_keeps_only_sufficiently_scoped_changes(self):
        acc, got, out, g = self.outcome([ev(1, "RunInstances", ids=(
            I1, arn(OTHER, REGION, I2), arn(ACCOUNT, REGION, I3), I4, arn(OTHER, "eu-west-1", I4)))])
        self.assertEqual(len(acc.events), 1)
        self.assertEqual(got, [(I1, "added", "requested"), (I3, "added", "requested")])
        self.assertEqual(out, 2)
        self.assertIn((INSTANCE_KEY, "changes", "invalid_response"), g)

    def test_valid_events_without_resolvable_references_are_kept_with_zero_changes(self):
        absent = ev(2)
        del absent["Resources"]
        other = ev(3)
        other["Resources"] = [{"ResourceType": "AWS::EC2::SecurityGroup", "ResourceName": "sg-0c000001"}]
        acc, got, out, _g = self.outcome([ev(1, ids=()), absent, other])
        self.assertEqual(len(acc.events), 3)
        self.assertEqual((got, out), ([], 0))
        self.assertEqual(sum(acc.refusals.values()), 0)

    def test_embedded_record_resources_are_scope_evidence(self):
        inside = {"type": "AWS::EC2::Instance", "ARN": arn(ACCOUNT, REGION, I1), "accountId": ACCOUNT}
        acc, got, out, _g = self.outcome([embedded(ev(1, ids=(I1,)), [inside])])
        self.assertEqual((got, out), ([(I1, "modified", "requested")], 0))
        cases = {"foreign arn": {"type": "AWS::EC2::Instance", "ARN": arn(OTHER, REGION, I1)},
                 "foreign owner": {"type": "AWS::EC2::Instance", "ARN": arn(ACCOUNT, REGION, I1), "accountId": OTHER}}
        for label, res in cases.items():
            with self.subTest(case=label):
                acc, got, out, g = self.outcome([embedded(ev(1, ids=(I1,)), [res])])
                self.assertEqual((len(acc.events), got, out), (1, [], 1))
                self.assertIn((INSTANCE_KEY, "changes", "invalid_response"), g)
        role = {"type": "AWS::IAM::Role", "ARN": f"arn:aws:iam::{OTHER}:role/x", "accountId": OTHER}
        acc, got, out, _g = self.outcome([embedded(ev(1, ids=(I1,)), [role])])  # other types are not scope
        self.assertEqual((got, out), ([(I1, "modified", "requested")], 0))

    def test_malformed_embedded_resources_refuse_the_event(self):
        for res in ("x", [1], [{"type": "AWS::EC2::Instance", "ARN": "i-NOTVALID"}],
                    [{"type": "AWS::EC2::Instance"}],
                    [{"type": "AWS::EC2::Instance", "ARN": arn(ACCOUNT, REGION, I1), "accountId": 7}]):
            with self.subTest(res=res):
                acc, got, _o, _g = self.outcome([embedded(ev(1, ids=(I1,)), res), ev(2, ids=(I2,))])
                self.assertEqual(got, [(I2, "modified", "requested")])
                self.assertEqual(acc.refusals["event_record_inconsistent"], 1)

    def test_copies_differing_only_in_scope_evidence_are_conflicts(self):
        acc, *_ = self.outcome([ev(1, ids=(I1,)), ev(1, ids=(I1, arn(OTHER, REGION, I1)))])
        self.assertEqual((acc.events, acc.refusals["event_conflicting_duplicate"]), ((), 2))


# --------------------------------------------------------------------------------------------- WP4A-GPT-002

THRESHOLD_EVENT = "2026-01-01T00:05:20.500Z"  # > 300 s after the first observation, < 300 s after a 30 s wait
GPT002_WINDOW = {"start_raw": "2026-01-01T00:00:00Z", "end_raw": "2026-01-01T01:00:00Z"}


def repeated(n=7, when=THRESHOLD_EVENT, ids=(I1, I2)):
    return ev(n, "StopInstances", when, ids)


def threshold_source(copies=3, wait_before=(3,)):
    """``copies`` identical deliveries on consecutive pages; a 30 s throttled retry precedes each listed page."""
    source = fx(*[[repeated()] for _ in range(copies)])
    for page in wait_before:
        key = f"cloudtrail:LookupEvents#ct{page}"
        source["responses"][key].insert(0, AF.err(400, "ThrottlingException", {"Retry-After": "30"}))
    return source


def run_gpt002(source, limits=None):
    return run3(source, job3(types=(S.INSTANCE,), window=GPT002_WINDOW, limits=limits))


class DeliveryPreservationGpt002Tests(unittest.TestCase):
    """Identical deliveries reach the host, which groups and aggregates them (P3-GPT-007)."""

    def test_every_identical_delivery_reaches_the_host_with_its_own_observation(self):
        acc, doc, *_ = run_gpt002(threshold_source())
        self.assertEqual(len(doc["events"]), 3)
        self.assertEqual({e["provider_event"]["id"] for e in doc["events"]}, {guid(7)})
        self.assertEqual(len({e["event_key"] for e in doc["events"]}), 3)
        self.assertEqual([e["provenance"] for e in doc["events"]],
                         [{"page": n, "position": 0} for n in (1, 2, 3)])
        observed = [e["time"]["observed"] for e in doc["events"]]
        self.assertTrue(all(o["lower_ms"] <= o["upper_ms"] for o in observed))
        self.assertTrue(all(a["upper_ms"] <= b["lower_ms"] for a, b in zip(observed, observed[1:])))
        (event,) = acc.events
        self.assertEqual([d[:2] for d in event.deliveries], [(1, 0), (2, 0), (3, 0)])
        self.assertEqual([d[4] for d in event.deliveries], [True, True, False])  # threshold crossed twice
        self.assertTrue(event.apparent_clock_discrepancy)

    def test_counters_separate_adapter_observation_from_host_consolidation(self):
        acc, doc, *_ = run_gpt002(threshold_source())
        self.assertEqual(doc["diagnostics"]["duplicates"], 2)  # adapter: repeated deliveries observed
        self.assertEqual(acc.host_counters["events_collapsed"], 2)  # host: deliveries consolidated
        self.assertEqual(acc.host_counters["apparent_clock_discrepancies"], 1)
        self.assertEqual(acc.host_counters["apparent_clock_discrepancy_deliveries"], 2)
        self.assertEqual(acc.host_counters["changes_collapsed"], 0)

    def test_repeated_deliveries_never_repeat_resource_changes(self):
        acc, doc, *_ = run_gpt002(threshold_source())
        self.assertEqual(len(doc["changes"]), 2)
        self.assertEqual({c["event_key"] for c in doc["changes"]}, {doc["events"][0]["event_key"]})
        self.assertEqual(claims(acc), [(I1, "modified", "requested"), (I2, "modified", "requested")])
        self.assertTrue(all(c.citations == 1 for c in acc.changes))

    def test_identities_and_digests_do_not_depend_on_the_number_of_deliveries(self):
        one, *_ = run_gpt002(fx([repeated()]))
        many, *_ = run_gpt002(threshold_source(copies=4, wait_before=(2, 4)))
        for a, b in zip(one.events, many.events):
            self.assertEqual((a.identity, a.provider_event_id, a.projection_digest, a.core_digest),
                             (b.identity, b.provider_event_id, b.projection_digest, b.core_digest))
        self.assertEqual([c.rci for c in one.changes], [c.rci for c in many.changes])
        self.assertEqual(len(many.events[0].deliveries), 4)

    def test_delivery_permutations_change_only_delivery_metadata(self):
        a, b = repeated(), ev(8, "StartInstances", "2026-01-01T00:00:30.000Z", (I3,))
        conflict = (ev(9, "StopInstances", "2026-01-01T00:00:40.000Z", (I1,)),
                    ev(9, "StartInstances", "2026-01-01T00:00:40.000Z", (I1,)))
        entries = [a, a, a, b, b, *conflict]
        signatures, deliveries = set(), set()
        for order in sorted(set(itertools.permutations(range(len(entries)))))[::7]:
            ordered = [entries[i] for i in order]
            acc, *_ = run_gpt002(fx(ordered[:3], ordered[3:5], ordered[5:]))
            signatures.add((tuple((e.identity, e.projection_digest, e.core_digest, len(e.deliveries))
                                  for e in acc.events), tuple(c.rci for c in acc.changes),
                            tuple(sorted(acc.refusals.items())), acc.host_counters["events_collapsed"],
                            acc.diagnostics["duplicates"]))
            deliveries.add(tuple(e.deliveries for e in acc.events))
        self.assertEqual(len(signatures), 1)
        self.assertGreater(len(deliveries), 1)
        (events, rcis, refusals, collapsed, duplicates), = signatures
        self.assertEqual([e[3] for e in events], [3, 2] if events[0][3] == 3 else [2, 3])
        self.assertEqual((len(rcis), dict(refusals)["event_conflicting_duplicate"], collapsed, duplicates),
                         (3, 2, 3, 3))

    def test_delivery_limits_drop_repeated_deliveries_before_events(self):
        source = fx([repeated(7, "2026-01-01T00:00:01.000Z", (I1,)), repeated(8, "2026-01-01T00:00:02.000Z", (I2,))],
                    [repeated(7, "2026-01-01T00:00:01.000Z", (I1,)), repeated(8, "2026-01-01T00:00:02.000Z", (I2,))])
        acc, doc, *_ = run_gpt002(source, limits=dict(LIMITS, max_resources=3))
        self.assertEqual(len(doc["events"]), 3)
        self.assertEqual(len(acc.events), 2)  # both provider events kept; one repeated delivery dropped
        self.assertEqual(claims(acc), [(I1, "modified", "requested"), (I2, "modified", "requested")])
        keys = {e["event_key"] for e in doc["events"]}
        self.assertTrue(all(c["event_key"] in keys for c in doc["changes"]))
        self.assertIn((INSTANCE_KEY, "changes", "limit_reached"), gapset(acc))
        self.assertEqual(units(acc)[(INSTANCE_KEY, "changes")], ("partial", "query_window"))


# --------------------------------------------------------------------------------------------- privacy

CANARIES = {name: "WPFOURACANARY" + name.upper() for name in (
    "principal", "role", "session", "accesskey", "issuer", "username", "outeruser", "outerkey", "useragent",
    "request", "userdata", "response", "error", "additional", "tag", "profile", "resourcetag")}
CANARY_IP = "192.0.2.77"


def canary_event(n, name="StopInstances", ids=(I1,), error=None):
    identity = {"type": "AssumedRole", "principalId": CANARIES["principal"],
                "arn": f"arn:aws:sts::{ACCOUNT}:assumed-role/{CANARIES['role']}/{CANARIES['session']}",
                "accessKeyId": CANARIES["accesskey"], "userName": CANARIES["username"],
                "sessionContext": {"sessionIssuer": {"userName": CANARIES["issuer"],
                                                     "arn": f"arn:aws:iam::{ACCOUNT}:role/{CANARIES['issuer']}"}}}
    changes = dict(userIdentity=identity, userAgent=CANARIES["useragent"], sourceIPAddress=CANARY_IP,
                   requestParameters={"instancesSet": CANARIES["request"], "userData": CANARIES["userdata"]},
                   responseElements={"credentials": CANARIES["response"]},
                   additionalEventData={"note": CANARIES["additional"]})
    if error:
        changes.update(errorCode=error, errorMessage=CANARIES["error"])
    entry = AF._with_record(ev(n, name, ids=ids), **changes)
    entry.update(Username=CANARIES["outeruser"], AccessKeyId=CANARIES["outerkey"])
    entry["Resources"].append({"ResourceType": "AWS::EC2::Instance", "ResourceName": ids[0],
                               "Tags": [{"Key": "owner", "Value": CANARIES["resourcetag"]}]})
    return entry


def canary_instance(iid):
    item = AF.instance(iid)
    item["Tags"] = [{"Key": "secret", "Value": CANARIES["tag"]}]
    item["IamInstanceProfile"] = {"Arn": f"arn:aws:iam::{ACCOUNT}:instance-profile/{CANARIES['profile']}"}
    return item


class ActorPrivacyTests(unittest.TestCase):
    def setUp(self):
        out, err = io.StringIO(), io.StringIO()
        inconsistent = AF._with_record(canary_event(4), eventName="StartInstances")  # refused copy
        source = fx([canary_event(1), canary_event(2, "TerminateInstances", error="Client.UnauthorizedOperation"),
                     canary_event(3, "RunInstances", ids=(I2, I3)), inconsistent],
                    instances=[canary_instance(I1), canary_instance(I2)], statuses=[AF.status(I1), AF.status(I2)])
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.acc, self.doc, self.raw, _ = run3(source)
        self.output = out.getvalue() + err.getvalue()

    def test_canaries_never_reach_results_diagnostics_or_output(self):
        self.assertEqual(len(self.acc.events), 3)
        self.assertEqual(self.output, "")
        rendered = (self.raw.decode("utf-8"), repr(self.acc), json.dumps(self.acc.diagnostics),
                    json.dumps(self.acc.refusals))
        for canary in CANARIES.values():
            for text in rendered:
                self.assertNotIn(canary, text)
        for value in strings(json.loads(self.raw)):  # field-aware: string fields only, never numbers
            self.assertNotIn(CANARY_IP, value)
            self.assertFalse(value.startswith("WPFOURACANARY"), value)

    def test_actor_records_are_non_present_and_the_principal_channel_is_empty(self):
        self.assertEqual(self.doc["principals"], [])
        self.assertEqual(self.acc.refusals["principal_invalid"], 0)
        for e in self.doc["events"]:
            self.assertEqual(e["actor"]["availability"], "withheld")
            self.assertEqual((e["actor"]["principal"], e["actor"]["issuer"], e["actor"]["kind"],
                              e["actor"]["via_service"]), (None, None, "unknown", False))
            self.assertEqual(e["native"], {})
        self.assertNotIn("actor_schemes", json.loads(self.raw))
        record = AF._with_record(ev(5), userIdentity=None)
        acc, doc, *_ = run3(fx([record]))
        self.assertEqual(doc["events"][0]["actor"]["availability"], "unknown")

    def test_host_refusal_messages_never_echo_provider_values(self):
        for edit in (lambda d: d["events"][0].update(native={"userAgent": CANARIES["useragent"]}),
                     lambda d: d["events"][0]["actor"].update(availability="present",
                                                               principal=CANARIES["principal"]),
                     lambda d: d.update(principals=[{"ref": CANARIES["principal"]}]),
                     lambda d: d["events"][0]["api"].update(name=CANARIES["request"])):
            doc = json.loads(self.raw)
            edit(doc)
            exc = refusal(validate3, doc, job3())
            self.assertIsNotNone(exc)
            for canary in CANARIES.values():
                self.assertNotIn(canary, str(exc))


# --------------------------------------------------------------------------------------------- coverage (P-2)

class CoverageTests(unittest.TestCase):
    def test_health_failure_keeps_inventory_complete(self):
        acc, *_ = run3("health_denied", job3(mode="scan"))
        u = units(acc)
        self.assertEqual(u[(INSTANCE_KEY, "inventory")], ("complete", "full_scan"))
        self.assertEqual(u[(INSTANCE_KEY, "relationships")], ("complete", "full_scan"))
        self.assertEqual(u[(INSTANCE_KEY, "health")], ("unknown", "none"))
        self.assertEqual(gapset(acc), {(INSTANCE_KEY, "health", "permission_denied")})

    def test_missing_status_evidence_is_never_healthy_or_complete(self):
        acc, doc, *_ = run3("inventory", job3(mode="scan"))
        i3 = [r for r in doc["resources"] if r["native"].get("InstanceId") == I3][0]
        self.assertEqual(i3["native"]["StatusChecks"], {"InstanceStatus": "unknown", "SystemStatus": "unknown"})
        self.assertEqual(units(acc)[(INSTANCE_KEY, "health")], ("partial", "full_scan"))
        self.assertEqual(gapset(acc), {(INSTANCE_KEY, "health", "invalid_response")})

    def test_complete_health_needs_every_reading_and_then_the_scan_is_complete(self):
        acc, *_ = run3(fx(statuses=[AF.status(I1), AF.status(I2), AF.status(I3, inst="impaired")]),
                       job3(mode="scan"))
        self.assertEqual(units(acc)[(INSTANCE_KEY, "health")], ("complete", "full_scan"))
        self.assertEqual((acc.status, acc.gaps), ("complete", ()))

    def test_changes_are_at_most_partial_by_query_window_with_a_continuity_gap(self):
        acc, *_ = run3("watch_changes")
        self.assertEqual(units(acc)[(INSTANCE_KEY, "changes")], ("partial", "query_window"))
        self.assertIn((INSTANCE_KEY, "changes", "continuity_gap"), gapset(acc))
        acc, *_ = run3(fx([]))  # no events at all is still never evidence of no change
        self.assertEqual(units(acc)[(INSTANCE_KEY, "changes")], ("partial", "query_window"))

    def test_a_whole_stream_failure_affects_every_derived_capability(self):
        acc, *_ = run3("partial_permission")
        u, g = units(acc), gapset(acc)
        for cap in ("inventory", "relationships", "health"):
            self.assertEqual(u[(INSTANCE_KEY, cap)], ("unknown", "none"))
            self.assertIn((INSTANCE_KEY, cap, "permission_denied"), g)
        for t in ("vpc", "subnet", "securityGroup"):
            self.assertEqual(u[(t, "inventory")], ("complete", "full_scan"))

    def test_each_capability_fails_independently(self):
        status_bad = AF.status(I1)
        status_bad["InstanceId"] = ["unhashable"]
        cases = {
            "health throttled": ({"ec2:DescribeInstanceStatus": [AF.err(400, "RequestLimitExceeded")] * 4},
                                 {"health": ("unknown", "throttled")}),
            "health unavailable": ({"ec2:DescribeInstanceStatus": [AF.err(503, "Unavailable")] * 4},
                                   {"health": ("unknown", "api_unavailable")}),
            "health malformed record": ({"ec2:DescribeInstanceStatus": [AF.ok({"InstanceStatuses": [
                status_bad, AF.status(I2), AF.status(I3)]})]}, {"health": ("partial", "invalid_response")}),
            "inventory repeated token": ({"ec2:DescribeInstances#page-2": [AF.ok({"Reservations": [],
                                                                                  "NextToken": "page-2"})]},
                                         {"inventory": ("unknown", "invalid_response"),
                                          "relationships": ("unknown", "invalid_response"),
                                          "health": ("unknown", "invalid_response")}),
            "cloudtrail denied": ({"cloudtrail:LookupEvents": [AF.err(403, "AccessDeniedException")]},
                                  {"changes": ("unknown", "permission_denied")}),
            "cloudtrail throttled": ({"cloudtrail:LookupEvents": [AF.err(400, "ThrottlingException")] * 4},
                                     {"changes": ("unknown", "throttled")}),
            "cloudtrail malformed body": ({"cloudtrail:LookupEvents": [{"status": 200,
                                                                        "raw": '{"Events": [], "Events": []}'}]},
                                          {"changes": ("unknown", "invalid_response")}),
            "cloudtrail malformed record": ({"cloudtrail:LookupEvents": [AF.ok({"Events": [
                dict(ev(1), CloudTrailEvent="{not json")]})]}, {"changes": ("partial", "invalid_response")}),
        }
        for label, (extra, expected) in cases.items():
            with self.subTest(case=label):
                acc, *_ = run3(fx([], extra=extra))
                u, g = units(acc), gapset(acc)
                for cap, (outcome, reason) in expected.items():
                    self.assertEqual(u[(INSTANCE_KEY, cap)][0], outcome)
                    self.assertIn((INSTANCE_KEY, cap, reason), g)
                for cap in {"inventory", "relationships"} - set(expected):
                    self.assertEqual(u[(INSTANCE_KEY, cap)], ("complete", "full_scan"))
                if "changes" not in expected:
                    self.assertEqual(u[(INSTANCE_KEY, "changes")], ("partial", "query_window"))

    def test_cloudtrail_pagination_delivers_every_page(self):
        acc, *_ = run3(fx([ev(1, ids=(I1,))], [ev(2, ids=(I2,))], [ev(3, ids=(I3,))]))
        self.assertEqual(sorted(e.deliveries[0][0] for e in acc.events), [1, 2, 3])
        self.assertEqual(units(acc)[(INSTANCE_KEY, "changes")], ("partial", "query_window"))


# --------------------------------------------------------------------------------------------- bounds

class BoundsTests(unittest.TestCase):
    def test_event_limit_drops_whole_newest_events(self):
        events = [ev(n, when=f"2026-01-01T00:00:{n:02d}.000Z") for n in range(1, 11)]
        acc, doc, *_ = run3(fx(events), job3(limits=dict(LIMITS, max_resources=8)))
        self.assertEqual(sorted(e.record["provider_event"]["id"] for e in acc.events), [guid(n) for n in range(1, 9)])
        keys = {e["event_key"] for e in doc["events"]}
        self.assertTrue(all(c["event_key"] in keys for c in doc["changes"]))
        self.assertIn((INSTANCE_KEY, "changes", "limit_reached"), gapset(acc))

    def test_change_limit_never_splits_a_multi_instance_event(self):
        events = [ev(1, "RunInstances", "2026-01-01T00:00:01.000Z", (I1, I2, I3, I4)),
                  ev(2, "StopInstances", "2026-01-01T00:00:02.000Z", (I1, I2, I3)),
                  ev(3, "StartInstances", "2026-01-01T00:00:03.000Z", (I1, I2))]
        acc, doc, *_ = run3(fx(events), job3(limits=dict(LIMITS, max_resources=8)))
        self.assertEqual(len(acc.events), 2)
        self.assertEqual(len(acc.changes), 7)
        keys = {e["event_key"] for e in doc["events"]}
        self.assertTrue(all(c["event_key"] in keys for c in doc["changes"]))
        self.assertIn((INSTANCE_KEY, "changes", "limit_reached"), gapset(acc))

    def test_resource_limit_reduces_inventory_and_its_dependents(self):
        acc, *_ = run3("inventory", job3(mode="scan", limits=dict(LIMITS, max_resources=3)))
        u = units(acc)
        self.assertEqual(len(acc.resources), 3)
        for cap in ("inventory", "relationships", "health"):
            self.assertEqual(u[(INSTANCE_KEY, cap)][0], "partial")
            self.assertIn((INSTANCE_KEY, cap, "limit_reached"), gapset(acc))

    def test_relationship_limit_reports_relationships_partial(self):
        groups = tuple(f"sg-0c{n:06x}" for n in range(1, 17))
        acc, doc, *_ = run3(fx(instances=[AF.instance(I1, groups=groups)], statuses=[AF.status(I1)]),
                            job3(types=(S.INSTANCE,), mode="scan", limits=dict(LIMITS, max_resources=2)))
        self.assertEqual(len(doc["relationships"]), 16)
        self.assertEqual(units(acc)[(INSTANCE_KEY, "relationships")], ("partial", "full_scan"))
        self.assertEqual(units(acc)[(INSTANCE_KEY, "inventory")], ("complete", "full_scan"))
        self.assertEqual(gapset(acc), {(INSTANCE_KEY, "relationships", "limit_reached")})

    def test_output_byte_limit_keeps_referential_integrity(self):
        full, _ = produce("watch_changes", job3().document)
        limit = len(V.encode(full)) - 1
        acc, doc, *_ = run3("watch_changes", job3(limits=dict(LIMITS, max_output_bytes=limit)))
        self.assertEqual((doc["events"], doc["changes"]), ([], []))
        self.assertEqual(units(acc)[(INSTANCE_KEY, "changes")], ("unknown", "none"))
        self.assertIn((INSTANCE_KEY, "changes", "limit_reached"), gapset(acc))
        acc, doc, *_ = run3("watch_changes", job3(limits=dict(LIMITS, max_output_bytes=1500)))
        self.assertEqual(acc.status, "failed")
        self.assertEqual(acc.gaps, ((None, None, None, "limit_reached"),))

    def test_page_limit_retry_budget_and_runtime_deadline(self):
        acc, *_ = run3(fx(*[[] for _ in range(A.MAX_PAGES + 1)]))
        self.assertIn((INSTANCE_KEY, "changes", "limit_reached"), gapset(acc))
        self.assertEqual(units(acc)[(INSTANCE_KEY, "changes")], ("unknown", "none"))
        acc, *_ = run3(fx([]), job3(limits=dict(LIMITS, max_runtime_ms=21_000)))
        self.assertIn((INSTANCE_KEY, "changes", "timeout"), gapset(acc))
        self.assertEqual(units(acc)[(INSTANCE_KEY, "changes")], ("unknown", "none"))

    def test_malformed_event_bodies_are_typed_gaps(self):
        for raw in ('{"Events": [], "Events": []}', '{"Events": [NaN]}', '{"Events": [1e400]}',
                    '{"Events": ["\\ud800"]}', '[]', '{}', '{"Events": {}}', '\xff'):
            with self.subTest(raw=raw):
                acc, *_ = run3(fx(extra={"cloudtrail:LookupEvents": [{"status": 200, "raw": raw}]}))
                self.assertEqual(units(acc)[(INSTANCE_KEY, "changes")], ("unknown", "none"))
                self.assertIn((INSTANCE_KEY, "changes", "invalid_response"), gapset(acc))
                self.assertEqual(units(acc)[(INSTANCE_KEY, "inventory")], ("complete", "full_scan"))

    def test_invalid_and_unhashable_identifiers_are_refused_without_a_crash(self):
        def edit(n, **fields):
            entry = ev(n)
            entry.update(fields)
            return entry
        entries = [edit(1, EventId=[guid(1)]), edit(2, EventId=7), edit(3, EventName={"n": 1}),
                   edit(4, EventTime=["2026"]), edit(5, CloudTrailEvent={"eventID": guid(5)}),
                   edit(6, ReadOnly=None), ev(7)]
        acc, *_ = run3(fx(entries))
        self.assertEqual([e.record["provider_event"]["id"] for e in acc.events], [guid(7)])
        self.assertEqual(sum(acc.refusals.values()), 6)

    def test_repeated_event_pagination_tokens(self):
        extra = {"cloudtrail:LookupEvents": [AF.ok({"Events": [ev(1)], "NextToken": "t1"})],
                 "cloudtrail:LookupEvents#t1": [AF.ok({"Events": [], "NextToken": "t1"})]}
        acc, *_ = run3(fx(extra=extra))
        self.assertEqual(acc.events, ())
        self.assertEqual(units(acc)[(INSTANCE_KEY, "changes")], ("unknown", "none"))
        self.assertIn((INSTANCE_KEY, "changes", "invalid_response"), gapset(acc))


# --------------------------------------------------------------------------------------------- vector matrix

ADAPTER_SIDE = {"V03": "test_v03_adapter_withholds_the_foreign_reference_and_keeps_the_event",
                "V05": "test_v05_conflicting_copies_are_all_withheld",
                "V59": "test_v59_v60_properties_hold_for_acquisition_output_under_every_permutation",
                "V60": "test_v59_v60_properties_hold_for_acquisition_output_under_every_permutation"}


class VectorMatrixTests(unittest.TestCase):
    def test_v03_and_v05_are_executable_on_both_the_adapter_and_the_host_side(self):
        import test_protocol_v3 as PV  # the 0.3 host vectors (same test directory)
        names = {n for cls in (ScopeTests, DuplicateTests) for n in dir(cls) if n.startswith("test_")}
        host = {n for obj in vars(PV).values() if isinstance(obj, type) and issubclass(obj, unittest.TestCase)
                for n in dir(obj) if n.startswith("test_")}
        for vid, name in ADAPTER_SIDE.items():
            self.assertIn(name, names, vid)
            self.assertEqual(PV.VECTOR_MATRIX[vid][0], PV.IMPLEMENTED, vid)
            self.assertIn(PV.VECTOR_MATRIX[vid][1], host, vid)
        self.assertNotIn("V03", PV.PARTIAL)
        self.assertNotIn("V05", PV.PARTIAL)
        self.assertIn("V18", PV.PARTIAL)  # principal-reference verification stays WP3
        self.assertEqual(PV.VECTOR_MATRIX["V15"][0], PV.WP3)


if __name__ == "__main__":
    unittest.main()
