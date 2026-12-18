"""First-party AWS adapter package (CA-MS-06 Tier 1 synthetic stage). Standard library only; synthetic only.

Loaded by ``worker/adapters/aws_ec2_adapter.py`` inside the runtime (relative imports only, so that nothing
outside this package is imported under isolation) and by the trusted platform profile
(``app/aws_profile.py``), which re-checks every result with the same reviewed, pure functions. ``adapter_v3`` (WP4-A) is the in-process
``ca-adapter-protocol/0.3`` encoding; the runtime entry point does not use it.
"""
