"""
IT Incident Response Environment — core implementation.

State machine per episode:

  reset() ──→ phase='triage'
               │
               ▼ (classify action)
            phase='investigation'   ← (query_logs / query_metrics, repeatable)
               │
               ▼ (diagnose action)
            phase='remediation'
               │
               ▼ (remediate action)
            phase='communication'
               │
               ▼ (communicate action)
            phase='done'  →  done=True

For classify task: only triage phase exists (done after 1 step).
For diagnose task: triage(optional) + investigation + diagnosis phases.
For resolve task: all phases.
"""

from typing import Any, Dict, List, Optional
from uuid import uuid4

from openenv.core.env_server.interfaces import Environment
from openenv.core.env_server.types import State

try:
    from ..models import IncidentAction, IncidentObservation
    from .tasks import Scenario, get_scenario
    from . import graders
except ImportError:
    from models import IncidentAction, IncidentObservation
    from server.tasks import Scenario, get_scenario
    from server import graders


# Phase ordering per task
_TASK_PHASES = {
    "classify": ["triage", "done"],
    "diagnose": ["investigation", "done"],
    "resolve": ["triage", "investigation", "diagnosis", "remediation", "communication", "done"],
}

_PHASE_ACTIONS = {
    "triage": ["classify"],
    "investigation": ["query_logs", "query_metrics", "diagnose"],
    "diagnosis": ["diagnose"],
    "remediation": ["remediate"],
    "communication": ["communicate"],
    "done": [],
}


class IncidentResponseEnvironment(Environment):
    """
    Simulates the work of an on-call SRE resolving production incidents.

    Three tasks of increasing difficulty:
      classify  – single-action incident triage (easy)
      diagnose  – investigate logs/metrics then identify root cause (medium)
      resolve   – full pipeline: classify, investigate, diagnose, remediate, communicate (hard)

    Episodes are parameterised by task name and scenario index passed via the
    reset payload's ``metadata`` field:
        {"task": "resolve", "scenario": 0}

    Defaults to task="classify", scenario=0.
    """

    SUPPORTS_CONCURRENT_SESSIONS: bool = True

    def __init__(self) -> None:
        self._state = State(episode_id=str(uuid4()), step_count=0)
        self._task: str = "classify"
        self._scenario_index: int = 0
        self._phase: str = "triage"
        self._phase_index: int = 0
        self._cumulative_score: float = 0.0
        self._revealed_logs: List[str] = []
        self._revealed_metrics: Dict[str, Any] = {}
        self._steps_in_investigation: int = 0
        self._done: bool = False
        # Auto-load default scenario so HTTP stateless step() works without a prior reset()
        self._scenario: Scenario = get_scenario(self._task, self._scenario_index)

    # -----------------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------------

    def reset(
        self,
        task: str = "classify",
        scenario: int = 0,
        seed: Optional[int] = None,
        episode_id: Optional[str] = None,
    ) -> IncidentObservation:
        """
        Reset the environment for a new episode.

        Args:
            task: One of "classify", "diagnose", "resolve".
            scenario: Scenario index within the task (wraps modulo pool size).
            seed: Ignored (reserved for OpenEnv spec compatibility).
            episode_id: Ignored (episode_id is auto-generated).
        """
        self._task = task
        self._scenario_index = int(scenario)

        if self._task not in _TASK_PHASES:
            self._task = "classify"

        self._scenario = get_scenario(self._task, self._scenario_index)
        self._state = State(episode_id=str(uuid4()), step_count=0)
        self._phase_index = 0
        self._phase = _TASK_PHASES[self._task][0]
        self._cumulative_score = 0.0
        self._revealed_logs = []
        self._revealed_metrics = {}
        self._steps_in_investigation = 0
        self._done = False

        return self._build_observation(
            reward=0.0,
            feedback=f"Incident {self._scenario.incident_id} opened. Task: {self._task}. "
                     f"Read the description and alerts carefully before acting.",
        )

    def step(self, action: IncidentAction) -> IncidentObservation:  # type: ignore[override]
        """Execute one action and return the updated observation."""
        self._state.step_count += 1
        step = self._state.step_count

        if self._done:
            return self._build_observation(
                reward=0.0, feedback="Episode is already done. Call reset() to start a new one."
            )

        # Check step limit
        if step > self._scenario.max_steps:
            self._done = True
            return self._build_observation(
                reward=0.0,
                feedback=f"Max steps ({self._scenario.max_steps}) reached. Episode ended.",
            )

        action_type = (action.action_type or "").lower().strip()
        allowed = _PHASE_ACTIONS.get(self._phase, [])

        if action_type not in allowed and self._phase != "investigation":
            feedback = (
                f"Action '{action_type}' not allowed in phase '{self._phase}'. "
                f"Allowed: {allowed}"
            )
            return self._build_observation(reward=0.0, feedback=feedback)

        reward, feedback = self._dispatch(action, action_type, step)
        self._cumulative_score += reward

        return self._build_observation(reward=reward, feedback=feedback)

    @property
    def state(self) -> State:
        return self._state

    # -----------------------------------------------------------------------
    # Internal helpers
    # -----------------------------------------------------------------------

    def _dispatch(self, action: IncidentAction, action_type: str, step: int):
        sc = self._scenario
        ad = action.model_dump()

        # --- classify ---
        if action_type == "classify":
            if self._task == "classify":
                reward, fb = graders.grade_classify(ad, sc)
                self._advance_phase()
            elif self._task == "resolve" and self._phase == "triage":
                reward, fb = graders.grade_resolve_classify(ad, sc)
                self._advance_phase()
            else:
                reward, fb = 0.0, "classify not valid here."
            return reward, fb

        # --- query_logs ---
        if action_type == "query_logs":
            self._steps_in_investigation += 1
            query = (action.query or "").lower()
            new_lines = []
            for key, lines in sc.log_pool.items():
                if key.lower() in query or query in key.lower() or not query:
                    for ln in lines:
                        if ln not in self._revealed_logs:
                            new_lines.append(ln)
                            self._revealed_logs.append(ln)
            if new_lines:
                fb = f"query_logs '{action.query}': {len(new_lines)} new log line(s) revealed."
            else:
                fb = f"query_logs '{action.query}': no new logs found."
            if self._task == "diagnose" and self._phase == "investigation":
                pass  # stay in investigation phase
            return 0.0, fb

        # --- query_metrics ---
        if action_type == "query_metrics":
            self._steps_in_investigation += 1
            query = (action.query or "").lower()
            new_metrics = {}
            for key, data in sc.metric_pool.items():
                if key.lower() in query or query in key.lower() or not query:
                    if key not in self._revealed_metrics:
                        new_metrics[key] = data
                        self._revealed_metrics[key] = data
            if new_metrics:
                fb = f"query_metrics '{action.query}': data for {list(new_metrics.keys())} revealed."
            else:
                fb = f"query_metrics '{action.query}': no new metrics found."
            return 0.0, fb

        # --- diagnose ---
        if action_type == "diagnose":
            if self._task == "diagnose":
                reward, fb = graders.grade_diagnose(ad, sc, self._steps_in_investigation + 1)
                self._advance_phase()
            elif self._task == "resolve":
                # In resolve, diagnosis follows investigation
                reward, fb = graders.grade_resolve_diagnose(ad, sc, self._steps_in_investigation + 1)
                # Skip to remediation phase
                self._set_phase("remediation")
            else:
                reward, fb = 0.0, "diagnose not valid for this task."
            return reward, fb

        # --- remediate ---
        if action_type == "remediate":
            if self._task == "resolve" and self._phase == "remediation":
                reward, fb = graders.grade_remediation(ad, sc)
                self._advance_phase()
            else:
                reward, fb = 0.0, "remediate only valid in resolve task, remediation phase."
            return reward, fb

        # --- communicate ---
        if action_type == "communicate":
            if self._task == "resolve" and self._phase == "communication":
                reward, fb = graders.grade_communication(ad, sc)
                self._advance_phase()
            else:
                reward, fb = 0.0, "communicate only valid in resolve task, communication phase."
            return reward, fb

        return 0.0, f"Unknown action_type '{action_type}'."

    def _advance_phase(self) -> None:
        phases = _TASK_PHASES[self._task]
        self._phase_index = min(self._phase_index + 1, len(phases) - 1)
        self._phase = phases[self._phase_index]
        if self._phase == "done":
            self._done = True

    def _set_phase(self, phase: str) -> None:
        phases = _TASK_PHASES[self._task]
        if phase in phases:
            self._phase_index = phases.index(phase)
            self._phase = phase
        if self._phase == "done":
            self._done = True

    def _build_observation(self, reward: float, feedback: str) -> IncidentObservation:
        sc = self._scenario
        allowed = _PHASE_ACTIONS.get(self._phase, [])

        # For investigation phase, append helpful guidance
        if self._phase == "investigation":
            allowed_display = ["query_logs", "query_metrics", "diagnose"]
        else:
            allowed_display = allowed

        return IncidentObservation(
            # Episode
            task=self._task,
            incident_id=sc.incident_id,
            scenario_index=self._scenario_index,
            # Incident
            title=sc.title,
            description=sc.description,
            alerts=sc.alerts,
            logs=list(self._revealed_logs),
            metrics=dict(self._revealed_metrics),
            # Progress
            step=self._state.step_count,
            max_steps=sc.max_steps,
            phase=self._phase,
            available_actions=allowed_display,
            feedback=feedback,
            score_so_far=round(self._cumulative_score, 4),
            # Openenv base fields
            done=self._done,
            reward=reward,
        )
