# CA-MS-01 execution instructions for approved repository actions (not executed)

**Status: PREPARED, NOT EXECUTED.** These are the steps to carry out the repository actions the owner approved in the [Stage 1 dispositions](dispositions.md#charter-policy) (G-1 to G-5, G-7). The documentation GO that recorded them did **not** authorize performing them. Each step needs its own explicit execution authorization, and each is listed separately so it can be authorized on its own.

General rules:
- run as the repository owner (`rpahasara`), with `gh` authenticated;
- read the state before and after each change and record both in a follow-up documentation PR;
- PR #14 and every other issue stay untouched.

## X-1 Private vulnerability reporting (R-07, G-1)

```bash
gh api repos/rpahasara/cloud-autopsy/private-vulnerability-reporting          # before: {"enabled": false}
gh api -X PUT repos/rpahasara/cloud-autopsy/private-vulnerability-reporting
gh api repos/rpahasara/cloud-autopsy/private-vulnerability-reporting          # after: {"enabled": true}
```

Follow-up: a documentation PR updates `SECURITY.md` to point reporters to GitHub's "Report a vulnerability" form. Reversible with `-X DELETE`.

## X-2 Secret scanning (R-05, G-2) and X-3 push protection (R-06, G-3)

```bash
gh api repos/rpahasara/cloud-autopsy --jq .security_and_analysis               # before
gh api -X PATCH repos/rpahasara/cloud-autopsy --input - <<'JSON'
{"security_and_analysis": {"secret_scanning": {"status": "enabled"},
                           "secret_scanning_push_protection": {"status": "enabled"}}}
JSON
gh api repos/rpahasara/cloud-autopsy --jq .security_and_analysis               # after
gh api "repos/rpahasara/cloud-autopsy/secret-scanning/alerts?state=open" --jq length
```

X-2 and X-3 can be authorized separately by sending only one key. Any alerts raised are reported by type and location only, never by value; triage of real findings belongs to the security reviewer when appointed. Reversible by setting `disabled`.

## X-4 Close issue #1 as superseded (R-01, G-4)

```bash
gh issue view 1 --json state                                                    # expect OPEN
gh issue close 1 --reason "not planned" --comment "Closed by product-owner disposition R-01 (CA-MS-01 Stage 1, 2026-12-09) as superseded by the product baseline in docs/product. Closing approves no requirement, architecture, security, risk or release decision; charter and SRS approval continue under CA-MS-01."
```

GitHub's close reasons are "completed" and "not planned"; "not planned" is suggested because the issue was superseded, not delivered. The owner may choose otherwise. Reopenable.

## X-5 Close issue #8 (R-02, G-5)

```bash
gh issue view 8 --json state                                                    # expect OPEN
gh issue close 8 --reason completed --comment "Closed by product-owner disposition R-02 (CA-MS-01 Stage 1, 2026-12-09): the development evaluation harness is implemented (CA-P2-007a and 007b score reports, archived under ca/eval-evidence-archive-ca-p2-007-199d5e1). This is NOT independent evaluation: CA-P2-007c remains blocked and is tracked in CA-MS-02 and CA-MS-33."
```

Reopenable.

## X-6 GitHub noreply author email for future commits (R-08, G-7)

This is a local configuration on the owner's own machines; it does not change history.

```bash
gh api user --jq '"\(.id)+\(.login)@users.noreply.github.com"'                 # prints the noreply address
git config --global user.email "<address printed above>"                         # or per repository without --global
git config user.email                                                            # verify
```

Optional, in the GitHub account settings (Emails): "Keep my email addresses private" and "Block command line pushes that expose my email". Existing commits, tags and bundles are not rewritten.

## Not covered here

- R-03 (keep issues open) and R-04 (PR #14) need no action.
- R-09 (scanner evaluation) belongs to CA-MS-04 under the dependency policy.
