# CA-AIR-001 source report (original DeepSeek output)

**Status: STORED UNCHANGED; CHECKSUM VERIFIED (2026-12-10).** This directory keeps the original DeepSeek report apart from the reconciled record ([CA-AIR-001](../CA-AIR-001-deepseek.md)). The source is **AI-assisted and partially repository-informed**: DeepSeek is an AI system, not a human specialist, and it saw only part of the repository. It is not a specialist review, an approval or a security acceptance. Its text is kept as evidence of what was reported; the reconciled record governs the dispositions.

| Field | Value |
|---|---|
| File | `CA-AIR-001-deepseek-original.txt`, stored byte-for-byte as supplied (CRLF line endings kept; `.gitattributes` in this directory disables line-ending conversion) |
| Source | DeepSeek AI-assisted security review |
| Reviewed baseline | `b71e41c4e17cda7411453d38e69e585320d98f51` |
| Supplied | 2026-12-10, by the product owner |
| Generation date | Unknown (not stated in the source and not confirmed by the owner) |
| Size | 28,028 bytes (matches the owner-supplied value) |
| SHA-256 | `f0a855142b7fdfbd56bcabfce597abaaeb424abfc8c3f4ff5d86c65d0bda4573` (matches the owner-supplied value) |
| Checksum file | `SHA256SUMS` |
| Original finding IDs | 25, each appearing once in the source: ARCH-01, ARCH-02, RLS-01, RLS-02, ROLE-01, ROLE-02, PROC-01, PROC-02, NET-01, CRED-01, CRED-02, VAL-01, VAL-02, ID-01, ID-02, QUEUE-01, QUEUE-02, LOG-01, LOG-02, SC-01, SC-02, CI-01, TLS-01, AUDIT-01, CLOUD-01 |

Verify with:

```
sha256sum -c SHA256SUMS
```

## CA-AIR-003 source report (original DeepSeek output)

**Status: STORED UNCHANGED; CHECKSUM VERIFIED (2026-12-11).** Reconciled in [CA-AIR-003](../CA-AIR-003-deepseek.md). AI-assisted; DeepSeek read the repository at the commit below and **executed no tests**.

| Field | Value |
|---|---|
| File | `CA-AIR-003-deepseek-original.txt`, stored byte for byte as supplied (CRLF line endings kept; `-text` in `.gitattributes`) |
| Source | DeepSeek AI-assisted adversarial security review |
| Reviewed commit | `31b55ad8f39c52dc96af77675db66928a20e842d` (earlier than the head submitted with it, `62595f6`) |
| Supplied | 2026-12-11, by the product owner |
| Size | 21,473 bytes (matches the owner-supplied value) |
| SHA-256 | `83c840606b19eccb867cc92f2f37d9c315002abdf1147973aaaf223a951c4f04` (matches the owner-supplied value; verified before and after staging) |
| Checksum file | `SHA256SUMS` |
| Original finding IDs | 8: ISO-01, ISO-02, ISO-03, TLS-02, AUDIT-02, MIGRATION-01, OBS-02, SUPPLY-01; plus a reassessment of the 25 CA-AIR-001 findings |
| Declared inaccessible | Listed in [CA-AIR-003 §1.1](../CA-AIR-003-deepseek.md#record) |
