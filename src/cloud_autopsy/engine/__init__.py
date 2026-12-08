"""Deterministic investigation engine (CA-P2-005a slice). All versions are provisional.

Pure functions over a verified sealed input: no I/O, no database driver, no model calls and
no access to evaluation data. The flow is:

  verified frozen input + its evidence records + declared clock domains
    -> timeline (interval ordering that never invents chronology)
    -> hypothesis ledger over a small explicit mechanism catalog
    -> versioned investigation result with exact citations, gaps, contradictions or abstention

The run plan pins the rule versions below (``plan.rule_versions``), so a result can always be
traced to the exact rules that produced it, and a plan that pins other versions is refused.
"""

ENGINE_VERSION = "ca-engine/0.1-provisional"
# 0.2 (CA-P2-006a): ``inputs.clock_declaration_digest`` binds the result to the run's frozen
# clock-domain declaration. A 0.1 result never carried it; 0.1 is not produced or accepted.
RESULT_VERSION = "ca-investigation-result/0.2-provisional"
RESULT_DIGEST_ALGORITHM = "ca-investigation-result-sha256/0.2-provisional"
CLOCK_DECLARATION_VERSION = "ca-clock-declaration/0.1-provisional"
CLOCK_DECLARATION_ALGORITHM = "ca-clock-declaration-sha256/0.1-provisional"
TIMELINE_RULES_VERSION = "ca-timeline-rules/0.1-provisional"
CATALOG_VERSION = "ca-mechanism-catalog/0.1-provisional"
# CA-P2-007c R2, decision D14: mechanism catalog 0.2 is catalog 0.1 plus one ``config_limit_reduction``
# prerequisite, ``consumption_consistent`` (mixed configuration consumption, see ``mechanisms``). Every other
# mechanism, prerequisite, ordering and safeguard is the 0.1 rule. Only rule profile 4 pins it.
CATALOG_VERSION_V2 = "ca-mechanism-catalog/0.2-provisional"
CONSUMPTION_CONSISTENCY_CATALOGS = (CATALOG_VERSION_V2,)

# CA-P2-005b: timeline rules 0.2 choose a record's ``observed`` stamp for causal ordering when it has
# one (no fallback to ``event``), and its ``event`` stamp otherwise. 0.1 always uses ``event``.
TIMELINE_RULES_VERSION_V2 = "ca-timeline-rules/0.2-provisional"
# CA-P2-004g (causal-scope guard): timeline rules 0.3 order exactly as 0.2 and add one rule. A change or a symptom
# can establish a *positive* causal prerequisite only when its ``observed`` bracket lies entirely inside the plan
# window. Contradictions still use every observation, inside the window or not, and identity evidence (pods,
# ReplicaSets) needs no bracket. 0.1 and 0.2 are unchanged, so every stored result replays byte-identically.
TIMELINE_RULES_VERSION_V3 = "ca-timeline-rules/0.3-provisional"
SCOPED_TIMELINE_RULES = (TIMELINE_RULES_VERSION_V3,)
OBSERVED_FIRST_TIMELINE_RULES = (TIMELINE_RULES_VERSION_V2, TIMELINE_RULES_VERSION_V3)

RULE_VERSIONS = {
    "clock-declaration": CLOCK_DECLARATION_VERSION,
    "investigation-engine": ENGINE_VERSION,
    "investigation-result": RESULT_VERSION,
    "mechanism-catalog": CATALOG_VERSION,
    "timeline-rules": TIMELINE_RULES_VERSION,
}
# Rule profiles: a plan pins exactly one. Profile 1 is every existing plan and stays the default, so
# existing plans, results and digests are byte-identical. Profile 2 differs in timeline rules alone and
# is accepted only with contract profile 3 (observation kinds 0.3, the only records with ``observed``).
# Profile 4 (D14) is profile 3 with mechanism catalog 0.2, accepted only with contract profile 5 (kinds 0.5).
RULE_PROFILES = (
    RULE_VERSIONS,
    {**RULE_VERSIONS, "timeline-rules": TIMELINE_RULES_VERSION_V2},
    {**RULE_VERSIONS, "timeline-rules": TIMELINE_RULES_VERSION_V3},   # profile 3: 0.2 plus the window scope
    {**RULE_VERSIONS, "timeline-rules": TIMELINE_RULES_VERSION_V3,    # profile 4: 3 plus consumption consistency
     "mechanism-catalog": CATALOG_VERSION_V2},
)
PROFILES = (1, 2, 3, 4)


def required_rule_versions(profile=1):
    """The rule versions a plan pins for ``profile`` (1, the default, 2, 3 or 4)."""
    if profile not in PROFILES:
        raise ValueError("unknown rule profile")
    return dict(RULE_PROFILES[profile - 1])


def rule_profile(rule_versions):
    """1, 2, 3 or 4 when ``rule_versions`` is exactly one profile, else None."""
    for n, profile in enumerate(RULE_PROFILES, 1):
        if dict(rule_versions) == profile:
            return n
    return None
