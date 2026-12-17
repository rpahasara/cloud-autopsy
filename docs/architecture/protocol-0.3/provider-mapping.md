# Protocol 0.3 provider evidence mapping

**Status: PROPOSED DESIGN.** Each source has two parts: **documented provider behaviour** (what the official documentation states, with the reference read on 2026-12-17) and **proposed Cloud Autopsy behaviour** (this design). Statements marked *not verified* were not confirmed in the official text read for this package and must be confirmed before implementation; a V3 sandbox or disposable-cluster check is required before any provider claim becomes a coverage claim.

## <a id="sources"></a>1. Sources read

| Ref | Source |
|---|---|
| AWS-A | [CloudTrail record contents](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-event-reference-record-contents.html) |
| AWS-B | [CloudTrail userIdentity element](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-event-reference-user-identity.html) |
| AWS-C | [CloudTrail LookupEvents API](https://docs.aws.amazon.com/awscloudtrail/latest/APIReference/API_LookupEvents.html) |
| AWS-D | [CloudTrail log file integrity validation](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-log-file-validation-intro.html) |
| AWS-E | [EC2 instance lifecycle](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-instance-lifecycle.html) |
| AWS-F | [EC2 TerminateInstances API](https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_TerminateInstances.html) |
| AWS-G | [How CloudTrail works](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/how-cloudtrail-works.html) |
| AZ-A | [Azure Activity Log event schema](https://learn.microsoft.com/en-us/azure/azure-monitor/essentials/activity-log-schema) |
| AZ-B | [Azure Activity Log](https://learn.microsoft.com/en-us/azure/azure-monitor/essentials/activity-log) |
| K8S-C | [Kubernetes API concepts](https://kubernetes.io/docs/reference/using-api/api-concepts/) (navigation showed v1.38) |
| K8S-D | [Kubernetes auditing](https://kubernetes.io/docs/tasks/debug/debug-cluster/audit/) |
| GCP-E | [Understanding Cloud Audit Logs](https://cloud.google.com/logging/docs/audit/understanding-audit-logs) |
| GCP-F | [LogEntry reference](https://cloud.google.com/logging/docs/reference/v2/rest/v2/LogEntry) |

## <a id="aws"></a>2. AWS CloudTrail (through `LookupEvents`)

| Aspect | Documented provider behaviour | Proposed Cloud Autopsy behaviour |
|---|---|---|
| Event identity | `eventID` is a GUID generated to uniquely identify each event; the page does not say whether an event can be delivered twice (AWS-A). `sharedEventID` links copies of one action delivered to different accounts (AWS-A) | Scheme `aws.cloudtrail.event_id`; PEI over tenant, account, region and `eventID`. `sharedEventID` is not an identity; it may later support a within-tenant cross-account link, never a merge |
| Scope | `recipientAccountId` is the account that received the event and may differ from the caller's account (AWS-A). Lookup is per Region (AWS-C) | `recipientAccountId` and region must equal the binding; else `event_scope_mismatch` |
| Resource identity | `resources` holds ARNs, account IDs and types when present (AWS-A) | Resolve to `car:` only inside the binding; others counted out of scope. The Stage 1 slice resolves EC2 instance IDs from the event's own fields under the consistency checks of AWS-GPT-002 |
| Timestamps | `eventTime` is UTC; no precision stated (AWS-A) | Raw text kept; precision from the text (the synthetic fixtures and Stage 1 tests use whole seconds and milliseconds). No recording time is available through `LookupEvents` |
| Actor | `userIdentity.type` values listed: Root, IAMUser, Role, FederatedUser, Directory, AWSAccount, AWSService, IdentityCenterUser, BuilderIdUser, Unknown; examples also show AssumedRole, WebIdentityUser, SAMLUser. `sessionIssuer` names the role or user that issued credentials. `accessKeyId` may be absent. `invokedBy` is present when a service made the request. `Unknown` means the type cannot be determined (AWS-B) | Kinds: IAMUser and IdentityCenterUser to `user_account`; Root to `account_root`; AssumedRole and Role sessions to `role_session` with `issuer` from `sessionIssuer`; FederatedUser, SAMLUser, WebIdentityUser to `federated_user`; AWSService to `provider_service`; AWSAccount to `unknown` with the account only as a digest; Unknown to `availability: unknown`. `invokedBy` sets `via_service`. Never projected: `accessKeyId`, session tokens, `sourceIPAddress`, `userAgent`, `tlsDetails`, `sessionContext.attributes` |
| Operation semantics | `eventType` includes AwsApiCall, AwsServiceEvent, AwsConsoleAction, AwsConsoleSignIn, AwsVpceEvents; `readOnly`; `errorCode` on failure (AWS-A) | Only non-read-only `AwsApiCall` events without `errorCode` can support changes; failed calls are events with outcome `failed`; others are skipped and counted |
| Lifecycle effect | EC2 states pending, running, stopping, stopped, shutting-down, terminated (AWS-E). `TerminateInstances` returns current and previous state (for example shutting-down) and repeated calls succeed (AWS-F). Terminated instances stay visible about an hour (AWS-F) | Every mapped call is `requested` ([specification §8.2](specification.md#lifecycle)); only state evidence establishes transitions |
| Provenance | `LookupEvents` returns management and Insights events of the last 90 days, most recent first, pages via `NextToken` (pages may be short or empty with a token), at most 50 per page, two requests per second per account and Region (AWS-C) | Provenance `{page, position}`; acquisition order is newest-first and is never chronology |
| Continuity | Delivery "within an average of about 5 minutes", "not guaranteed" (AWS-G). Digest files prove that **delivered log files** were unchanged or deleted; they do not say anything about events never delivered and do not apply to Event history (AWS-D, as read) | `LookupEvents` never supports `event_continuity` or a `complete` changes outcome. Digest validation, if a trail source is designed later, may support log-file integrity only, never completeness of relevant events (design consideration 4) |
| Known gaps | Data events are not in `LookupEvents`; 90-day window; regional | Typed gaps; the query window is part of the job |
| Sensitive data | Records contain principals, source IPs, user agents, request parameters (AWS-A, AWS-B) | Principals only through the channel; everything else dropped in the adapter |

## <a id="azure"></a>3. Azure Activity Log

| Aspect | Documented provider behaviour | Proposed Cloud Autopsy behaviour |
|---|---|---|
| Event identity | `eventDataId` is a unique identifier of an event; `operationId` is shared among events of one operation; `correlationId` groups events of the same higher-level action (AZ-A). Subscription- and management-group diagnostic settings can produce duplicate events (AZ-B) | Scheme `azure.activity_log.event_data_id`; PEI over tenant, subscription and `eventDataId`. `operationId` and `correlationId` are grouping attributes, not identities. **This corrects the CA-DEC-010 table**, which proposed `operationId` plus `correlationId` |
| Scope | `subscriptionId` and `resourceId` (AZ-A) | Subscription must equal the binding |
| Resource identity | `resourceId` names the impacted resource (AZ-A) | Name-based IDs: re-creation is ambiguous ([specification §5.5](specification.md#identity)) |
| Timestamps | `eventTimestamp` is when the service generated the event; `submissionTimestamp` is when it became available for querying (AZ-A). Entries are usually available within 3 to 20 minutes (AZ-B) | `occurred` from `eventTimestamp`, `recorded` from `submissionTimestamp`, both raw; precision from the text (*sub-second digits per event not verified*) |
| Actor | `caller` is an email, UPN or SPN; `claims` holds the authentication token's claims; `authorization` holds action, role and scope (AZ-A) | Principal scheme from the object identifier claim where present (*claim names not verified*); `caller` is personal data and never projected raw; `claims` never projected |
| Operation semantics | `operationName`; `status` values include Started, In Progress, Succeeded, Failed; `subStatus` usually the HTTP status (Accepted, Created, OK are sub-statuses). Administrative Write, Delete and Action operations record both the start and the final success or failure. Requests rejected before the operation starts generate no entry (AZ-A, AZ-B) | Started and In Progress: outcome `in_progress`, no change. Failed: `failed`, no change. Succeeded: `requested` by default; `transitioned` only for profile-listed pairs after V3 evidence (D-12) |
| Lifecycle effect | Not stated per resource type | As above |
| Continuity | Retention 90 days; no delivery guarantee stated (AZ-B) | No `event_continuity`; changes outcome at most `partial` |
| Sensitive data | `caller`, `claims`, `httpRequest.clientIpAddress` (AZ-A) | Dropped in the adapter except the canonical principal through the channel |

## <a id="k8s-watch"></a>4. Kubernetes watch

| Aspect | Documented provider behaviour | Proposed Cloud Autopsy behaviour |
|---|---|---|
| Event identity | resourceVersions identify the server's internal version of an object and must be passed back unmodified; they are orderable as increasing integers only within the same resource type, and not reliable for ordering when they do not parse as decimals (K8S-C). Uniqueness is not stated | No provider event identity (`id_scheme: unavailable`). Object state version `(uid, resourceVersion)` deduplicates repeated deliveries of one state ([specification §5.4](specification.md#identity)). Never a global event ID, never chronology, never causal order |
| Scope | Namespaced or cluster-scoped objects | As 0.2 (binding, namespaces, cluster grants) |
| Resource identity | `metadata.uid` per object incarnation | `car:` from the 0.2 registry, unchanged |
| Timestamps | Watch events carry the object, not an event time (*not stated on the page as read*) | `occurred: null`; only the adapter observation bracket |
| Actor | None in watch events | `availability: unavailable` |
| Operation semantics | Watch delivers changes after a resourceVersion; bookmarks mark progress and are not sent at fixed intervals; a too-old resourceVersion may return 410 Gone (K8S-C; *event type names and bookmark details read from a summary, not verbatim*) | `observed_state` for added, modified and deleted objects |
| Continuity | 410 Gone ends continuity (K8S-C) | The existing watch-continuity proof (CA-MS-05) may support `event_continuity` only through the profile; a 410 or restart is a `continuity_gap` |
| Sensitive data | Objects may contain credentials in annotations or arguments | The 0.2 registry and allowlists, unchanged |

## <a id="k8s-audit"></a>5. Kubernetes audit evidence (separately gated)

Kubernetes audit is a different source from the watch and would need its own GO, its own receiving gate and access to cluster audit backends.

| Aspect | Documented provider behaviour | Proposed Cloud Autopsy behaviour |
|---|---|---|
| Event identity | Audit events are defined in the `audit.k8s.io` API group (K8S-D); `auditID` and whether stages share it were *not verified* | If confirmed: scheme `k8s.audit.audit_id_stage` (the ID with the stage), because one request yields several stage events |
| Timestamps | Stages RequestReceived, ResponseStarted (long-running only), ResponseComplete, Panic (K8S-D, from a summary) | `occurred` from the stage timestamp; `recorded` none (*field names not verified*) |
| Actor | User and impersonation fields (*not verified*) | `user_account`, `service_principal` (service accounts) or `anonymous`; impersonation recorded as `issuer` |
| Operation semantics | Verb and object reference with response status (*not verified*) | ResponseComplete with success: `requested`; the watch or a list establishes state |
| Continuity | The webhook backend batches and drops events when its buffer overflows; a metric counts dropped events (K8S-D, from a summary) | Never `event_continuity` without a proof that no event was dropped |
| Sensitive data | Request and response bodies at higher audit levels | Never projected; Metadata level only |

## <a id="gcp"></a>6. GCP Cloud Audit Logs (future provider)

| Aspect | Documented provider behaviour | Proposed Cloud Autopsy behaviour |
|---|---|---|
| Event identity | `insertId` is a unique identifier for the log entry; entries in one project with the same `timestamp` and `insertId` are treated as duplicates in one query; no deduplication guarantee for exports (GCP-F) | Scheme `gcp.logging.insert_id_timestamp`: `id` is the canonical pair of `timestamp` raw text and `insertId`; PEI scope adds project and log name |
| Timestamps | `timestamp` is when the event occurred; `receiveTimestamp` when Logging received it; nanosecond accuracy (GCP-F) | `occurred` and `recorded`; precision from the text, widened to milliseconds |
| Actor | `authenticationInfo.principalEmail` appears in examples (GCP-E); redaction rules *not verified* | Principal through the channel; withheld or redacted values give `availability: withheld` |
| Operation semantics | Types: Admin Activity, Data Access, System Event, Policy Denied (GCP-E). Long-running operations: `operation.id` and `producer`; `first` and `last` mark start and end entries; a one-shot or failed operation has one entry with both (GCP-F, GCP-E) | Entries with `first` but no `last` seen: `in_progress`. `last` with success: `requested` by default; `transitioned` only per profile table |
| Continuity | Retention per type *not stated on the page read* | No `event_continuity` |
| Sensitive data | Principals, caller IPs (GCP-E) | As AWS |

## <a id="summary"></a>7. Cross-source summary

| Source | Event identity | Occurrence time | Recording time | Actor | Default effect | Continuity claimable |
|---|---|---|---|---|---|---|
| AWS CloudTrail `LookupEvents` | `eventID` within account and region | `eventTime` | None | Provider-recorded | `requested` | No |
| Azure Activity Log | `eventDataId` within subscription | `eventTimestamp` | `submissionTimestamp` | Provider-recorded | `requested` | No |
| Kubernetes watch | None (object state version only) | None | None | Unavailable | `observed_state` | Only through the existing continuity proof and profile |
| Kubernetes audit (gated) | Audit ID with stage (*to verify*) | Stage time | None | Provider-recorded | `requested` | No |
| GCP Audit Logs (future) | `insertId` with `timestamp` within project and log | `timestamp` | `receiveTimestamp` | Provider-recorded | `requested` | No |
