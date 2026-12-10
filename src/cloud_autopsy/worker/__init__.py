"""Adapter worker runtime foundation (CA-MS-03, ING-003). Synthetic workloads only.

Layer rule (FND-007): this package imports only the standard library, ``cloud_autopsy.contracts`` and
``cloud_autopsy.core``. It is the only product package that starts child processes, and only from the
fixed entry-point table in ``runtime``; manifests and payloads never name a command.

Process separation is not a verified security sandbox. See ``runtime`` for the controls that are
implemented and those that remain unverified or deferred to CA-MS-04.
"""
