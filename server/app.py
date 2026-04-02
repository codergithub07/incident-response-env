"""
FastAPI application for the IT Incident Response OpenEnv environment.

Endpoints (provided by openenv.core.env_server.http_server.create_app):
  POST /reset   — Reset the environment; returns initial IncidentObservation
  POST /step    — Execute one IncidentAction; returns updated IncidentObservation
  GET  /state   — Return current State (episode_id, step_count)
  GET  /schema  — Return action/observation JSON schemas
  WS   /ws      — WebSocket for persistent sessions

Usage (dev):
  uvicorn server.app:app --reload --host 0.0.0.0 --port 8000

Usage (production / Docker):
  uvicorn server.app:app --host 0.0.0.0 --port 8000 --workers 2
"""

try:
    from openenv.core.env_server.http_server import create_app
except Exception as e:
    raise ImportError(
        "openenv-core is required. Install with: pip install openenv-core"
    ) from e

try:
    from ..models import IncidentAction, IncidentObservation
    from .ir_environment import IncidentResponseEnvironment
except (ImportError, ModuleNotFoundError):
    from models import IncidentAction, IncidentObservation
    from server.ir_environment import IncidentResponseEnvironment


app = create_app(
    IncidentResponseEnvironment,
    IncidentAction,
    IncidentObservation,
    env_name="incident_response_env",
    max_concurrent_envs=4,
)


def main(host: str = "0.0.0.0", port: int = 8000) -> None:
    import uvicorn
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
