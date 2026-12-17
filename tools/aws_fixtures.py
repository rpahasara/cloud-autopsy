"""Generator of the synthetic AWS EC2 adapter fixtures (CA-MS-06 Tier 1 synthetic stage). Synthetic only.

Every identifier and value is invented. Account ``000000000000`` is the synthetic binding's account and
``000000000001`` the synthetic "other" account; neither is a real AWS account. Values containing ``PLANTED``
stand for sensitive provider data (tags, user data, addresses, ARNs, CloudTrail identities and request
parameters) that must never reach a result, evidence, diagnostic or event: tests search for the marker.

    python -I tools/aws_fixtures.py           # check the checked-in fixtures against this generator
    python -I tools/aws_fixtures.py --write   # regenerate them
"""

import json
import sys
from pathlib import Path

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "src/cloud_autopsy/worker/adapters/aws_adapter/fixtures"
VERSION = "ca-aws-fixture/0.1"
ACCOUNT, OTHER, REGION = "000000000000", "000000000001", "us-east-1"
VPC = "vpc-0a000001"
SUBNETS = ("subnet-0b000001", "subnet-0b000002")
GROUPS = ("sg-0c000001", "sg-0c000002")
def iid(n):
    return f"i-0d{n:015x}"  # 17 hexadecimal digits, the long EC2 form


I1, I2, I3, I4 = iid(1), iid(2), iid(3), iid(4)


def ok(body, **extra):
    return {"status": 200, "body": body, **extra}


def err(status, code, headers=None):
    out = {"status": status, "error": code}
    if headers:
        out["headers"] = headers
    return out


def vpc(vpc_id=VPC, owner=ACCOUNT):
    return {"VpcId": vpc_id, "OwnerId": owner, "CidrBlock": "10.0.0.0/16", "State": "available", "IsDefault": False,
            "DhcpOptionsId": "dopt-0e000001", "InstanceTenancy": "default",
            "Tags": [{"Key": "owner-email", "Value": "PLANTED-owner@example.invalid"}]}


def subnet(subnet_id, az="us-east-1a", owner=ACCOUNT):
    return {"SubnetId": subnet_id, "OwnerId": owner, "VpcId": VPC, "CidrBlock": "10.0.1.0/24",
            "AvailabilityZone": az, "State": "available", "MapPublicIpOnLaunch": False,
            "SubnetArn": f"arn:aws:ec2:{REGION}:{owner}:subnet/{subnet_id}-PLANTED"}


def group(group_id, name):
    return {"GroupId": group_id, "OwnerId": ACCOUNT, "GroupName": name, "VpcId": VPC,
            "Description": "PLANTED description",
            "IpPermissions": [{"IpProtocol": "tcp", "FromPort": 22, "ToPort": 22,
                               "IpRanges": [{"CidrIp": "203.0.113.7/32", "Description": "PLANTED admin"}]}]}


def instance(instance_id, state="running", subnet_id=SUBNETS[0], groups=(GROUPS[0],), az="us-east-1a",
             launch="2026-01-01T00:00:00.000Z"):
    return {"InstanceId": instance_id, "InstanceType": "t3.micro", "State": {"Code": 16, "Name": state},
            "Placement": {"AvailabilityZone": az, "Tenancy": "default"}, "LaunchTime": launch,
            "SubnetId": subnet_id, "VpcId": VPC, "SecurityGroups": [{"GroupId": g, "GroupName": "PLANTED-name"}
                                                                   for g in groups],
            "KeyName": "PLANTED-key", "PrivateIpAddress": "10.0.1.10", "PublicIpAddress": "198.51.100.10",
            "IamInstanceProfile": {"Arn": f"arn:aws:iam::{ACCOUNT}:instance-profile/PLANTED"},
            "UserData": "PLANTED-user-data-secret",
            "Tags": [{"Key": "db-password", "Value": "PLANTED-secret-value"}],
            "NetworkInterfaces": [{"NetworkInterfaceId": "eni-0f000001", "PrivateIpAddress": "10.0.1.10"}]}


def reservation(instances, owner=ACCOUNT):
    return {"ReservationId": "r-0e00000000000001", "OwnerId": owner, "Instances": instances}


def status(instance_id, inst="ok", system="ok"):
    return {"InstanceId": instance_id, "AvailabilityZone": "us-east-1a",
            "InstanceState": {"Code": 16, "Name": "running"},
            "InstanceStatus": {"Status": inst, "Details": [{"Name": "reachability", "Status": "passed"}]},
            "SystemStatus": {"Status": system, "Details": [{"Name": "reachability", "Status": "passed"}]}}


def event(event_id, name, when, ids, account=ACCOUNT, region=REGION, error=None, read_only=False):
    # The embedded record states the event time in whole seconds, as CloudTrail records do; the outer
    # LookupEvents time may carry more digits. Both describe one event and must agree (AWS-GPT-002).
    record = {"eventVersion": "1.10", "eventID": event_id, "eventName": name, "eventTime": when[:19] + "Z",
              "eventSource": "ec2.amazonaws.com", "eventType": "AwsApiCall",
              "recipientAccountId": account, "awsRegion": region, "readOnly": read_only,
              "userIdentity": {"type": "IAMUser", "arn": f"arn:aws:iam::{account}:user/PLANTED-actor",
                               "accessKeyId": "PLANTED-key-id"},
              "requestParameters": {"userData": "PLANTED-request-secret"},
              "sourceIPAddress": "192.0.2.44"}
    if error:
        record["errorCode"] = error
        record["errorMessage"] = "synthetic failure"
    return {"EventId": event_id, "EventName": name, "EventTime": when, "EventSource": "ec2.amazonaws.com",
            "ReadOnly": "true" if read_only else "false", "Username": "PLANTED-actor",
            "AccessKeyId": "PLANTED-key-id",
            "Resources": [{"ResourceType": "AWS::EC2::Instance", "ResourceName": i} for i in ids],
            "CloudTrailEvent": json.dumps(record, sort_keys=True)}


def eid(n):
    return f"0000000{n}-0000-4000-8000-00000000000{n}"


def network():
    return {"ec2:DescribeVpcs": [ok({"Vpcs": [vpc()]})],
            "ec2:DescribeSubnets": [ok({"Subnets": [subnet(s) for s in SUBNETS]})],
            "ec2:DescribeSecurityGroups": [ok({"SecurityGroups": [group(GROUPS[0], "web"),
                                                                  group(GROUPS[1], "db")]})]}


def instances_paged():
    return {"ec2:DescribeInstances": [ok({"Reservations": [reservation([instance(I1),
                                                                        instance(I2, subnet_id=SUBNETS[1],
                                                                                 groups=GROUPS, az="us-east-1b")])],
                                          "NextToken": "page-2"})],
            "ec2:DescribeInstances#page-2": [ok({"Reservations": [reservation([instance(I3, state="stopped")])]})],
            "ec2:DescribeInstanceStatus": [ok({"InstanceStatuses": [status(I1), status(I2, inst="impaired")]})]}


def doc(fixture_id, description, responses):
    return {"fixture_version": VERSION, "synthetic": True, "fixture_id": fixture_id, "description": description,
            "responses": responses}


def inventory():
    return doc("inventory", "Complete scan: one VPC, two subnets, two security groups, three instances on two "
               "pages; status checks for two instances (the stopped one stays unknown)",
               {**network(), **instances_paged()})


def watch_changes():
    events = [event(eid(4), "RunInstances", "2026-01-01T00:00:10.000Z", [I4]),
              event(eid(4), "RunInstances", "2026-01-01T00:00:10.000Z", [I4]),          # identical duplicate
              event(eid(3), "TerminateInstances", "2026-01-01T00:00:07.000Z", [I2],
                    error="Client.UnauthorizedOperation"),                                # failed call: no change
              event(eid(2), "DescribeInstances", "2026-01-01T00:00:06.000Z", [I1], read_only=True),
              event(eid(1), "StopInstances", "2026-01-01T00:00:05.000Z", [I3])]
    return doc("watch_changes", "Inventory, then CloudTrail events newest first: RunInstances (twice, same event), "
               "a failed TerminateInstances, a read-only event and StopInstances",
               {**network(), **instances_paged(), "cloudtrail:LookupEvents": [ok({"Events": events})]})


def watch_invalid_events():
    bad_id = event(eid(5), "StopInstances", "2026-01-01T00:00:09.000Z", [I1])
    bad_id["EventId"] = ["not", "hashable"]
    events = [event(eid(6), "StopInstances", "2026-01-01T00:00:08.000Z", [I1], account=OTHER),  # other account
              bad_id,
              event(eid(7), "StopInstances", "2026-01-01T00:00:03.000Z", [I1]),
              event(eid(8), "StartInstances", "2026-01-01T00:00:04.000Z", [I1]),  # newer after older: anomaly
              event(eid(9), "StopInstances", "2026-02-01T00:00:00.000Z", [I1]),  # outside the window
              event(eid(1), "StopInstances", "2026-01-01T00:00:02.000Z", ["i-NOTVALID"])]
    return doc("watch_invalid_events", "CloudTrail events: another account, an unhashable event ID, an ordering "
               "anomaly, an event outside the window and an invalid instance ID",
               {**network(), **instances_paged(), "cloudtrail:LookupEvents": [ok({"Events": events})]})


def _with_record(ev, **changes):
    """A deliberately malformed copy of ``ev`` whose embedded record differs as given (AWS-GPT-002 inputs)."""
    record = json.loads(ev["CloudTrailEvent"])
    for key, value in changes.items():
        if value is None:
            record.pop(key, None)
        else:
            record[key] = value
    return dict(ev, CloudTrailEvent=json.dumps(record, sort_keys=True))


def watch_inconsistent_events():
    """Supported semantics: one valid event whose outer time has more digits than the record's whole second
    (consistent). Deliberately malformed: every other event contradicts its embedded record."""
    base = event(eid(1), "StopInstances", "2026-01-01T00:00:09.250Z", [I3])
    events = [base,
              _with_record(event(eid(2), "StopInstances", "2026-01-01T00:00:08.000Z", [I1]), eventID=eid(9)),
              _with_record(event(eid(3), "StopInstances", "2026-01-01T00:00:07.000Z", [I1]),
                           eventName="StartInstances"),
              _with_record(event(eid(4), "StopInstances", "2026-01-01T00:00:06.000Z", [I1]),
                           eventTime="2026-01-01T00:00:01Z"),
              _with_record(event(eid(5), "StopInstances", "2026-01-01T00:00:05.000Z", [I1]),
                           eventSource="s3.amazonaws.com"),
              _with_record(event(eid(6), "StopInstances", "2026-01-01T00:00:04.000Z", [I1]), readOnly=True),
              _with_record(event(eid(7), "StopInstances", "2026-01-01T00:00:03.000Z", [I1]),
                           awsRegion="eu-west-1"),
              _with_record(event(eid(8), "StopInstances", "2026-01-01T00:00:02.000Z", [I1]),
                           errorMessage="message without a code")]
    return doc("watch_inconsistent_events", "CloudTrail events: one valid event (outer time with milliseconds, "
               "record in whole seconds) and seven whose embedded record contradicts the outer fields (event ID, "
               "name, time, source, read-only flag, region, error message without error code)",
               {**network(), **instances_paged(), "cloudtrail:LookupEvents": [ok({"Events": events})]})


def throttled_recovers():
    return doc("throttled_recovers", "DescribeVpcs throttled once with Retry-After: 2, then answers",
               {"ec2:DescribeVpcs": [err(400, "RequestLimitExceeded", {"Retry-After": "2"}), ok({"Vpcs": [vpc()]})]})


def throttled():
    return doc("throttled", "DescribeVpcs throttled on every attempt (retry budget exhausted)",
               {"ec2:DescribeVpcs": [err(400, "RequestLimitExceeded", {"Retry-After": "1"})] * 4})


def permission_denied():
    return doc("permission_denied", "DescribeInstances denied (UnauthorizedOperation)",
               {"ec2:DescribeInstances": [err(403, "UnauthorizedOperation")]})


def partial_permission():
    return doc("partial_permission", "Network types listed; DescribeInstances denied",
               {**network(), "ec2:DescribeInstances": [err(403, "UnauthorizedOperation")]})


def health_denied():
    responses = {**network(), **instances_paged()}
    responses["ec2:DescribeInstanceStatus"] = [err(403, "UnauthorizedOperation")]
    return doc("health_denied", "Inventory complete; DescribeInstanceStatus denied, so health stays unknown",
               responses)


def api_unavailable():
    return doc("api_unavailable", "DescribeVpcs answers 503 on every attempt, then the transport times out",
               {"ec2:DescribeVpcs": [err(503, "Unavailable")] * 4,
                "ec2:DescribeSubnets": [{"fail": "timeout"}] * 4})


def malformed_body():
    return doc("malformed_body", "DescribeVpcs body with a duplicate key",
               {"ec2:DescribeVpcs": [{"status": 200, "raw": '{"Vpcs": [], "Vpcs": []}'}]})


def oversized_response():
    return doc("oversized_response", "DescribeVpcs body larger than the response limit",
               {"ec2:DescribeVpcs": [ok({"Vpcs": [vpc()]}, pad=270_000)]})


def token_repeated():
    return doc("token_repeated", "DescribeVpcs pagination returns the same NextToken twice",
               {"ec2:DescribeVpcs": [ok({"Vpcs": [vpc()], "NextToken": "t1"})],
                "ec2:DescribeVpcs#t1": [ok({"Vpcs": [], "NextToken": "t1"})]})


def token_malformed():
    return doc("token_malformed", "DescribeVpcs returns a non-string NextToken",
               {"ec2:DescribeVpcs": [ok({"Vpcs": [vpc()], "NextToken": {"n": 1}})]})


def token_expired():
    return doc("token_expired", "DescribeVpcs pagination token expires once; the listing restarts and completes",
               {"ec2:DescribeVpcs": [ok({"Vpcs": [vpc()], "NextToken": "t1"}), ok({"Vpcs": [vpc()]})],
                "ec2:DescribeVpcs#t1": [err(400, "InvalidNextToken")]})


def token_expired_twice():
    return doc("token_expired_twice", "DescribeVpcs pagination token expires on both attempts",
               {"ec2:DescribeVpcs": [ok({"Vpcs": [vpc()], "NextToken": "t1"})] * 2,
                "ec2:DescribeVpcs#t1": [err(400, "InvalidNextToken")] * 2})


def invalid_items():
    def with_id(value):
        item = instance(I1)
        if value is KeyError:
            del item["InstanceId"]
        else:
            item["InstanceId"] = value
        return item

    bad = [with_id(v) for v in ([iid(0x9)], {"id": "x"}, 7, True, None, KeyError, "i-XYZ", "")]
    wrong_region = instance(iid(0xa), az="eu-west-1a")
    bad_time = instance(iid(0xb), launch="2026-13-45T99:00:00Z")
    conflict_a, conflict_b = instance(iid(0xc)), instance(iid(0xc), state="stopped")
    good = instance(I1)
    return doc("invalid_items", "Instances with malformed and unhashable IDs, another account, another region, "
               "an invalid timestamp, conflicting and identical duplicates, and one valid instance",
               {"ec2:DescribeInstances": [ok({"Reservations": [
                   reservation(bad + [wrong_region, bad_time, conflict_a, conflict_b, good, dict(good)]),
                   reservation([instance(iid(0xd))], owner=OTHER),
                   "not a reservation"]})]})


SCENARIOS = {f.__name__: f for f in (
    inventory, watch_changes, watch_invalid_events, watch_inconsistent_events, throttled_recovers, throttled, permission_denied,
    partial_permission, health_denied, api_unavailable, malformed_body, oversized_response, token_repeated,
    token_malformed, token_expired, token_expired_twice, invalid_items)}


def render(name):
    return (json.dumps(SCENARIOS[name](), indent=1, sort_keys=True) + "\n").encode("utf-8")


def main(argv):
    write = argv[1:] == ["--write"]
    stale = []
    for name in sorted(SCENARIOS):
        path = FIXTURE_DIR / f"{name}.json"
        data = render(name)
        if write:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        elif not path.is_file() or path.read_bytes() != data:
            stale.append(name)
    extra = sorted(p.stem for p in FIXTURE_DIR.glob("*.json") if p.stem not in SCENARIOS)
    if stale or extra:
        print("stale fixtures:", ", ".join(stale + extra))
        return 1
    print(f"{len(SCENARIOS)} fixtures {'written' if write else 'identical'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
