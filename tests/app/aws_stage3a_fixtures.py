"""Synthetic AWS Stage 3A (EBS volume) fixtures, built in memory on the Stage 2 fixtures. Synthetic data only.

Every identifier and value is invented. Each volume and attachment carries **planted canaries** in every forbidden
category: KMS, snapshot and source-volume identifiers, Outpost ARNs, device paths, tags, AWS-managed resource
ARNs, owning services and operator metadata. Canary strings contain ``PLANTED``; none may appear in any output.
Member names are those of the SDK-shaped ``DescribeVolumes`` output (``Volumes``, ``Attachments``, ``State``).
"""

import json

import aws_stage2_fixtures as F

ACCOUNT, OTHER, REGION, I1, I2, I3, I4 = F.ACCOUNT, F.OTHER, F.REGION, F.I1, F.I2, F.I3, F.I4
ZONE = REGION + "a"
CANARY_VALUES = F.CANARY_VALUES
MISSING = object()
KEY = "ec2:DescribeVolumes?IncludeManagedResources=true"
MULTI_AZ = {"ConfigurationType": "multi-az-1",
            "StandbyAvailabilityZones": [{"AvailabilityZone": REGION + "b", "AvailabilityZoneId": "use1-az2"}]}
VOLUME_CALLS = ("CreateVolume", "DeleteVolume", "AttachVolume", "DetachVolume", "ModifyVolume")


def vol(n=1):
    return f"vol-{n:017x}"


def vol_arn(volume_id=None, account=ACCOUNT, region=REGION, partition="aws"):
    return f"arn:{partition}:ec2:{region}:{account}:volume/{volume_id or vol()}"


def _put(out, **fields):
    for key, value in fields.items():
        if value is MISSING:
            out.pop(key, None)
        else:
            out[key] = value
    return out


def attachment(instance=I1, volume_id=None, state="attached", delete=False, **more):
    out = {"AttachTime": "2026-01-01T00:00:00.000Z", "Device": "/dev/PLANTED-sdf", "EbsCardIndex": 0,
           "InstanceId": instance, "State": state, "VolumeId": volume_id or vol(), "DeleteOnTermination": delete}
    return _put(out, **more)


def managed(volume_id=None, state="attached", **more):
    """An attachment to an AWS-managed resource: ``InstanceId`` and ``Device`` are null (API_VolumeAttachment)."""
    return attachment(None, volume_id, state, Device=None, InstanceOwningService="PLANTED.amazonaws.com",
                      AssociatedResource=f"arn:aws:ecs:{REGION}:{ACCOUNT}:task/PLANTED-task", **more)


def volume(volume_id=None, attachments=None, state=None, kind="gp3", **more):
    """One ``Volumes[]`` item: owned, zoned and attached to ``I1`` by default; ``MISSING`` removes a member."""
    volume_id = volume_id or vol()
    attachments = [attachment(volume_id=volume_id)] if attachments is None else attachments
    if state is None:
        state = "in-use" if attachments not in ([], MISSING) else "available"
    out = {"VolumeId": volume_id, "OwnerId": ACCOUNT, "VolumeArn": vol_arn(volume_id), "AvailabilityZone": ZONE,
           "AvailabilityZoneId": "use1-az1", "State": state, "VolumeType": kind, "Size": 100, "Iops": 3000,
           "Throughput": 125, "Encrypted": True, "MultiAttachEnabled": False, "Attachments": attachments,
           "CreateTime": "2026-01-01T00:00:00.000Z", "FastRestored": False, "SseType": "sse-kms",
           "KmsKeyId": f"arn:aws:kms:{REGION}:{ACCOUNT}:key/PLANTED-key", "SnapshotId": "snap-PLANTED",
           "SourceVolumeId": "vol-PLANTED", "OutpostArn": f"arn:aws:outposts:{REGION}:{ACCOUNT}:outpost/PLANTED",
           "Operator": {"Managed": True, "Principal": "PLANTED.amazonaws.com", "HiddenByDefault": True},
           "Tags": [{"Key": "secret", "Value": "PLANTED-tag-value"}]}
    return _put(out, Attachments=attachments, **more)


def multi_attach(instances, volume_id=None, kind="io2", state="attached", **more):
    volume_id = volume_id or vol()
    return volume(volume_id, [attachment(i, volume_id, state) for i in instances], kind=kind, MultiAttachEnabled=True,
                  **more)


def pages(*lists):
    """Scripted ``DescribeVolumes`` responses of a multi-page listing (tokens ``v1``, ``v2``, ...)."""
    out = {}
    for n, items in enumerate(lists):
        body = {"Volumes": items}
        if n + 1 < len(lists):
            body["NextToken"] = f"v{n + 1}"
        out[KEY + (f"#v{n}" if n else "")] = [F.ok(body)]
    return out


def responses(volumes=None, **kw):
    """The Stage 2 responses plus one ``DescribeVolumes`` answer: a list of items, or scripted responses."""
    out = F.responses(**kw)
    if isinstance(volumes, dict):
        out.update(volumes)
    elif isinstance(volumes, tuple):
        out[KEY] = list(volumes)
    else:
        out[KEY] = [F.ok({"Volumes": [volume()] if volumes is None else volumes})]
    return out


def volume_event(n, name, volume_id=None, error=None, instance=I1, **more):
    """A CloudTrail entry of a volume call that names the volume in every place a consumer might look."""
    volume_id = volume_id or vol()
    entry = F.event(F.guid(n), F.EC2, name, resources=[("AWS::EC2::Volume", volume_id), ("Volume", volume_id)],
                    embedded=[{"type": "AWS::EC2::Volume", "ARN": vol_arn(volume_id), "accountId": ACCOUNT}],
                    error=error, **more)
    record = json.loads(entry["CloudTrailEvent"])
    record["requestParameters"] = {"volumeId": volume_id, "instanceId": instance, "device": "/dev/PLANTED"}
    return dict(entry, CloudTrailEvent=json.dumps(record, sort_keys=True))
