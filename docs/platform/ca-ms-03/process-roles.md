# CA-MS-03 process roles: startup, shutdown and local synthetic execution

**Status:** pending integration (draft PR #57). Synthetic data and a local disposable database only. These are separately runnable OS processes. They are not deployment manifests, production orchestration or a service mesh, and they add no public endpoint. Implementation: `src/cloud_autopsy/app/roles.py`. Launcher: `tools/platform_role.py`. Feature: CA-FEAT-FND-007.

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
- At connection, a role refuses to run as a superuser or as a role that bypasses row-level security.
- Every option is validated before any connection. An invalid one exits with code 2.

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

## 5. Delivery semantics

Execution and delivery are **at-least-once**. A job can run again after a crash before its acknowledgement. An event can be delivered again after a relay crash before its acknowledgement.

The local file consumer de-duplicates by `event_id`:
- every delivery is recorded;
- a repeated delivery is marked `"duplicate": true` and not applied again.

Exactly-once execution and external side-effect guarantees are not provided and not claimed. The crash scenarios and their results are in the [implementation record §13](implementation-record.md#crash-recovery).

## 6. Limitations

- An adapter process orphaned by a killed worker ends on its own. It has no database credentials or connection, and its input pipe is closed. No parent-death signal is installed (standard library only).
- No supervisor restarts a role. Restarting is the operator's job, or a later deployment milestone's.
- The API role's in-flight requests on daemon threads may be cut at exit. The API is read-only, so no state is lost.
- Process separation is not a sandbox (ING-003, CA-MS-04).
