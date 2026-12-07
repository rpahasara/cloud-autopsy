# CA-P2-007c: authenticated custody anchors and owner-approved appointments (design)

**Status: DESIGN — NOT IMPLEMENTED, NOT APPROVED.** Nothing here appoints anyone, creates a declaration, or changes the protocol. It closes no finding by itself: F6 (anchors) and F7 (appointments and declarations) in the [kit page](ca-p2-007c-kit.md) stay open until the product owner approves a design and it is implemented and reviewed. Security specialist acceptance (S2) remains pending. CA-DEC-006 remains Proposed.

## 1. What the kit checks today, and what it cannot

| Material | Checked today | Not checked |
|---|---|---|
| Custodian anchors | Format; one custodian reference; time order; none before the session; the final one after the output freeze; each anchor matches the chain at its sequence number | Who made the anchor. Anyone holding the log could make a consistent set |
| Appointments record | Schema; one person per role; the separation pairs; every declaration's digest matches | That the product owner made it |
| Independence declarations | Schema; digest named by the appointments record; acknowledges the current author-restriction manifest | That the named person made it |

The kit uses only the Python standard library, which has no public-key signature verification. Authenticity therefore needs a tool outside the kit, with its result recorded and checked.

## 2. Threats addressed

1. An executor rewrites the attempt log and makes matching anchors.
2. Someone other than the custodian makes or replaces anchors.
3. Someone other than the product owner makes or edits the appointments record.
4. A declaration is made or edited by someone other than the appointee.
5. Material is replayed from another session.

Out of scope: a compromised product owner or custodian, and coercion. These are governance risks, recorded as such.

## 3. Proposed design

### 3.1 Signing mechanism
- **SSH signatures** (`ssh-keygen -Y sign` and `ssh-keygen -Y verify`), with a namespace per kind of material: `ca-pk-anchor`, `ca-pk-appointments` and `ca-pk-declaration`. OpenSSH is already present on every host the kit targets, so no Python dependency is added.
- An **allowed-signers file** maps each role to its public key. The product owner publishes it in a signed commit or tag in this repository, before any session.
- **Keys:** hardware-backed (`sk-ssh-ed25519`) where possible. Each person holds their own key; no key is shared or held by the executor.

### 3.2 Anchors (F6)
- The custodian signs each anchor document (the existing `ca-pk-anchor/0.1` content: session, sequence, chain head, time, and for the final anchor, the output aggregate) on the custodian's own machine.
- The executor sends the chain head to the custodian over a channel the executor cannot later rewrite, for example a message to the custodian or a ticket. The custodian makes and signs the anchor, then keeps it. The executor never holds the custodian's key.
- At truth release, the kit (proposed `release` extension) runs `ssh-keygen -Y verify` for each anchor against the allowed-signers file and the custodian's principal. It refuses release on any failure and records the verification output's digest in the release record.
- **Replay protection:** anchors already name the session and sequence; the signature binds them.

### 3.3 Appointments and declarations (F7)
- **Appointments:** the product owner signs the appointments record, or commits it in a signed commit or tag. The independence gate verifies that signature against the product owner's principal in the allowed-signers file.
- **Declarations:** each appointee signs their own declaration. The gate verifies each signature against that person's principal, and checks that the principal's key is the one the signed appointments record names.
- The kit will **never generate a declaration.** Its tests keep using only refusal cases and records that reference declarations that do not exist.

### 3.4 Kit changes (for a later, separately approved change)
- `pk_custody.verify_signature(material, signature, principal, namespace, allowed_signers)`: runs `ssh-keygen -Y verify` as a subprocess, with a fixed argument list, and returns the result. It fails closed if `ssh-keygen` is missing or reports anything other than a good signature.
- Add a `signature_sha256` and `principal` field to the anchor, appointments and declaration schemas (new schema versions; the old ones are refused in independent mode).
- Tests: good signature accepted; wrong key, wrong namespace, altered material, missing signature and a revoked key all refused. Test keys are generated per test in a temporary directory and are labelled as test material. No real person's key and no real declaration.

## 4. What remains a governance matter
- Choosing and approving the people (D1).
- Distributing and revoking keys, and keeping the allowed-signers file current.
- Custodian practice: where anchors are kept, how the custodian receives chain heads, and who can audit that.

## 5. Decision needed
The product owner to approve, amend or reject this design before implementation. Until then, independent mode stays blocked by D1 and by the open findings F6 and F7.
