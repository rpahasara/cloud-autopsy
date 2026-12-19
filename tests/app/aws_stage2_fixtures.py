"""Synthetic AWS Stage 2 fixtures (``ca-aws-fixture/0.1`` documents built in memory). Synthetic data only.

Every identifier and value is invented; the accounts are the reserved synthetic values of ``tools/aws_fixtures``.
Each provider object carries **planted canaries** in every forbidden category (DNS names, addresses, endpoints,
master user names and secrets, KMS keys, roles, certificates, tags, health-check paths, target descriptions,
IP and Lambda targets, classic load balancers, launch templates, free-text reasons and statuses, request
parameters, response elements, identities, error messages). Canary strings contain ``PLANTED`` or one of the
documentation IP addresses in ``CANARY_VALUES``; none may appear in any output.
"""

import json
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2] / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import aws_fixtures as AF  # noqa: E402

ACCOUNT, OTHER, REGION, VPC, SUBNETS, GROUPS = AF.ACCOUNT, AF.OTHER, AF.REGION, AF.VPC, AF.SUBNETS, AF.GROUPS
I1, I2, I3, I4 = AF.I1, AF.I2, AF.I3, AF.I4
ok, err = AF.ok, AF.err
ELB, AUTOSCALING, RDS, EC2 = ("elasticloadbalancing.amazonaws.com", "autoscaling.amazonaws.com",
                              "rds.amazonaws.com", "ec2.amazonaws.com")
CANARY_VALUES = ("PLANTED", "198.51.100.77", "198.51.100.78", "203.0.113.9", "10.0.1.10", "elb.example.invalid",
                 "rds.example.invalid")


def lb_arn(name="web", n=1, account=ACCOUNT, region=REGION, kind="app", partition="aws"):
    return f"arn:{partition}:elasticloadbalancing:{region}:{account}:loadbalancer/{kind}/{name}/{n:016x}"


def tg_arn(name="web-tg", n=1, account=ACCOUNT, region=REGION, partition="aws"):
    return f"arn:{partition}:elasticloadbalancing:{region}:{account}:targetgroup/{name}/{n:016x}"


def asg_arn(name="web-asg", n=1, account=ACCOUNT, region=REGION):
    return (f"arn:aws:autoscaling:{region}:{account}:autoScalingGroup:{n:08x}-0000-4000-8000-{n:012x}:"
            f"autoScalingGroupName/{name}")


def dbi(n):
    return f"db-SYNTH{n:021d}"


def db_arn(name="orders", account=ACCOUNT, region=REGION):
    return f"arn:aws:rds:{region}:{account}:db:{name}"


def load_balancer(arn=None, kind="application", state="active", subnets=SUBNETS, groups=(GROUPS[0],),
                  scheme="internet-facing", zone="us-east-1a"):
    arn = arn or lb_arn()
    out = {"LoadBalancerArn": arn, "LoadBalancerName": arn.split("/")[-2], "Type": kind, "Scheme": scheme,
           "State": {"Code": state, "Reason": "PLANTED state reason"}, "VpcId": VPC,
           "DNSName": "PLANTED-web.elb.example.invalid", "CanonicalHostedZoneId": "ZPLANTED0000001",
           "CreatedTime": "2026-01-01T00:00:00.000Z", "IpAddressType": "ipv4",
           "AvailabilityZones": [{"ZoneName": zone, "SubnetId": s,
                                  "LoadBalancerAddresses": [{"IpAddress": "198.51.100.77",
                                                             "AllocationId": "eipalloc-PLANTED"}]}
                                 for s in subnets]}
    if groups is not None:
        out["SecurityGroups"] = list(groups)
    return out


def target_group(arn=None, target_type="instance", lbs=None, protocol="HTTP", port=80, vpc=VPC):
    arn = arn or tg_arn()
    out = {"TargetGroupArn": arn, "TargetGroupName": arn.split("/")[-2], "TargetType": target_type,
           "LoadBalancerArns": list(lbs if lbs is not None else (lb_arn(),)), "HealthCheckPath": "/PLANTED-health",
           "HealthCheckProtocol": "HTTP", "Matcher": {"HttpCode": "200"}, "HealthCheckEnabled": True,
           "IpAddressType": "ipv4"}
    if protocol is not None:
        out["Protocol"], out["Port"] = protocol, port
    if vpc is not None:
        out["VpcId"] = vpc
    return out


def target(target_id, state="healthy", reason=None, port=80):
    health = {"State": state, "Description": "PLANTED target description"}
    if reason is not None:
        health["Reason"] = reason
    return {"Target": {"Id": target_id, "Port": port}, "HealthCheckPort": str(port), "TargetHealth": health,
            "AnomalyDetection": {"Result": "normal", "MitigationInEffect": "no"}}


def asg(arn=None, members=((I1, "InService", "Healthy"),), subnets=SUBNETS, tgs=None, sizes=(1, 3, 1)):
    arn = arn or asg_arn()
    return {"AutoScalingGroupARN": arn, "AutoScalingGroupName": arn.rsplit("/", 1)[1],
            "MinSize": sizes[0], "MaxSize": sizes[1], "DesiredCapacity": sizes[2],
            "Instances": [{"InstanceId": i, "LifecycleState": life, "HealthStatus": health,
                           "AvailabilityZone": "us-east-1a", "ProtectedFromScaleIn": False,
                           "LaunchTemplate": {"LaunchTemplateName": "PLANTED-lt"}}
                          for i, life, health in members],
            "VPCZoneIdentifier": ",".join(subnets), "TargetGroupARNs": list(tgs if tgs is not None else (tg_arn(),)),
            "LoadBalancerNames": ["PLANTED-classic-lb"], "HealthCheckType": "ELB", "DefaultCooldown": 300,
            "AvailabilityZones": ["us-east-1a"], "CreatedTime": "2026-01-01T00:00:00.000Z",
            "LaunchTemplate": {"LaunchTemplateId": "lt-0PLANTED", "LaunchTemplateName": "PLANTED-lt"},
            "ServiceLinkedRoleARN": f"arn:aws:iam::{ACCOUNT}:role/PLANTED-role",
            "Tags": [{"Key": "secret", "Value": "PLANTED-tag-value"}]}


def db_instance(resource_id=None, name="orders", engine="postgres", status="available", arn=None, zone="us-east-1a",
                subnets=SUBNETS, groups=(GROUPS[0],), multi_az=False):
    return {"DbiResourceId": resource_id or dbi(1), "DBInstanceIdentifier": name, "DBInstanceArn": arn or db_arn(name),
            "Engine": engine, "EngineVersion": "16.3", "DBInstanceClass": "db.t4g.micro", "DBInstanceStatus": status,
            "AvailabilityZone": zone, "MultiAZ": multi_az, "PubliclyAccessible": True,
            "Endpoint": {"Address": "PLANTED-orders.rds.example.invalid", "Port": 5432, "HostedZoneId": "ZPLANTED"},
            "MasterUsername": "PLANTED-admin",
            "MasterUserSecret": {"SecretArn": f"arn:aws:secretsmanager:{REGION}:{ACCOUNT}:secret:PLANTED-secret",
                                 "SecretStatus": "active"},
            "KmsKeyId": f"arn:aws:kms:{REGION}:{ACCOUNT}:key/PLANTED-key",
            "MonitoringRoleArn": f"arn:aws:iam::{ACCOUNT}:role/PLANTED-monitoring",
            "CACertificateIdentifier": "PLANTED-ca", "CertificateDetails": {"CAIdentifier": "PLANTED-ca"},
            "DBName": "PLANTED_db", "TagList": [{"Key": "password", "Value": "PLANTED-tag"}],
            "DBSubnetGroup": {"DBSubnetGroupName": "PLANTED-subnet-group", "DBSubnetGroupDescription": "PLANTED",
                              "VpcId": VPC, "SubnetGroupStatus": "Complete",
                              "Subnets": [{"SubnetIdentifier": s, "SubnetAvailabilityZone": {"Name": "us-east-1a"},
                                           "SubnetStatus": "Active"} for s in subnets]},
            "VpcSecurityGroups": [{"VpcSecurityGroupId": g, "Status": "active"} for g in groups]}


def event(event_id, service, name, when="2026-01-01T00:00:10.000Z", resources=(), embedded=None, response=None,
          account=ACCOUNT, region=REGION, error=None, read_only=False):
    """One ``LookupEvents`` entry. ``resources`` are ``(ResourceType, ResourceName)`` pairs; ``embedded`` the
    record's optional ``resources``; ``response`` its ``responseElements`` (canaries are added to it)."""
    record = {"eventVersion": "1.10", "eventID": event_id, "eventName": name, "eventTime": when[:19] + "Z",
              "eventSource": service, "eventType": "AwsApiCall", "recipientAccountId": account,
              "awsRegion": region, "readOnly": read_only,
              "userIdentity": {"type": "AssumedRole", "arn": f"arn:aws:sts::{account}:assumed-role/PLANTED/actor",
                               "accessKeyId": "PLANTED-key-id"},
              "requestParameters": {"masterUserPassword": "PLANTED-password", "dBName": "PLANTED_db"},
              "sourceIPAddress": "203.0.113.9", "userAgent": "PLANTED-agent"}
    if embedded is not None:
        record["resources"] = embedded
    if response is not None:
        record["responseElements"] = dict(response, endpoint={"address": "PLANTED.rds.example.invalid", "port": 5432},
                                          masterUsername="PLANTED-admin")
    if error:
        record["errorCode"] = error
        record["errorMessage"] = "PLANTED failure message"
    return {"EventId": event_id, "EventName": name, "EventTime": when, "EventSource": service,
            "ReadOnly": "true" if read_only else "false", "Username": "PLANTED-actor", "AccessKeyId": "PLANTED-key-id",
            "Resources": [{"ResourceType": t, "ResourceName": n} for t, n in resources],
            "CloudTrailEvent": json.dumps(record, sort_keys=True)}


def guid(n):
    return f"{n:08x}-0000-4000-8000-{n:012x}"


def responses(lbs=None, tgs=None, health=None, asgs=None, dbs=None, events=(), ec2=True, instances=None):
    """Scripted responses of one success-shaped job; any argument replaces the default listing."""
    lbs = [load_balancer()] if lbs is None else lbs
    tgs = [target_group()] if tgs is None else tgs
    asgs = [asg()] if asgs is None else asgs
    dbs = [db_instance()] if dbs is None else dbs
    if health is None:
        health = {t["TargetGroupArn"]: [target(I1)] for t in tgs if t["TargetType"] == "instance"}
    out = {}
    if ec2:
        insts = [AF.instance(I1), AF.instance(I2)] if instances is None else instances
        out.update({"ec2:DescribeVpcs": [ok({"Vpcs": [AF.vpc()]})],
                    "ec2:DescribeSubnets": [ok({"Subnets": [AF.subnet(s) for s in SUBNETS]})],
                    "ec2:DescribeSecurityGroups": [ok({"SecurityGroups": [AF.group(GROUPS[0], "web")]})],
                    "ec2:DescribeInstances": [ok({"Reservations": [AF.reservation(insts)]})],
                    "ec2:DescribeInstanceStatus": [ok({"InstanceStatuses": [AF.status(i["InstanceId"])
                                                                            for i in insts]})]})
    out.update({"elasticloadbalancing:DescribeLoadBalancers": [ok({"LoadBalancers": lbs})],
                "elasticloadbalancing:DescribeTargetGroups": [ok({"TargetGroups": tgs})],
                "autoscaling:DescribeAutoScalingGroups": [ok({"AutoScalingGroups": asgs})],
                "rds:DescribeDBInstances": [ok({"DBInstances": dbs})],
                "cloudtrail:LookupEvents": [ok({"Events": list(events)})]})
    for arn, entries in health.items():  # a list of target entries, or a tuple of scripted responses
        out[f"elasticloadbalancing:DescribeTargetHealth?{arn}"] = (
            [ok({"TargetHealthDescriptions": entries})] if isinstance(entries, list) else list(entries))
    return out


def fixture(resp, fixture_id="stage2"):
    return {"fixture_version": AF.VERSION, "synthetic": True, "fixture_id": fixture_id,
            "description": "synthetic AWS Stage 2 fixture (in-memory)", "responses": resp}
