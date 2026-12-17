# Protocol 0.3: conceptual persistence design (for CA-MS-08 coordination)

**Status: CONCEPTUAL, NOT A SCHEMA.** No SQL, no migration and no database change. This describes the entities, keys and lifecycle rules 0.3 evidence needs so that CA-MS-08 can review them; CA-MS-08's receiving review decides the physical schema. Names are illustrative.

## <a id="principles"></a>1. Principles

- **Append-only evidence.** Observations, events and changes are inserted, never updated in place. State such as "conflicted" is an overlay derived from the rows, recomputable from them.
- **Tenant scoping.** Every table carries `tenant_id`; every key and unique constraint begins with it; row-level security is one layer of isolation, not the boundary (SECURITY-ARCHITECTURE §A2.1).
- **Identity separation.** Provider event, acquisition (observation), resource-change and persistence identities are separate columns and separate constraints ([specification §5](specification.md#identity)).
- **Idempotency.** Re-ingesting the same accepted result (same custody digest) or the same observation key is a no-op.
- **Derived data is recomputable.** Snapshots, changes, edges and coverage views can be rebuilt from stored evidence, as the universal resource model requires.

## <a id="entities"></a>2. Entities

| Entity | Purpose | Key (conceptual) | Unique constraints | Main indexes |
|---|---|---|---|---|
| `ingest_result` | One accepted adapter result in stored form | `(tenant_id, result_pk)` | `(tenant_id, custody_digest)`; `(tenant_id, job_id)` | `(tenant_id, binding_id, ingested_at)` |
| `provider_event` | One provider event identity | `(tenant_id, event_pk)` | `(tenant_id, pei)` | `(tenant_id, source, provider_scope)` |
| `event_variant` | One distinct content of a provider event | `(tenant_id, variant_pk)` | `(tenant_id, event_pk, content_digest)` | — |
| `event_observation` | One delivery of an event variant | `(tenant_id, observation_pk)` | `(tenant_id, job_id, operation, page, position)` | `(tenant_id, variant_pk)` |
| `unidentified_event` | An event without a provider identity (one row per delivery) | `(tenant_id, observation_pk)` | Same as `event_observation` | `(tenant_id, source, occurred_lower)` |
| `resource_identity` | A `car:` identity (URM-001, existing contract) | `(tenant_id, car)` | `(tenant_id, car)` | `(tenant_id, type)` |
| `resource_snapshot` | Attributes of one resource over the interval the evidence supports | `(tenant_id, snapshot_pk)` | `(tenant_id, car, attributes_digest, first_observation_pk)` | GiST on `(tenant_id, car, valid_range)` |
| `resource_change` | One resource-level claim | `(tenant_id, change_pk)` | `(tenant_id, rci)` | `(tenant_id, car, occurred_lower)`; `(tenant_id, event_pk)` |
| `change_citation` | Each observation supporting a change | `(tenant_id, change_pk, observation_pk)` | Same | — |
| `event_resource` | Event-to-resource links, including unresolved references | `(tenant_id, event_pk, link_pk)` | `(tenant_id, event_pk, car)` where resolved | `(tenant_id, car)` |
| `actor_ref` | A tenant-keyed principal reference | `(tenant_id, principal_ref)` | Same | `(tenant_id, kind)` |
| `event_actor` | Actor record of an event variant | `(tenant_id, variant_pk)` | Same | `(tenant_id, principal_ref)` |
| `temporal_evidence` | Source inputs of one timestamp and its host-derived interval | `(tenant_id, owner_pk, timestamp_kind)` | Same | `(tenant_id, clock_domain_id, lower_ms)` |
| `coverage_unit` | Outcome per `(job, type, sub_scope, capability)` | `(tenant_id, job_id, type, sub_scope, capability)` | Same | `(tenant_id, type, sub_scope, capability, observed_upper)` |
| `gap_record` | Typed gap per job | `(tenant_id, job_id, gap_pk)` | `(tenant_id, job_id, type, sub_scope, capability, reason)` | — |
| `relationship_assertion` | Typed edge with validity interval and basis | `(tenant_id, edge_pk)` | `(tenant_id, source_car, type, target_ref, first_observation_pk)` | `(tenant_id, source_car)`, `(tenant_id, target_car)`, GiST on validity |
| `provenance` | Job, manifest digest, projection versions, protocol version per result | `(tenant_id, result_pk)` | Same | `(tenant_id, protocol_version)` |

Key rules:

- **No uniqueness on the provider event ID alone.** `provider_event` is unique on the PEI; changes are unique on the RCI. One event links to many resources through `event_resource` and many `resource_change` rows.
- **Conflicts** are a second `event_variant` for one `event_pk`. The event's state (authoritative or conflicted) is computed from the number of variants, independent of insertion order; changes anchored on a conflicted event are excluded from state reconstruction and listed as conflicts.
- **Unresolved resources** are `event_resource` rows with a `car` of null and a reason (`out_of_scope`, `unresolved`). They never create `resource_identity` rows.
- **Actors** are stored only as references; there is no column for a raw principal anywhere.
- **0.2-origin rows** have `protocol_version = 0.2`, `effect` null, no `event_actor` row and no `temporal_evidence` for occurrence. They are never back-filled.

## <a id="erd"></a>3. Entity-relationship diagram

```mermaid
erDiagram
  INGEST_RESULT ||--|| PROVENANCE : records
  INGEST_RESULT ||--o{ EVENT_OBSERVATION : contains
  INGEST_RESULT ||--o{ UNIDENTIFIED_EVENT : contains
  INGEST_RESULT ||--o{ COVERAGE_UNIT : reports
  INGEST_RESULT ||--o{ GAP_RECORD : reports
  PROVIDER_EVENT ||--|{ EVENT_VARIANT : "has content"
  EVENT_VARIANT ||--|{ EVENT_OBSERVATION : "delivered as"
  EVENT_VARIANT ||--o| EVENT_ACTOR : attributes
  EVENT_ACTOR }o--o| ACTOR_REF : references
  PROVIDER_EVENT ||--o{ EVENT_RESOURCE : affects
  EVENT_RESOURCE }o--o| RESOURCE_IDENTITY : resolves
  PROVIDER_EVENT ||--o{ RESOURCE_CHANGE : supports
  RESOURCE_IDENTITY ||--o{ RESOURCE_CHANGE : "changes of"
  RESOURCE_CHANGE ||--|{ CHANGE_CITATION : "cited by"
  CHANGE_CITATION }o--|| EVENT_OBSERVATION : cites
  RESOURCE_IDENTITY ||--o{ RESOURCE_SNAPSHOT : "states of"
  RESOURCE_IDENTITY ||--o{ RELATIONSHIP_ASSERTION : source
  EVENT_VARIANT ||--o{ TEMPORAL_EVIDENCE : "times of"
  EVENT_OBSERVATION ||--|| TEMPORAL_EVIDENCE : "observed bracket"
```

## <a id="lifecycle"></a>4. Lifecycle, retention, purge and replay

- **Ingestion** is one transaction per accepted result: insert `ingest_result`, provenance, observations, variants, changes, links, coverage and gaps; a repeated custody digest commits nothing. Atomic conflict handling under concurrency is a CA-MS-08 storage requirement (the in-memory ledger contract does not provide it).
- **Retention** follows CA-DEC-005 classes. Short-lived payload-like data (native attributes, observation brackets) and minimized identity and provenance data (PEIs, RCIs, digests, references) may have different classes; actor references are personal data and need their own class (D-6).
- **Purge** marks evidence unavailable first (tombstone), then deletes, never rewriting surviving rows. Purging an event's variants purges its observations, actor rows and the changes anchored only on it; changes with other citations stay with fewer citations.
- **Erasure of one data subject** requires the subject's canonical identifier, so the platform can compute the reference for each live key version and tombstone matching `event_actor` rows. Without the identifier, references cannot be found by identity. This limitation must be stated to the privacy reviewer.
- **Replay** rebuilds snapshots, changes and coverage views from stored evidence with pinned versions; it needs no principal key. Replay after purge reports the purged evidence as unavailable, as CA-DEC-005 requires.
- **As-of queries** (URM-005) use snapshot and edge validity ranges with uncertain boundaries reported, and never use `sequence` or ingestion order for chronology.

## <a id="open"></a>5. Open items for the CA-MS-08 receiving review

1. Physical representation of millisecond intervals (integer ranges versus timestamp ranges) without losing the inclusive-upper convention.
2. Whether `temporal_evidence` is one table or columns on its owners.
3. Concurrency control for conflicting variants inserted in parallel.
4. Partitioning and retention jobs per class.
5. Index budget against CA-DEC-007 capacity targets.
