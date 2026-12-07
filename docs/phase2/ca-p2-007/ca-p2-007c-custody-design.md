# CA-P2-007c: authenticated custody anchors and owner-approved appointments

**Status: APPROVED (D10, [protocol §11.3](ca-p2-007c-protocol.md#d10)) AND IMPLEMENTED in the kit (`tools/product_kit/pk_sign.py`), 2026-12-07.**
- **No one appointed.** Nothing here appoints anyone, creates a declaration or holds a real key. No trust root, registry, appointment or declaration of any real person exists in this repository.
- **Independent mode stays unavailable** until authentic material and every other prerequisite exist: D1, S2 specialist acceptance, D9 trusted database provisioning, and offline image provisioning.
- **Unchanged:** CA-DEC-006 remains Proposed.

## 1. What changed

| Material | Before (consistency only) | Now (authenticated) |
|---|---|---|
| Custodian anchors | Format, order, one custodian name, chain match | Also signed by the appointed custodian's registered key (namespace `ca-pk-anchor`), and bound to the seal, session, candidate, toolkit, protocol and appointments (`ca-pk-anchor/0.2`). Required for an independent seal before truth is released |
| Appointments record | Schema, separation pairs, declaration digests | Also signed by the product owner (`ca-pk-appointments`), and bound to the signer registry, protocol, candidate and toolkit, with an identifier and an expiry (`ca-pk-appointments/0.2`) |
| Independence declarations | Schema, digest named by the appointments | Also signed by the appointee's own registered key (`ca-pk-declaration`), and bound to role, principal, key, protocol and candidate (`ca-pk-independence-declaration/0.2`) |

The unsigned versions (appointments 0.1, declarations 0.1) are refused. Unsigned anchors (0.1) are accepted only for internal validation, where nothing is independent.

## 2. Trust root

- **The trust root** is a `ca-pk-trust-root/0.1` record. It contains:
  - the owner's principal;
  - the owner's public key (ed25519, or a hardware-backed `sk-` key);
  - the key's SHA-256 fingerprint;
  - when it was established, and through which channel.
- **Established outside executor control.** The kit never trusts the file on its own. Every verifying command needs `--owner-fingerprint`, which the verifier obtains **from the product owner, out of band**: in person, or over a channel the executor cannot write to. The kit refuses a trust root whose key does not hash to that fingerprint. Whoever holds the files, the executor included, therefore cannot substitute a key without also deceiving the verifier through the separate channel.
- **Owner key use.** The owner's key signs only the signer registry and the appointments. It may not appear as any role's signing key.

## 3. Signer registry (allowed signers)

- **Contents.** The registry is a `ca-pk-signers/0.1` record signed by the owner (namespace `ca-pk-signers`). For each person it lists:
  - a person reference;
  - exactly one principal;
  - the roles that person may sign for;
  - one public key and its fingerprint.
- **Identity and role binding.** A signature counts only if the signer is registered for the role the material needs. Examples:
  - a declaration for `scorer_1` must be signed by the principal the appointments name for `scorer_1`, with that principal's registered key;
  - anchors must be signed by the appointed `truth_custodian`.
- **No shared keys.** Every key fingerprint is unique in the registry and differs from the owner's. A person has one principal and one entry.
- **Principals** are restricted to `[A-Za-z0-9][A-Za-z0-9._@+-]{0,127}`. They contain no spaces, quotes, commas or wildcards, which would be patterns in an OpenSSH allowed-signers file.

## 4. Rotation and revocation

- **Chain.** Registries form a chain:
  - each has the same `registry_id`, the next `serial`, and `supersedes_sha256` set to the digest of the one before;
  - each is signed by the owner.
  - The verifier passes the chain oldest first: first the registry the appointments bind, then every newer one. A gap, rollback or fork is refused.
- **Revocation** is permanent. A newer registry must keep every earlier revocation, and a revoked key may not remain a signer.
  - Revocations in the **newest** registry apply to everything verified: appointments, declarations and anchors, including material signed before the revocation. Revocation therefore fails closed: a compromised key invalidates the session, which must be re-sealed.
  - The revoked keys are checked by the kit and also passed to `ssh-keygen -Y verify -r`.
  - Revoking the owner key is refused: a new trust root is needed.
- **Rotation without revocation.** A key replaced in a newer registry stays valid for material bound to the older registry, because the appointments name the registry they rely on. The custody summary reports a rotated-out custodian key. New sessions bind the newer registry.

## 5. Binding and replay protection

| Material | Bound to |
|---|---|
| Registry | trust root (`owner_fingerprint`), predecessor (`supersedes_sha256`), `test_only` |
| Appointments | owner fingerprint, registry identifier and digest, protocol, candidate commit, toolkit manifest digest, `appointment_id`, `expires_utc`, `test_only`; per role: person, principal, key fingerprint, declaration digest |
| Declarations | role, person, principal, key fingerprint, protocol, candidate commit, author-restriction manifest digest, `test_only` |
| Seal | appointments digest (independent mode) |
| Anchors | seal digest, session, sequence and chain head, candidate commit, toolkit manifest digest, protocol, appointments digest, custodian principal |

**Replay protection.**
- **Anchors** from another seal or session are refused, because they name a different seal digest.
- **Appointments** from another candidate, toolkit, protocol or registry are refused. Expired appointments are refused.
- **Declarations** are pinned by digest inside the owner-signed appointments.
- **Duplicates.** Duplicate anchors are refused.
- **Time order.** Appointments may not predate the registry. A declaration may not predate its appointment or postdate the appointments record that names it.

## 6. Verification (fail closed)

`pk_sign.verify_signature` runs `ssh-keygen -Y verify` from OpenSSH:
- with a fixed argument list;
- with a temporary allowed-signers file holding only the one expected principal, namespace and key;
- with a revocation file;
- with the signed bytes on standard input.

It accepts only exit code 0 **and** exactly one `Good "<namespace>" signature for <principal> with … key <fingerprint>` line matching the expected namespace, principal and fingerprint.

It refuses on:
- a missing `ssh-keygen`;
- a timeout;
- a non-armored or oversized signature;
- a missing `.sig` file;
- an unknown namespace;
- a malformed key or principal;
- a revoked key;
- any other output.

**Signing** happens only on each person's own machine: `ssh-keygen -Y sign -f <key> -n <namespace> <file>` writes `<file>.sig`. The kit never signs, and never holds a private key.

**Commands.**
- `kit.py independence-gate`, `seal`, `execute` and `score` take `--trust-root`, `--owner-fingerprint`, `--registry` (repeated, oldest first), `--appointments` and `--declaration ROLE=PATH`. The signatures are found at `PATH.sig`.
- `kit.py anchor` writes a seal-bound `ca-pk-anchor/0.2` body for an independent seal, which the custodian then signs.
- `kit.py score` in independent mode authenticates every anchor before truth is released. `release_truth` refuses an independent seal without authenticated anchors.
- `kit.py verify-signature` checks one file.

## 7. Test material (never real)

The tests (`tests/product_kit/test_signatures.py`) generate throwaway ed25519 keys per test class, in a temporary directory, and sign synthetic fixtures with them:
- **Labeling.** Every test principal starts with `synthetic-test-`, and every record is `test_only: true`. Every declaration's attestation reads "SYNTHETIC TEST FIXTURE — not a declaration by any person".
- **The kit keeps test and real material apart:**
  - test material is accepted only through the Python API with `allow_test=True`, and the command line never sets it;
  - in test mode, real material is refused;
  - a gate passed on test material is labelled "SYNTHETIC TEST MATERIAL — NOT AN APPOINTMENT, NOT A DECLARATION", and `require_mode` refuses it for independent mode, so it can never seal, execute or score.

**Positive tests:**
- a complete signed synthetic set passes the gate;
- every namespace verifies;
- rotation keeps bound material valid;
- signed, seal-bound anchors release truth.

**Negative tests:**
- trust root: missing or wrong owner fingerprint; test material outside test mode; real material in test mode; a substituted trust-root key; missing `ssh-keygen`;
- registry: signed by someone else; altered after signing; wrong namespace; shared keys (between signers, or with the owner); wildcard, spaced, quoted or comma principals; one person with two entries; gap, rollback and fork; principal not registered for the role;
- revocation: revoked appointee; revoked custodian; the `ssh-keygen` revocation list enforced; a withdrawn revocation; a revoked key still listed as a signer;
- appointments: signed by an appointee instead of the owner; wrong namespace; altered after signing; wrong candidate, toolkit, protocol or registry; expired; unsigned; old version; key binding differing from the registry; separation of duties (executor as custodian);
- declarations: missing; signed by another appointee; altered after signing; bound to another candidate; engine developer as scorer; not an SSH signature;
- anchors: signed by the executor; replayed from another seal; an unsigned 0.1 anchor; duplicate; wrong namespace;
- command line: refuses test material, and the gate without a trust root.

## 7a. Independent-mode lock (D12)

Passing every check in this design does not unlock independent mode. The kit's independent-mode lock ([protocol §11.5](ca-p2-007c-protocol.md#d12)) refuses independent sealing, execution, truth release and scoring while D9 trusted database provisioning and S2 specialist acceptance are unresolved. Signature verification and the synthetic custody tests are unaffected.

## 8. Residual risks

- **The out-of-band fingerprint is procedural.** The kit cannot prove the verifier obtained it independently; a verifier who copies it from the executor defeats the trust root. The fingerprint and the channel are recorded, so this can be audited.
- **Latest-registry knowledge.** The kit applies the revocations in the newest registry it is given. It cannot know whether a newer one exists, so the verifier must obtain the current registry from the owner.
- **Time claims are self-asserted.** The times in signed documents are the signer's claims; SSH signatures carry no trusted timestamp. Ordering rests on the hash chain and the anchors.
- **Reuse of appointments** for a second seal of the same candidate and toolkit, within their expiry, is not prevented by the kit. Each seal names the appointments digest, so the custodian can detect reuse; one-session use is a custodian procedure.
- **Key custody.** Keys are only as safe as each person's machine; hardware-backed `sk-` keys are recommended. A compromised owner key needs a new trust root.
- **Out of scope:** a compromised product owner or custodian, and coercion. These are governance risks.
- **OpenSSH is trusted** for signature verification: it is an external tool, not a Python dependency.
