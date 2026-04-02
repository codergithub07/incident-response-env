"""
Data models for the IT Incident Response environment.

This environment simulates the work of an on-call SRE/DevOps engineer
who must triage, investigate, and resolve production incidents.
"""

from typing import Any, Dict, List, Optional

from openenv.core.env_server.types import Action, Observation
from pydantic import Field


# ---------------------------------------------------------------------------
# Action
# ---------------------------------------------------------------------------

class IncidentAction(Action):
    """
    A structured action an agent can take during an incident.

    The ``action_type`` field controls which phase the action targets:

    - ``classify``      — Assign severity, incident type, and affected service.
    - ``query_logs``    — Request a filtered log slice for investigation.
    - ``query_metrics`` — Request a metrics snapshot for a service.
    - ``diagnose``      — Submit a root-cause analysis.
    - ``remediate``     — Propose and apply remediation steps.
    - ``communicate``   — Draft a stakeholder status update.
    """

    action_type: str = Field(
        ...,
        description=(
            "One of: classify | query_logs | query_metrics | diagnose | remediate | communicate"
        ),
    )

    # --- classify fields ---
    severity: Optional[str] = Field(
        None,
        description="Incident severity: P0 (critical), P1 (high), P2 (medium), P3 (low)",
    )
    incident_type: Optional[str] = Field(
        None,
        description=(
            "Type of incident: availability | performance | data_corruption | "
            "security | configuration | resource_exhaustion"
        ),
    )
    affected_service: Optional[str] = Field(
        None, description="Primary service or component impacted (e.g. 'payment-service')"
    )

    # --- investigation fields ---
    query: Optional[str] = Field(
        None,
        description="Search keyword or service name for log/metric queries",
    )
    time_range_minutes: Optional[int] = Field(
        None, description="Look-back window in minutes for log/metric queries"
    )

    # --- diagnose fields ---
    root_cause: Optional[str] = Field(
        None,
        description="Short slug describing root cause (e.g. 'connection_pool_exhaustion')",
    )
    affected_components: Optional[List[str]] = Field(
        None, description="List of affected system components"
    )
    evidence: Optional[List[str]] = Field(
        None, description="List of evidence strings supporting the diagnosis"
    )
    confidence: Optional[float] = Field(
        None, ge=0.0, le=1.0, description="Confidence in diagnosis (0.0–1.0)"
    )

    # --- remediate fields ---
    remediation_steps: Optional[List[str]] = Field(
        None, description="Ordered list of remediation actions to resolve the incident"
    )
    estimated_resolution_minutes: Optional[int] = Field(
        None, description="Estimated time to resolution in minutes"
    )

    # --- communicate fields ---
    audience: Optional[str] = Field(
        None,
        description="Target audience: engineering | management | customers | all",
    )
    message: Optional[str] = Field(
        None,
        description="Status update message for stakeholders",
    )


# ---------------------------------------------------------------------------
# Observation
# ---------------------------------------------------------------------------

class IncidentObservation(Observation):
    """
    The state an agent observes at each step of an incident episode.

    Fields inherited from ``Observation``:
        done (bool)     — whether the episode has ended
        reward (float)  — reward for the last action
        metadata (dict) — arbitrary extras

    Custom fields below carry the incident context and live state.
    """

    # Episode / task identity
    task: str = Field(..., description="Active task: classify | diagnose | resolve")
    incident_id: str = Field(..., description="Unique incident identifier")
    scenario_index: int = Field(..., description="Which scenario within the task")

    # Incident description (presented to agent)
    title: str = Field(..., description="One-line incident title")
    description: str = Field(..., description="Detailed incident description")
    alerts: List[Dict[str, Any]] = Field(
        default_factory=list, description="List of alert dicts (name, service, message, severity_hint, timestamp)"
    )
    logs: List[str] = Field(
        default_factory=list,
        description="Log lines revealed so far (via query_logs actions)",
    )
    metrics: Dict[str, Any] = Field(
        default_factory=dict,
        description="Metrics revealed so far (via query_metrics actions)",
    )

    # Episode progress
    step: int = Field(..., description="Current step number (1-indexed)")
    max_steps: int = Field(..., description="Maximum steps allowed in this episode")
    phase: str = Field(
        ...,
        description="Current episode phase: triage | investigation | diagnosis | remediation | communication | done",
    )

    # Guidance
    available_actions: List[str] = Field(
        ..., description="Action types the agent may use at this step"
    )
    feedback: str = Field(
        default="",
        description="Textual feedback about the result of the last action",
    )
    score_so_far: float = Field(
        default=0.0, description="Cumulative normalised score earned so far (0.0–1.0)"
    )
