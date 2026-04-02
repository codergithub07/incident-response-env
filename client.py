"""
IT Incident Response — Environment Client.

Use this client in inference scripts and evaluation harnesses to interact
with a running IncidentResponseEnvironment server.

Examples::

    # Connect to a local server
    with IncidentResponseEnv(base_url="http://localhost:8000") as client:
        result = client.reset(task="classify", scenario=0)
        print(result.observation.title)
        result = client.step(IncidentAction(
            action_type="classify",
            severity="P1",
            incident_type="availability",
            affected_service="payment-service",
        ))
        print(result.reward, result.done)

    # Start from Docker image automatically
    client = IncidentResponseEnv.from_docker_image("incident-response-env:latest")
    try:
        result = client.reset(task="diagnose", scenario=0)
        ...
    finally:
        client.close()
"""

from typing import Any, Dict, Optional

from openenv.core import EnvClient
from openenv.core.client_types import StepResult
from openenv.core.env_server.types import State

from models import IncidentAction, IncidentObservation


class IncidentResponseEnv(EnvClient[IncidentAction, IncidentObservation, State]):
    """
    WebSocket client for the IT Incident Response environment.

    Each instance maintains a dedicated session on the server, allowing
    multiple parallel evaluations.
    """

    async def reset(self, task: str = "classify", scenario: int = 0, **kwargs) -> Any:
        """Reset the environment with task and scenario selection."""
        return await super().reset(task=task, scenario=scenario, **kwargs)

    def _step_payload(self, action: IncidentAction) -> Dict[str, Any]:
        """Serialise an IncidentAction to the wire format."""
        return action.model_dump(exclude_none=True)

    def _parse_result(self, payload: Dict[str, Any]) -> StepResult[IncidentObservation]:
        obs_data = payload.get("observation", {})
        observation = IncidentObservation(
            # episode identity
            task=obs_data.get("task", ""),
            incident_id=obs_data.get("incident_id", ""),
            scenario_index=obs_data.get("scenario_index", 0),
            # incident
            title=obs_data.get("title", ""),
            description=obs_data.get("description", ""),
            alerts=obs_data.get("alerts", []),
            logs=obs_data.get("logs", []),
            metrics=obs_data.get("metrics", {}),
            # progress
            step=obs_data.get("step", 0),
            max_steps=obs_data.get("max_steps", 1),
            phase=obs_data.get("phase", ""),
            available_actions=obs_data.get("available_actions", []),
            feedback=obs_data.get("feedback", ""),
            score_so_far=obs_data.get("score_so_far", 0.0),
            # base
            done=payload.get("done", False),
            reward=payload.get("reward"),
            metadata=obs_data.get("metadata", {}),
        )
        return StepResult(
            observation=observation,
            reward=payload.get("reward"),
            done=payload.get("done", False),
        )

    def _parse_state(self, payload: Dict[str, Any]) -> State:
        return State(
            episode_id=payload.get("episode_id", ""),
            step_count=payload.get("step_count", 0),
        )
