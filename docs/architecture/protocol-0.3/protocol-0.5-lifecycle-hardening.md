# Invocation lifecycle of protocol 0.5: hardening record, with the PR #77 integration record

**Status: INTEGRATED ON `main` AT `ebdc29a` (PR #78, [integration record](aws-stage3b2-s3-implementation.md#integration78)), SYNTHETIC ONLY. NOT ACTIVATED.** The owner decided on the recovery proposal afterwards ([§5a](#disposition)). The rest of this document is kept as written before the integration.

- **Authority.** The owner's "GO — Integrate PR #77 and harden the protocol 0.5 invocation lifecycle" (2027-01-01). Phase A authorized the integration of PR #77 ([§1](#integration77)). Phase B authorized this hardening.
- **Owner decisions.** An unfinished invocation can be abandoned explicitly. `rejected` covers invalid captured evidence, a broken association and a failed validation of the trusted boundary. Not being able to validate is no evidence that the provider failed.
- **Scope.** The in-memory invocation ledger and the way the 0.5 host asks a trusted profile. No S3 adapter, Lambda, Azure, live acquisition, credential broker change, persistence, activation, dependency or migration.
- **No acceptance.** No specialist gate is closed and no residual risk is accepted.

**In short**

1. The host can give up an invocation that is not being executed. Everything that invocation used stays used up.
2. If an answer of the credential issuer is lost, the ledger **stops starting executors, for good**. It cannot tell which reference was lost, so it does not guess.
3. Text of exceptions raised by a trusted profile no longer leaves the host.
4. **Recovery from a lost answer needs a wider issuer contract.** It is proposed in [§5](#proposal) and not implemented. This is the decision the owner is asked for.

Contents: [1 PR #77 integration](#integration77) · [2 Findings](#findings) · [3 Lifecycle](#lifecycle) · [4 Rules](#rules) · [5 Proposal to the owner](#proposal) · [5a Owner disposition](#disposition) · [6 Tests](#tests) · [7 Independent review](#review) · [8 Baselines](#baselines) · [9 Limitations](#limits) · [10 Open points](#open)

## <a id="integration77"></a>1. PR #77 integration record (Stage 3B-1)

| Item | Value |
|---|---|
| Reviewed head | `08334d63b2cf94af19220cda15428d00ff7539a6` |
| Reviewed tree = merged tree | `d57843e42928abcbbdf23b8f93a25d408d8b1d7c` |
| Merge commit, resulting `main` | `c6ce559d6d4d7272f4f37e5fed8360e77b15493b`, 2027-01-01T16:17:00Z |
| Parents | `bd219789dfabcd4b748c8923eb801986bf5e13e3` (main), then the reviewed head |
| Commands | `gh pr ready 77`, then `gh pr merge 77 --merge --match-head-commit 08334d63b2cf94af19220cda15428d00ff7539a6` |
| Not used | squash, rebase, force-push, check bypass, tag, branch deletion |

| CI run | Event, commit | Result | Skipped (not passes) |
|---|---|---|---|
| 53158195222 | pull request, `46c3e18` | **failed**, 9/10 jobs | 80 steps |
| 53158205256 | manual dispatch, `46c3e18` | **failed**, 9/10 jobs | 14 steps |
| 53159829844 | pull request, `08334d6` | 10/10 jobs successful | 66 path-gated steps |
| 53159845575 | manual dispatch, `08334d6` | 10/10 jobs successful | 0 steps |
| 53164640799 | push, `c6ce559` | 3 jobs successful: offline-checks, db-integration, advisory-evidence | 7 whole jobs, which run only on pull requests and manual dispatch |

**The first round failed** because the new document ended with two newlines, which the document validator refuses. `08334d6` corrected that and nothing else. Both failed runs stay part of the evidence.

Every other branch, every tag and candidate `7796c08` are unchanged. Record in the PR conversation: <https://github.com/rpahasara/cloud-autopsy/pull/77#issuecomment-8285574873>.

## <a id="findings"></a>2. Findings, reproduced before the correction

All were reproduced on the merged code of `c6ce559` with synthetic parts.

| ID | What happened | Now |
|---|---|---|
| F-1 | Unfinished invocations filled the ledger and could not be removed | `abandon`, then `remove` |
| F-2 | An interrupted opening left an identifier, a job configuration, or an `opened` entry whose identifier nobody had received | The first two stay used up. `unfinished()` lists the entry, and it can be abandoned |
| F-3 | The issuer's answer was lost in an interruption. The same reference was later **accepted for another invocation** | The ledger stops ([§4](#rules)) |
| F-4 | An interruption between capture and return lost the bytes. The entry stayed `captured` and could not be removed | It can be abandoned |
| F-5 | A reference was released to running invocation B, and while B ran it was issued to C. **C was accepted** | C is rejected, unless it was accepted before B's records came in |
| F-6 | Records that were maps, a list that failed half way, or an unreadable reference were skipped. The released reference was later **accepted for another invocation** | The ledger stops |
| F-7 | One run stored 200,001 references. An endless answer was read without limit | At most 16 records are read for a run, and at most 131,072 references are kept |
| F-8 | The text of typed exceptions from 17 profile methods reached the caller of `accept`, and from 5 the caller of `open_invocation`. An unregistered reason escaped as a raw error. `MemoryError` kept its text | Replaced by fixed text |

## <a id="lifecycle"></a>3. Lifecycle

| From | Allowed next states | New |
|---|---|---|
| `opened` | `running`, `failed`, `abandoned` | `abandoned` |
| `running` | `captured`, `failed` | |
| `captured` | `accepted`, `rejected`, `abandoned` | `abandoned` |
| `accepted`, `rejected`, `failed`, `abandoned` | none | |

- **Abandoning is refused while the invocation is being executed,** from any thread and from inside the issuer, profile or executor. This covers the time from the request for credentials to the end of the run. There is no cancellation.
- **`running` never becomes `abandoned`.** Two interruptions in a row can leave an entry `running` although its run is over. `abandon` then records it as `failed` with the cause `interrupted`.
- **Abandoning frees nothing by itself.** `remove` gives back the live entry. Identifier, reference and job configuration stay used up after both.
- **An interrupted run is never run again.** If it was interrupted before its first step, it can show `opened`. It can only be abandoned.

**Why an invocation has no accepted result**

| `Receipt.rejection` | Meaning |
|---|---|
| `evidence_invalid` | The captured bytes are not a valid result for the job |
| `association_broken` | The references and release records do not belong to this invocation alone |
| `boundary_failed` | The trusted configuration, profile or session was refused, **or a check could not be completed** |

A platform-made failure carries `provider_failure = "not_established"`. Its gap reason is one of `adapter_error`, `timeout` and `limit_reached`. The protocol's reasons that describe a provider, such as `permission_denied` or `throttled`, are never used.

## <a id="rules"></a>4. Rules for credential references

1. Before the issuer is asked, and again before the executor starts, the ledger notes that an answer is due.
2. Only a legible answer clears the note. `None` from `issue` means that nothing was issued.
3. **A note that stays is a gap.** Causes: an interruption, any exception from the issuer, an answer of the wrong type, an unreadable reference, more than 16 records, or an executor that states a reference nobody can read.
4. After a gap, `run` is refused and the invocation stays `opened`. An invocation already past that check does not start its executor and fails with the cause `reference_unaccounted`.
5. Captured output whose reference was received **before** the gap began can still be accepted. Output with a later reference is rejected.
6. `unaccounted()` names the invocations at fault, also after their removal.

A record with a readable reference and another fault rejects its own invocation. The reference is known and used up, so nothing stops. A reference that finds no place in a full ledger is not lost either: it was compared with all others, and a full ledger issues nothing more.

**What a trusted profile may answer:** plain values, and groups of plain values. The profile's docstring has the exact list. Anything else, and any exception, means that the profile could not judge: opening is refused, a session is not admitted, and captured output is rejected as `boundary_failed`.

## <a id="proposal"></a>5. Proposal to the owner: recovery from a gap

**The cost of the current rule.** One failed answer of the issuer, for example a timeout, stops all further work of that ledger. Output of other jobs whose reference was issued meanwhile is rejected, although it may be correct. The only way on is a new ledger, and that one knows none of the used references and identifiers.

**This also decides how an issuer says no.** The approved interface does not say what an exception from `issue` means. At `c6ce559` it failed only its own invocation, which assumes that nothing was issued. Now only `None` says that. An issuer that refuses one tenant by raising an exception stops the ledger for all. The interface text states this. The owner should confirm it or choose another rule.

An earlier version of this change asked `releases` again later. The independent review pointed out that this widens the issuer's contract: the approved ledger reads the records once, right after the run. The GO requires a proposal first, so that version was withdrawn.

| Option | What the issuer must guarantee | Effect |
|---|---|---|
| A. Keep the current rule | Nothing new | Safe. One lost answer stops the ledger |
| B. `releases` may be repeated | A pure read, at any later time, from any thread, also for ended and removed invocations | A failed release answer heals. A lost answer to `issue` still stops the ledger |
| **C. B, and a new query `issued(acquisition_id)`** (recommended) | As B, and the issuer keeps what it issued for each invocation | Both kinds of gap heal. Work waits until the issuer answers |
| D. A typed "refused, nothing was issued" answer | The issuer raises it only when that is certain | Refusals by exception no longer stop the ledger. Can be combined with B or C |
| E. The issuer guarantees that no reference is ever issued twice | Uniqueness for the issuer's whole lifetime | A gap would no longer matter, but the ledger could not check the guarantee |

Until such a decision, option A applies. Option C touches the interface between ledger and broker. It should be reviewed together with the credential broker and needs its own GO.

## <a id="disposition"></a>5a. Owner disposition (2027-01-02)

**Option C is approved in principle as the future recovery design. Its implementation is not authorized.** Option A, the implemented rule, stays in force: an unaccounted reference stops the ledger.

Required before any real credential issuer is connected:

| ID | Requirement | Today |
|---|---|---|
| RC-1 | Authoritative credential-release records for each invocation | Synthetic records, read once after the run |
| RC-2 | An explicit difference between "nothing was issued" and "unknown whether something was issued" | Only `None` says that nothing was issued. Everything else that is not legible is unknown |
| RC-3 | All unresolved references are reconciled in one atomic step | Not implemented |
| RC-4 | Protection against late and contradictory release records | Not implemented. Records are read only once |
| RC-5 | Every reservation of an identifier or credential reference is kept | Kept within one ledger. Lost when the process ends |
| RC-6 | The surviving concurrency mutation is tested deterministically (the claim of an invocation made outside the lock, [§6](#tests)) | Open. No test detects it |

- **Unknown or contradictory evidence leaves the ledger stopped.**
- **Replacing or resetting the ledger must not be used to get around the protection of real credential references.** A new ledger knows none of the used references. [§5](#proposal) calls it the only way on; that is acceptable with synthetic references only.
- The collector and browser test failures of the PR #78 regression are tracked separately, in issues [79](https://github.com/rpahasara/cloud-autopsy/issues/79) and [80](https://github.com/rpahasara/cloud-autopsy/issues/80). Their causes are not proven.

## <a id="tests"></a>6. Tests

`test_invocation_lifecycle_v5.py` is new and has 57 tests. `test_protocol_v5.py` (55) and `test_invocation_v5.py` (90) stay. Synthetic parts only.

| Topic | How |
|---|---|
| Interruption | An interrupt at **every line** of opening, running, accepting, rejecting, abandoning and removing, and a second one at every line that follows in a run. Each time: no lock held, no second execution, no reference used again, everything can be cleared |
| Concurrency | Real threads: abandoning against running, accepting and removing; eight threads on few invocations; an issuer that hands references out twice and loses records |
| References | Both orders of a shared reference, 11 kinds of records that may hide one, lost answers during another issuance, full stores and endless answers |
| Exception text | Every profile method, 11 kinds of exception, three stages; values deep inside an answer; lazy attributes |

A separate probe sent real interrupts at random times: 417 in 1,566 rounds of open, run and accept. No lock stayed held and no reference was used again.

**Changes to existing tests**

| Test | Change | Reason |
|---|---|---|
| State table and "every call in every state" | The approved new state and the new call | New vectors are in `ca-invocation-lifecycle-0.5.json`; the old vector file is unchanged |
| The test that recorded F-1 as an open limitation | Replaced by its correction | Owner decision |
| Exact sets of public names and imports | New methods `abandon`, `unfinished`, `unaccounted`; standard-library imports | They stay exact sets |
| Text leak test | A new ledger after each failing part | The old ledger now stops after the first one. Every check is kept |

**Mutation checks.** 262 mutations of both modules, each in its own scratch copy and run against the three test files. The unmodified control passes.

| Result | Count | Meaning |
|---|---|---|
| Detected by a failing test | 252 | |
| Detected because a test does not end | 4 | A second run waits for itself (2), an endless release answer is read to the end (1), a run that is noted too late (1; it also fails an assertion) |
| Not detected | 6 | See below |

| Not detected | Why |
|---|---|
| Two subclass checks on the identity rule (tuple, text); the shape check of the configuration; the owner-scope check for an immutable type | Another check refuses the same input earlier or later. The result is the same |
| An invocation's own reference counted as contested | Cannot happen: its own reference always arrives before its run starts, and the comparison is with the start |
| The claim of a run taken outside the lock | Only a timing window, which the tests did not hit. The second check of the state, under the `busy` lock, still prevents a second execution |

Two earlier rounds are not counted. In the first, a concurrency test failed in the unmodified control. In the second, a rerun of 30, the control timed out while the development computer was in connected standby. Standby also began during the full round, so every mutation from then on, and every other one detected only by a timeout or a concurrency test, was run again at normal speed with a passing control (93). In standby the lifecycle tests also failed once, with one failure in 1,290 s. The failing test was not recorded. At normal speed all 57 pass, in about 30 s.

Two survivors of the full round were missing cases. Tests were added, and both mutations are now detected.

## <a id="review"></a>7. Independent review

An AI reviewer, not a specialist review, attacked the change with probes. It found no state that goes back, no deadlock in the lock order, and no way to run or accept an abandoned or executing invocation.

| ID | Finding | Disposition |
|---|---|---|
| H-1 | A record lost while another invocation was being issued did not stop that one. It was accepted | Corrected: rules 4 and 5 |
| H-2 | A lost answer to `issue` stopped the ledger after an interruption, but not after an exception or an illegible answer | Corrected: one rule for all |
| H-3 | The guard looked only at the outermost type. Nested values, lazy attributes and the lookup of `for_binding` still let text out | Corrected |
| H-4 | A profile that changed its binding while the bytes were read was recorded as `evidence_invalid` | Corrected: the boundary is checked again before the label is given |
| H-5 | The ledger could stop although the reference was known, and the host could not see that it had stopped | Partly corrected: known references no longer stop it, and `unaccounted()` shows a gap. The rest is H-16 |
| H-6 | A used reference of any size or type was kept in the entry | Corrected |
| H-7 | A second, empty release answer counted as complete | No longer possible: the records are read once |
| H-8 | A reference contested at the last moment gave two different refusals | Corrected |
| H-9 | Views such as `dict.keys()` were refused as profile answers | Corrected |
| H-10 | Evidence with a native value that is no object made the profile fail and was recorded as `boundary_failed` | Corrected: refused before the profile is asked |
| H-11 | Calling the ledger from a signal handler can hang | Documented |
| H-12 | Asking `releases` again changes the issuer's contract | Withdrawn ([§5](#proposal)) |

A second pass on the corrected code confirmed that H-1 is closed and found:

| ID | Finding | Disposition |
|---|---|---|
| H-13 | An issuer that refuses by raising an exception stops the ledger for all jobs | **Open, owner decision** ([§5](#proposal)). Stated on the interface, and a test shows it |
| H-14 | A reference without a place in a full ledger rejected the correct output of another invocation | Corrected |
| H-15 | A read-only map over a subclass of `dict` still let text out | Corrected |
| H-16 | An interruption just after a reference was recorded stopped the ledger | Corrected, except for one line: between storing the reference and noting its position |
| H-17 | An invocation stopped by the gap of another one was reported as `credentials_refused` | Corrected: `reference_unaccounted` |
| H-18 | No release record, and a stated reference that cannot be read, counted as complete | Corrected: a gap |

## <a id="baselines"></a>8. Baselines and regression

Produced by the same scripts as in the [0.5 record](protocol-0.5-implementation.md#baselines) and compared with the results from `bd21978`. All are equal.

| Output | Count | Result |
|---|---|---|
| AWS 0.2 outputs | 119 and 34 | unchanged |
| WP4-A (0.3), AWS Stage 2 (0.3), B-1 (0.4) | 138, 45, 45 | unchanged |
| Stage 3A outputs collected from the older tests | 410 | unchanged. One of the 62 older tests in this harness fails, as it does on `bd21978` |
| Collector recordings | 147 files | unchanged |
| Replay digests | 6 | unchanged |
| Candidate `7796c08` manifest | 1 | unchanged |

No existing manifest, registry, migration, vector, workflow or dependency has a change in the diff. Protocol 0.5 identities, digests and the association checks are unchanged.

The full sequential regression, pull-request CI and manual CI run on the final commit. A document inside that commit cannot hold them, so they are in the checkpoint comment of the pull request, with every failure and skipped test.

## <a id="limits"></a>9. Limitations

- **A stopped ledger cannot be resumed** ([§5](#proposal)).
- **An acceptance is never taken back.** If C is accepted while an older run B is still under way, and B's records then show C's reference, C stays accepted. Waiting for B would make parallel attempts depend on each other.
- **An invocation that hangs in its executor or issuer cannot be given up.** That needs a reviewed cancellation mechanism.
- **Interruptions are treated cautiously.** Around the request for credentials, one can stop the ledger although nothing was issued.
- **The line-by-line tests interrupt between lines of the ledger,** not inside one line. The probe with real signals covers only the moments it happened to hit.
- **The ledger must not be called from a signal handler.**
- **Association is not authenticity,** and an issuer and executor that are wrong in the same way are not noticed. Both are as before ([0.5 record, §8](protocol-0.5-implementation.md#limits)).
- **In memory only.** After the process ends, no used reference or identifier is known.
- **The limits** 1,024 entries, 65,536 invocations, 131,072 references and 16 records are provisional.

## <a id="open"></a>10. Open points

- **Owner decision:** the option in [§5](#proposal). Decided on 2027-01-02, see [§5a](#disposition).
- **Not authorized and not done:** merging, the S3 adapter (3B-2), Lambda, Azure, live access, credential broker changes, persistence, and runtime, worker, scheduler or agent activation.
- **Open reviews and gates.** Security, privacy, provider and architecture reviews; CA-DEC-006, 009 and 010 (Proposed); G11, G12 and G13; BL-2 to BL-6 of the [design](aws-stage3b-s3-design.md#decisions).
- **Unexplained failure.** The product-kit job of manual run 53109662176 stays a failure without a known cause ([issue 75](https://github.com/rpahasara/cloud-autopsy/issues/75)).
