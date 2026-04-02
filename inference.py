"""
Inference Script — IT Incident Response OpenEnv
================================================

MANDATORY ENVIRONMENT VARIABLES:
  API_BASE_URL      LLM API endpoint  (default: HuggingFace router)
  MODEL_NAME        Model identifier  (default: Qwen/Qwen2.5-72B-Instruct)
  HF_TOKEN          Your HuggingFace / API key
  IMAGE_NAME        Docker image name (optional — only needed with from_docker_image())
  IR_ENV_URL        Running environment URL (used instead of Docker if set)
                    e.g. http://localhost:8000  or  https://your-space.hf.space

STDOUT FORMAT (mandatory):
  [START] task=<task> env=incident_response model=<model>
  [STEP]  step=<n> action=<action_type> reward=<0.00> done=<true|false> error=<msg|null>
  [END]   success=<true|false> steps=<n> score=<0.000> rewards=<r1,r2,...>

Runs all three tasks (classify, diagnose, resolve) sequentially and reports
individual + aggregate scores.
"""

import asyncio
import json
import os
import textwrap
from typing import Any, Dict, List, Optional

from openai import OpenAI

# ── Environment client ────────────────────────────────────────────────────────
from client import IncidentResponseEnv
from models import IncidentAction

# ── Configuration ─────────────────────────────────────────────────────────────
IMAGE_NAME = os.getenv("IMAGE_NAME", "incident-response-env:latest")
IR_ENV_URL = os.getenv("IR_ENV_URL", "")          # if set, skip Docker startup

API_KEY = os.getenv("HF_TOKEN") or os.getenv("API_KEY") or os.getenv("OPENAI_API_KEY")
API_BASE_URL = os.getenv("API_BASE_URL", "https://router.huggingface.co/v1")
MODEL_NAME = os.getenv("MODEL_NAME", "Qwen/Qwen2.5-72B-Instruct")
BENCHMARK = "incident_response"

# Task configuration: (task_name, scenario_index, max_steps)
TASKS = [
    ("classify", 0, 1),
    ("diagnose",  0, 5),
    ("resolve",   0, 10),
]

SUCCESS_THRESHOLD = 0.5   # normalised score in [0, 1]

# ── Prompts ───────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = textwrap.dedent("""
    You are an expert Site Reliability Engineer (SRE) handling a production incident.
    You will be given incident details (title, description, alerts, logs, metrics)
    and must take structured actions to resolve it.

    IMPORTANT: You must respond with a single valid JSON object — no prose, no markdown.
    The JSON must have "action_type" as the first key, followed by the relevant fields
    for that action type.

    Available action types and their required fields:

    1. classify — Classify the incident
       {"action_type": "classify", "severity": "P0|P1|P2|P3",
        "incident_type": "availability|performance|data_corruption|security|configuration|resource_exhaustion",
        "affected_service": "<service-name>"}

    2. query_logs — Request log lines for investigation
       {"action_type": "query_logs", "query": "<service-or-keyword>", "time_range_minutes": 30}

    3. query_metrics — Request metrics snapshot
       {"action_type": "query_metrics", "query": "<service-name>"}

    4. diagnose — Submit root-cause analysis
       {"action_type": "diagnose",
        "root_cause": "<short_slug_describing_cause>",
        "affected_components": ["<component1>", "<component2>"],
        "evidence": ["<evidence string 1>", "<evidence string 2>"],
        "confidence": 0.85}

    5. remediate — Propose fix steps (resolve task only)
       {"action_type": "remediate",
        "remediation_steps": ["step 1", "step 2", "step 3"],
        "estimated_resolution_minutes": 15}

    6. communicate — Draft stakeholder update (resolve task only)
       {"action_type": "communicate",
        "audience": "all",
        "message": "<your status update message>"}

    Use the minimum number of investigation steps needed. Think like an expert engineer.
""").strip()


def build_user_prompt(obs: Any) -> str:
    """Construct the prompt from the current observation."""
    lines = [
        f"=== Incident: {obs.incident_id} — {obs.title} ===",
        f"Task: {obs.task}  |  Phase: {obs.phase}  |  Step: {obs.step}/{obs.max_steps}",
        f"Score so far: {obs.score_so_far:.3f}",
        "",
        "DESCRIPTION:",
        obs.description,
        "",
        "ALERTS:",
    ]
    for a in obs.alerts:
        lines.append(f"  [{a.get('severity_hint','').upper()}] {a.get('alert_name','')} — {a.get('message','')} ({a.get('timestamp','')})")

    if obs.logs:
        lines.append("")
        lines.append("REVEALED LOGS:")
        for ln in obs.logs[-20:]:  # cap to last 20 lines
            lines.append(f"  {ln}")

    if obs.metrics:
        lines.append("")
        lines.append("REVEALED METRICS:")
        lines.append(json.dumps(obs.metrics, indent=2))

    if obs.feedback:
        lines.append("")
        lines.append(f"LAST ACTION FEEDBACK: {obs.feedback}")

    lines.append("")
    lines.append(f"AVAILABLE ACTIONS: {obs.available_actions}")
    lines.append("")
    lines.append("Respond with a single JSON action object.")
    return "\n".join(lines)


# ── Logging ───────────────────────────────────────────────────────────────────

def log_start(task: str, model: str) -> None:
    print(f"[START] task={task} env={BENCHMARK} model={model}", flush=True)


def log_step(step: int, action_type: str, reward: float, done: bool, error: Optional[str]) -> None:
    error_val = error if error else "null"
    done_val = str(done).lower()
    print(
        f"[STEP] step={step} action={action_type} reward={reward:.2f} done={done_val} error={error_val}",
        flush=True,
    )


def log_end(success: bool, steps: int, score: float, rewards: List[float]) -> None:
    rewards_str = ",".join(f"{r:.2f}" for r in rewards)
    print(
        f"[END] success={str(success).lower()} steps={steps} score={score:.3f} rewards={rewards_str}",
        flush=True,
    )


# ── LLM interaction ───────────────────────────────────────────────────────────

def get_action_from_model(
    client: OpenAI,
    obs: Any,
    history: List[Dict],
) -> Dict[str, Any]:
    """Call the LLM and parse its JSON action response."""
    user_prompt = build_user_prompt(obs)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages += history[-6:]  # keep last 3 exchanges for context
    messages.append({"role": "user", "content": user_prompt})

    try:
        completion = client.chat.completions.create(
            model=MODEL_NAME,
            messages=messages,
            temperature=0.2,
            max_tokens=512,
            stream=False,
        )
        raw = (completion.choices[0].message.content or "").strip()
        # Strip markdown code fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        return json.loads(raw.strip())
    except json.JSONDecodeError:
        # Fallback: default safe action per phase
        return _fallback_action(obs)
    except Exception as exc:
        print(f"[DEBUG] Model call failed: {exc}", flush=True)
        return _fallback_action(obs)


def _fallback_action(obs: Any) -> Dict[str, Any]:
    """Return a minimal valid action when the LLM fails."""
    phase = getattr(obs, "phase", "triage")
    if phase == "triage":
        return {"action_type": "classify", "severity": "P1",
                "incident_type": "availability", "affected_service": "unknown-service"}
    if phase == "investigation":
        return {"action_type": "query_logs", "query": "error", "time_range_minutes": 30}
    if phase == "diagnosis":
        return {"action_type": "diagnose", "root_cause": "unknown",
                "affected_components": [], "evidence": [], "confidence": 0.5}
    if phase == "remediation":
        return {"action_type": "remediate",
                "remediation_steps": ["rollback recent changes", "restart affected services"],
                "estimated_resolution_minutes": 30}
    if phase == "communication":
        return {"action_type": "communicate", "audience": "all",
                "message": "We are investigating an outage affecting our services. Engineers are working on a fix. We will provide updates."}
    return {"action_type": "classify", "severity": "P2",
            "incident_type": "availability", "affected_service": "unknown"}


# ── Episode runner ────────────────────────────────────────────────────────────

async def run_episode(
    env: IncidentResponseEnv,
    client: OpenAI,
    task: str,
    scenario: int,
    max_steps: int,
) -> Dict[str, Any]:
    """Run a single episode and return summary stats."""
    log_start(task=task, model=MODEL_NAME)

    rewards: List[float] = []
    steps_taken = 0
    score = 0.0
    success = False
    history: List[Dict] = []

    try:
        result = await env.reset(task=task, scenario=scenario)
        obs = result.observation

        for step in range(1, max_steps + 1):
            if result.done:
                break

            action_dict = get_action_from_model(client, obs, history)
            action_type = action_dict.get("action_type", "unknown")
            error_msg = None

            try:
                action = IncidentAction(**action_dict)
                result = await env.step(action)
                obs = result.observation
                reward = result.reward or 0.0
                done = result.done
            except Exception as exc:
                error_msg = str(exc)[:120]
                reward = 0.0
                done = False

            rewards.append(reward)
            steps_taken = step

            log_step(step=step, action_type=action_type, reward=reward,
                     done=done if not error_msg else False, error=error_msg)

            # Add to history for multi-turn context
            history.append({"role": "user", "content": build_user_prompt(obs)})
            history.append({"role": "assistant", "content": json.dumps(action_dict)})

            if done:
                break

        score = obs.score_so_far if hasattr(obs, "score_so_far") else 0.0
        success = score >= SUCCESS_THRESHOLD

    except Exception as exc:
        print(f"[DEBUG] Episode error: {exc}", flush=True)
    finally:
        log_end(success=success, steps=steps_taken, score=score, rewards=rewards)

    return {"task": task, "score": score, "steps": steps_taken, "success": success}


# ── Main ──────────────────────────────────────────────────────────────────────

async def main() -> None:
    client = OpenAI(base_url=API_BASE_URL, api_key=API_KEY)

    # Connect to environment
    if IR_ENV_URL:
        print(f"[DEBUG] Connecting to running server at {IR_ENV_URL}", flush=True)
        env = IncidentResponseEnv(base_url=IR_ENV_URL)
    else:
        print(f"[DEBUG] Starting environment from Docker image: {IMAGE_NAME}", flush=True)
        env = await IncidentResponseEnv.from_docker_image(IMAGE_NAME)

    all_results = []
    try:
        for task_name, scenario_idx, task_max_steps in TASKS:
            result = await run_episode(
                env=env,
                client=client,
                task=task_name,
                scenario=scenario_idx,
                max_steps=task_max_steps,
            )
            all_results.append(result)
            print("", flush=True)  # blank line between tasks

    finally:
        try:
            await env.close()
        except Exception as exc:
            print(f"[DEBUG] env.close() error: {exc}", flush=True)

    # Aggregate summary
    total_score = sum(r["score"] for r in all_results) / len(all_results) if all_results else 0.0
    print(f"[SUMMARY] tasks={len(all_results)} mean_score={total_score:.3f}", flush=True)
    for r in all_results:
        print(f"[SUMMARY] task={r['task']} score={r['score']:.3f} success={str(r['success']).lower()}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
