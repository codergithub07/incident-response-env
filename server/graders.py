"""
Graders for the IT Incident Response environment.

All graders return a float score in [0.0, 1.0] and a human-readable feedback string.
Grading is fully deterministic — no randomness, no LLM calls.
"""

from typing import Any, Dict, List, Optional, Tuple

from .tasks import Scenario


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _keyword_overlap(submitted: List[str], keywords: List[str]) -> float:
    """Fraction of ground-truth keywords present in any submitted string (case-insensitive)."""
    if not keywords:
        return 1.0
    joined = " ".join(s.lower() for s in submitted)
    matched = sum(1 for kw in keywords if kw.lower() in joined)
    return matched / len(keywords)


def _list_overlap(submitted: Optional[List[str]], expected: List[str]) -> float:
    """Fraction of expected items that appear in submitted list (case-insensitive)."""
    if not expected:
        return 1.0
    if not submitted:
        return 0.0
    submitted_lower = {s.lower() for s in submitted}
    matched = sum(1 for e in expected if e.lower() in submitted_lower)
    return matched / len(expected)


def _severity_score(submitted: Optional[str], expected: str) -> float:
    """
    Partial credit for severity:
    - Exact match → 1.0
    - One level off → 0.5
    - Two levels off → 0.2
    - More than two levels off → 0.0
    """
    order = ["P0", "P1", "P2", "P3"]
    if submitted is None:
        return 0.0
    s, e = submitted.upper(), expected.upper()
    if s == e:
        return 1.0
    if s not in order or e not in order:
        return 0.0
    diff = abs(order.index(s) - order.index(e))
    return max(0.0, 1.0 - diff * 0.4)


def _exact_match(submitted: Optional[str], expected: str) -> float:
    if submitted is None:
        return 0.0
    return 1.0 if submitted.lower().strip() == expected.lower().strip() else 0.0


def _soft_match(submitted: Optional[str], expected: str) -> float:
    """Return 1.0 if expected is a substring of submitted or vice-versa (case-insensitive)."""
    if submitted is None:
        return 0.0
    s, e = submitted.lower().strip(), expected.lower().strip()
    return 1.0 if (s == e or e in s or s in e) else 0.0


# ---------------------------------------------------------------------------
# Task 1: classify
# ---------------------------------------------------------------------------

def grade_classify(action_data: Dict[str, Any], scenario: Scenario) -> Tuple[float, str]:
    """
    Score a classify action.

    Weights:
        severity       0.40
        incident_type  0.30
        affected_service 0.30
    """
    gt = scenario.ground_truth

    sev_score = _severity_score(action_data.get("severity"), gt["severity"])
    type_score = _soft_match(action_data.get("incident_type"), gt["incident_type"])
    svc_score = _soft_match(action_data.get("affected_service"), gt["affected_service"])

    score = 0.40 * sev_score + 0.30 * type_score + 0.30 * svc_score

    parts = []
    if sev_score < 1.0:
        parts.append(f"severity: got '{action_data.get('severity')}', expected '{gt['severity']}' ({sev_score:.1f}/1.0)")
    else:
        parts.append(f"severity: ✓ '{gt['severity']}'")

    if type_score < 1.0:
        parts.append(f"incident_type: got '{action_data.get('incident_type')}', expected '{gt['incident_type']}' ({type_score:.1f}/1.0)")
    else:
        parts.append(f"incident_type: ✓ '{gt['incident_type']}'")

    if svc_score < 1.0:
        parts.append(f"affected_service: got '{action_data.get('affected_service')}', expected '{gt['affected_service']}' ({svc_score:.1f}/1.0)")
    else:
        parts.append(f"affected_service: ✓ '{gt['affected_service']}'")

    feedback = f"Classification score {score:.2f}/1.00 — " + " | ".join(parts)
    return round(score, 4), feedback


# ---------------------------------------------------------------------------
# Task 2: diagnose
# ---------------------------------------------------------------------------

def grade_diagnose(action_data: Dict[str, Any], scenario: Scenario, steps_used: int) -> Tuple[float, str]:
    """
    Score a diagnose action.

    Weights:
        root_cause         0.40
        affected_components 0.20
        evidence quality   0.30
        step efficiency    0.10  (penalty -0.05 per unnecessary investigation step beyond 1)
    """
    gt = scenario.ground_truth

    rc_score = _soft_match(action_data.get("root_cause"), gt["root_cause"])
    comp_score = _list_overlap(action_data.get("affected_components"), gt["affected_components"])
    evidence = action_data.get("evidence") or []
    ev_score = _keyword_overlap(evidence, gt["evidence_keywords"])

    # Step efficiency: 1 investigate step → full bonus, each extra step costs 0.05
    investigate_steps = max(0, steps_used - 1)  # first step = diagnose itself
    efficiency = max(0.0, 1.0 - 0.05 * max(0, investigate_steps - 1))

    score = (
        0.40 * rc_score
        + 0.20 * comp_score
        + 0.30 * ev_score
        + 0.10 * efficiency
    )

    parts = []
    if rc_score >= 1.0:
        parts.append(f"root_cause: ✓")
    else:
        parts.append(f"root_cause: '{action_data.get('root_cause')}' (expected close to '{gt['root_cause']}') — {rc_score:.2f}/1.0")

    parts.append(f"components: {comp_score:.2f}/1.0")
    parts.append(f"evidence coverage: {ev_score:.2f}/1.0 ({len(evidence)} items submitted)")
    parts.append(f"efficiency: {efficiency:.2f}/1.0 ({investigate_steps} investigation steps)")

    feedback = f"Diagnosis score {score:.2f}/1.00 — " + " | ".join(parts)
    return round(score, 4), feedback


# ---------------------------------------------------------------------------
# Task 3: resolve — per-phase graders
# ---------------------------------------------------------------------------

def grade_resolve_classify(action_data: Dict[str, Any], scenario: Scenario) -> Tuple[float, str]:
    """
    Phase 1 of resolve: classification (worth 0.20 of total episode reward).
    Uses same logic as grade_classify but scaled to 0.20.
    """
    raw, fb = grade_classify(action_data, scenario)
    return round(raw * 0.20, 4), f"[Phase: classify] {fb}"


def grade_resolve_diagnose(action_data: Dict[str, Any], scenario: Scenario, steps_used: int) -> Tuple[float, str]:
    """
    Phase 3 of resolve: diagnosis (worth 0.30 of total episode reward).
    """
    raw, fb = grade_diagnose(action_data, scenario, steps_used)
    return round(raw * 0.30, 4), f"[Phase: diagnose] {fb}"


def grade_remediation(action_data: Dict[str, Any], scenario: Scenario) -> Tuple[float, str]:
    """
    Phase 4 of resolve: remediation (worth 0.30 of total episode reward).

    Scores the remediation_steps list against expected remediation keywords.
    """
    gt = scenario.ground_truth
    steps = action_data.get("remediation_steps") or []
    kw_score = _keyword_overlap(steps, gt["remediation_keywords"])

    # Bonus for plausible length (at least 2 steps, at most 10)
    length_ok = 1.0 if 2 <= len(steps) <= 10 else 0.5
    raw = 0.80 * kw_score + 0.20 * length_ok

    score = round(raw * 0.30, 4)
    feedback = (
        f"[Phase: remediate] score {score:.2f}/0.30 — "
        f"keyword coverage {kw_score:.2f}/1.0, "
        f"{len(steps)} steps provided"
    )
    return score, feedback


def grade_communication(action_data: Dict[str, Any], scenario: Scenario) -> Tuple[float, str]:
    """
    Phase 5 of resolve: stakeholder communication (worth 0.20 of total episode reward).

    Scores the message field against expected communication keywords.
    Also awards small bonuses for audience specification and minimum message length.
    """
    gt = scenario.ground_truth
    message = action_data.get("message") or ""
    audience = action_data.get("audience") or ""

    kw_score = _keyword_overlap([message], gt["communication_keywords"])
    audience_bonus = 0.1 if audience else 0.0
    length_bonus = 0.1 if len(message) >= 80 else 0.0

    raw = min(1.0, 0.80 * kw_score + audience_bonus + length_bonus)
    score = round(raw * 0.20, 4)

    feedback = (
        f"[Phase: communicate] score {score:.2f}/0.20 — "
        f"keyword coverage {kw_score:.2f}/1.0, "
        f"audience={'✓' if audience else '✗'}, "
        f"length={'✓' if len(message) >= 80 else f'✗ ({len(message)} chars, need 80+)'}"
    )
    return score, feedback


def grade_investigation_step(action_data: Dict[str, Any], scenario: Scenario) -> Tuple[float, str]:
    """
    Resolve phase 2: investigation step (query_logs / query_metrics).
    Worth 0 direct reward — but reveals data that enables better diagnose/remediate scores.
    Returns small non-zero reward to indicate valid action.
    """
    return 0.0, "[Phase: investigate] Log/metric query executed — data revealed in observation."
