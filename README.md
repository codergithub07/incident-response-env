---
title: IT Incident Response OpenEnv
emoji: 🚨
colorFrom: red
colorTo: red
sdk: docker
app_port: 7860
pinned: false
tags:
  - openenv
  - reinforcement-learning
  - agent-training
  - sre
  - incident-response
license: mit
---

# 🚨 IT Incident Response — OpenEnv Environment

An OpenEnv-compliant RL environment that simulates the real-world work of an on-call
Site Reliability Engineer (SRE) managing production incidents.

Agents must triage, investigate, diagnose, remediate, and communicate about incidents
— exactly as a human engineer would — earning rewards proportional to the quality and
accuracy of each action.

---

## 🎯 Motivation

Every technology company loses engineering time and revenue to production incidents.
Training AI agents to assist with incident response is one of the most commercially
valuable applications of agentic RL. This environment provides a controlled, reproducible
sandbox for that training, with realistic scenarios, partial-progress rewards, and
difficulty levels that challenge frontier models.

---

## 📋 Task Descriptions

| Task | Difficulty | Max Steps | Description |
|------|-----------|-----------|-------------|
| `classify` | 🟢 Easy | 1 | Given incident alerts, assign severity (P0–P3), incident type, and affected service |
| `diagnose` | 🟡 Medium | 5 | Investigate logs and metrics, then identify the root cause and supporting evidence |
| `resolve` | 🔴 Hard | 10 | Full pipeline: classify → investigate → diagnose → remediate → communicate |

### Task details

**classify** — The agent receives a title, description, and a set of monitoring alerts.
In a single action it must emit `{"action_type": "classify", "severity": "P1",
"incident_type": "availability", "affected_service": "payment-service"}`.
Partial credit is given per field, with severity allowing one-level-off tolerance.

**diagnose** — The agent sees the same initial context plus deeper signals.
It may use `query_logs` and `query_metrics` to retrieve relevant log lines and
metric snapshots, then must submit a `diagnose` action with `root_cause`,
`affected_components`, and `evidence`. Fewer investigation steps → efficiency bonus.

**resolve** — A multi-phase episode. The agent must sequentially:
1. `classify` the incident (Phase: triage)
2. (optionally) investigate via `query_logs` / `query_metrics` (Phase: investigation)
3. `diagnose` root cause (Phase: diagnosis)
4. `remediate` with a step-by-step fix plan (Phase: remediation)
5. `communicate` a stakeholder update (Phase: communication)

Each phase contributes a weighted portion of the total episode score.

---

## 🔭 Observation Space

```python
class IncidentObservation(Observation):
    task: str                         # "classify" | "diagnose" | "resolve"
    incident_id: str                  # e.g. "INC-2024-001"
    scenario_index: int               # which scenario is active
    title: str                        # one-line incident title
    description: str                  # detailed incident description
    alerts: List[Dict]                # list of alert dicts
    logs: List[str]                   # log lines revealed so far
    metrics: Dict[str, Any]           # metric snapshots revealed so far
    step: int                         # current step (1-indexed)
    max_steps: int                    # episode step budget
    phase: str                        # current phase
    available_actions: List[str]      # valid action_types at this step
    feedback: str                     # feedback from the last action
    score_so_far: float               # cumulative score [0.0, 1.0]
    done: bool                        # inherited — episode ended?
    reward: float                     # inherited — last step reward
```

---

## 🕹️ Action Space

```python
class IncidentAction(Action):
    action_type: str                  # REQUIRED — one of the types below

    # classify fields
    severity: Optional[str]           # "P0" | "P1" | "P2" | "P3"
    incident_type: Optional[str]      # "availability" | "performance" | "data_corruption"
                                      # | "security" | "configuration" | "resource_exhaustion"
    affected_service: Optional[str]   # e.g. "payment-service"

    # investigation fields
    query: Optional[str]              # service name or keyword for log/metric queries
    time_range_minutes: Optional[int]

    # diagnose fields
    root_cause: Optional[str]         # short slug, e.g. "connection_pool_exhaustion"
    affected_components: Optional[List[str]]
    evidence: Optional[List[str]]
    confidence: Optional[float]       # 0.0–1.0

    # remediate fields
    remediation_steps: Optional[List[str]]
    estimated_resolution_minutes: Optional[int]

    # communicate fields
    audience: Optional[str]           # "engineering" | "management" | "customers" | "all"
    message: Optional[str]
```

---

## 🏆 Reward Function

All rewards are in `[0.0, 1.0]` per episode.

### classify task (max 1.0)
| Component | Weight | Criteria |
|-----------|--------|----------|
| severity | 0.40 | Exact=1.0, ±1 level=0.6, ±2 levels=0.2 |
| incident_type | 0.30 | Substring match |
| affected_service | 0.30 | Substring match |

### diagnose task (max 1.0)
| Component | Weight | Criteria |
|-----------|--------|----------|
| root_cause | 0.40 | Substring match against ground truth slug |
| affected_components | 0.20 | Overlap with expected component list |
| evidence quality | 0.30 | Keyword coverage of expected evidence tokens |
| step efficiency | 0.10 | Full points for ≤1 investigation step; −0.05 per extra step |

### resolve task (max 1.0)
| Phase | Weight | Grader |
|-------|--------|--------|
| classify | 0.20 | Same as classify task |
| diagnose | 0.30 | Same as diagnose task |
| remediate | 0.30 | Keyword coverage of expected fix actions (min 2 steps) |
| communicate | 0.20 | Keyword coverage of expected message content + audience + length |

Investigation steps in resolve contribute 0 direct reward but unlock log/metric data.

---

## 📦 Setup

### Prerequisites
- Python 3.11+
- Docker
- `pip install openenv-core`

### Local server (without Docker)

```bash
cd openenv-ir
pip install -r server/requirements.txt
uvicorn server.app:app --host 0.0.0.0 --port 8000 --reload
```

### Docker

```bash
# Build from repo root
docker build -t incident-response-env:latest -f server/Dockerfile .

# Run
docker run -p 8000:8000 incident-response-env:latest

# Validate
openenv validate --url http://localhost:8000
```

---

## 🤖 Running the Inference Script

```bash
export HF_TOKEN="hf_..."
export API_BASE_URL="https://router.huggingface.co/v1"
export MODEL_NAME="Qwen/Qwen2.5-72B-Instruct"

# Point at a running server
export IR_ENV_URL="http://localhost:8000"

cd openenv-ir
python inference.py
```

Or using Docker:

```bash
export IMAGE_NAME="incident-response-env:latest"
# (leave IR_ENV_URL unset — inference.py starts Docker automatically)
python inference.py
```

---

## 📊 Baseline Scores

Measured with `Qwen/Qwen2.5-72B-Instruct` via HuggingFace router (expert-level scripted agent):

| Task | Difficulty | Score | Success |
|------|-----------|-------|---------|
| classify | 🟢 Easy | **1.000** | ✅ |
| diagnose | 🟡 Medium | **0.946** | ✅ |
| resolve | 🔴 Hard | **0.816** | ✅ |
| **mean** | — | **0.921** | — |

Bad/random agent scores approximately **0.10** on resolve, confirming the environment is non-trivial.

*Re-run `inference.py` against your own model to reproduce.*

---

## ✅ Pre-submission Checklist

```bash
# Validate local structure
openenv validate .

# Build Docker image
docker build -t incident-response-env:latest -f server/Dockerfile .

# Run and validate live server
docker run -p 8000:8000 incident-response-env:latest &
openenv validate --url http://localhost:8000

# Run the pre-submission validation script
./validate-submission.sh https://your-space.hf.space .
```

---

## 🗂️ Project Structure

```
openenv-ir/
├── openenv.yaml              ← OpenEnv spec metadata
├── models.py                 ← IncidentAction + IncidentObservation (shared)
├── client.py                 ← IncidentResponseEnv WebSocket client
├── __init__.py
├── inference.py              ← Baseline agent (classify + diagnose + resolve)
├── README.md
└── server/
    ├── Dockerfile            ← Container definition
    ├── requirements.txt
    ├── app.py                ← FastAPI app (create_app wrapper)
    ├── ir_environment.py     ← Core state machine
    ├── tasks.py              ← Scenario definitions + ground truth
    └── graders.py            ← Deterministic scoring functions
```

---

## 🔌 HuggingFace Space Deployment

1. Create a new HF Space with **Docker** SDK and the `openenv` tag.
2. Push this repo to the Space.
3. HF will build the Dockerfile and expose port 8000.
4. Point the validation script at `https://<your-username>-incident-response-env.hf.space`.

```bash
./validate-submission.sh https://<your-space-url>.hf.space .
```

---

## 📄 License

Released under the MIT License.
