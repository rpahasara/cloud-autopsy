# CA-MS-03 process roles: startup, shutdown and local synthetic execution

**Status:** integrated (PR #57, `b71e41c`, 2026-12-10). Synthetic data and a local disposable database only. These are separately runnable OS processes. They are not deployment manifests, production orchestration or a service mesh, and they add no public endpoint. Implementation: `src/cloud_autopsy/app/roles.py`. Launcher: `tools/platform_role.py`. Feature: CA-FEAT-FND-007.

## 1. Roles

| Role | Responsibility | Database role | Database setting | Never does |
|---|---|---|---|---|
| `api` | The existing read-only investigation API, on 127.0.0.1 only, with request instrumentation | `ca_engine` (read-only, sealed views) | `CA_API_DATABASE` | Writes; binds a non-loopback address |
| `worker` | Claims `adapter.acquire` jobs for the named tenants, runs the approved synthetic adapter through the adapter runtime, and acknowledges each job once (complete or fail) | `ca_worker` | `CA_PLATFORM_DATABASE` | Publishes events; reads tenants it was not given; passes credentials to the adapter |
| `relay` | Hands unpublished outbox events of the named tenants to the local file consumer and marks them published | `ca_relay` | `CA_PLATFORM_DATABASE` | Contacts any external system or broker |

The existing API entry point is unchanged and keeps its behaviour:

```sh
python -m cloud_autopsy.api.server --grants FILE
```

The `api` role serves the same API through the same `api.server.build`, adding only an observer and signal handling.

## <a id="configuration"></a>2. Configuration

**Environment:**
- `CA_PG_HOST`: default `127.0.0.1`.
- `CA_PG_PORT`: default `55432`.
- `CA_PG_SECRET_DIR`: the private directory holding `<role>.password`, written by `db/bootstrap.py`. Passwords come only from that file. They are never passed as arguments and never logged.
- Per role, `CA_PLATFORM_DATABASE` or `CA_API_DATABASE`.

**Refusals:**
- Every option is validated before any connection. An invalid one exits with code 2.
- Every connection of every role, the API included, is checked before it is used. It must be the role's own database user (`ca_engine`, `ca_worker` or `ca_relay`), not a superuser, and not a role that bypasses row-level security. For the API it must also be read-only by default (`default_transaction_read_only = on`). A rejected connection is closed at once.
- The API role opens and checks one connection **before it binds its port**. A rejected identity exits 2 without serving any request. An unreachable database at API startup exits 3, and another database error exits 4.
- Each later API request connection is checked the same way. A rejected one is answered like an unavailable database (503), and nothing is read through it.
- The worker and relay check every connection, including reconnections. A rejected identity exits 2.

| Option (worker, relay) | Bounds | Default |
|---|---|---|
| `--tenant UUID` (repeatable) | lowercase UUIDs; at least one | required |
| `--poll-interval` seconds | 0.05 to 60 | 1.0 |
| `--max-db-failures` | 1 to 20 consecutive transient failures | 5 |
| `--backoff-cap` seconds | 0.1 to 60 | 30 |
| `--exit-when-idle` | exit 0 after a pass that found no work | off |
| `--max-work` | 1 to 100000 jobs or events, then exit 0 | none |
| worker `--worker-id` | `[a-z0-9][a-z0-9._-]{0,63}` | `worker-<pid>` |
| worker `--lease-seconds` | 1 to 3600 | 60 |
| worker `--adapter-entry` | an approved synthetic entry point | `synthetic-k8s` |
| worker `--allow-unsupported-platform` | **unsupported; development and test only** | off |
| relay `--consumer-file` | local JSON-lines consumer file | required |
| relay `--batch` | 1 to 1000 events per transaction | 100 |

**Platform.** POSIX is the provisional supported platform for the worker (the adapter runtime). On Windows the worker refuses to start. `--allow-unsupported-platform` exists only for local development tests. On Windows an adapter's own child processes are not terminated, so that mode is unsupported.

## 3. Startup (local synthetic execution)

**Prerequisites:**
- A disposable local PostgreSQL started as in `db/README.md`.
- Roles bootstrapped into a private `CA_PG_SECRET_DIR`.
- A database migrated to 0011.
- A synthetic tenant and binding registered with `ca_platform_admin` (`db.tenancy.create_tenant` and `create_binding`).
- Jobs enqueued with `ca_platform_app` (`db.queue.enqueue`).

Then run each role in its own terminal:

```sh
export CA_PG_SECRET_DIR=/private/ca-secrets CA_PLATFORM_DATABASE=ca_dev CA_API_DATABASE=ca_dev
python -I tools/platform_role.py worker --tenant 0d0c0f1e-0000-4000-8000-000000000001 --lease-seconds 60
python -I tools/platform_role.py relay  --tenant 0d0c0f1e-0000-4000-8000-000000000001 --consumer-file /tmp/ca-events.jsonl
python -I tools/platform_role.py api    --grants /private/ca-grants.json --port 8765
```

**Logs.** Each role logs one JSON object per line to standard error:
- `role_started`, without secrets and with tenants shown only as opaque `tenant_ref`;
- `job_processed`, `api_request` and similar events;
- `role_stopped`, with its exit code and the work done.

## 4. Shutdown and exit codes

| Event | Behaviour |
|---|---|
| First SIGTERM or SIGINT | Controlled stop. The worker finishes at most the job in progress, which the adapter runtime bounds, and claims nothing new. The relay finishes its current batch transaction. The API stops accepting connections. Each role then closes its connection and exits 0 |
| Second signal | Immediate interrupt (exit 130). The adapter runtime kills its child. An unfinished job keeps its lease until it expires, then another worker reclaims it |
| Process killed (SIGKILL, crash) | The connection drops, so any uncommitted acknowledgement and its effects roll back. The job is reclaimed after lease expiry; the attempt counts. Committed work stays committed |
| Transient database failure (connection loss, server shutdown, too many connections) | Reconnect after an exponential backoff capped at `--backoff-cap`. After `--max-db-failures` consecutive failures, exit 3 |
| Other database error, for example insufficient privilege | Exit 4 at once (retrying cannot help) |
| Invalid configuration | Exit 2 before any connection |
| Unexpected database identity (wrong user, superuser, RLS bypass; for the API, not read-only) | Exit 2; the connection is closed; the API never binds its port |
| Consumer file in use by another relay, or holding a corrupt committed record | Relay exits 2 before connecting |
| A delivery cannot be made durable (write or fsync fails) | The relay's batch rolls back (nothing is marked published); the relay exits 5 |

## 5. Delivery semantics

Execution and delivery are **at-least-once**. A job can run again after a crash before its acknowledgement. An event can be delivered again after a relay crash before its acknowledgement.

The local file consumer is a controlled synthetic test consumer, not a production consumer. It de-duplicates by `event_id`:
- every delivery is recorded;
- a repeated delivery is marked `"duplicate": true` and not applied again.

**Single writer.** A consumer holds an exclusive operating-system lock on `<consumer-file>.lock` for its whole life. A second relay, or a second consumer in the same process, using the same file is refused (exit 2). The lock is released when the holder exits or is killed, so a crashed relay never blocks its replacement.

**Durable before acknowledged.**
- Each record is one line, written, flushed and fsynced before the relay may mark the event published.
- If the write or fsync fails, the delivery raises and the relay's transaction rolls back, so the event is not acknowledged.
- The consumer cuts the partial bytes where it can and accepts nothing more. The relay exits 5.

**Recovery at start.** Only line-terminated records count as delivered.

| File state at start | Handling |
|---|---|
| Unterminated final record (an append cut short, for example by termination during the write) | Moved byte for byte to a new `<consumer-file>.incomplete-<n>` file, then cut from the consumer file. Its event was never acknowledged, so the relay delivers it again (log `consumer_incomplete_record_quarantined`) |
| A line-terminated record that is not a valid delivery record | **Fails closed:** the relay exits 2 and no file is changed. An operator must inspect it |
| Delivered durably, but the relay died before committing its acknowledgement | The event is delivered again and recorded as a duplicate (crash scenario 5) |

Committed records are never rewritten or discarded.

Exactly-once execution and external side-effect guarantees are not provided and not claimed. The crash scenarios and their results are in the [implementation record §13](implementation-record.md#crash-recovery).

## 6. Limitations

- An adapter process orphaned by a killed worker ends on its own. It has no database credentials or connection, and its input pipe is closed. No parent-death signal is installed (standard library only).
- No supervisor restarts a role. Restarting is the operator's job, or a later deployment milestone's.
- The API role's in-flight requests on daemon threads may be cut at exit. The API is read-only, so no state is lost.
- Process separation is not a sandbox (ING-003, CA-MS-04).
- The file consumer's single-writer lock covers processes on one host and one local file system. The quarantined `.incomplete-<n>` files and the `.lock` file are left for the operator.
