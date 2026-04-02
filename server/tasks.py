"""
Incident scenarios for all three tasks.

Each scenario bundles:
  - The initial observable state (alerts, description)
  - Hidden ground-truth data used by graders
  - Queryable log/metric data revealed by investigation actions

Task difficulty:
  classify  → Easy   (single action, classify the incident)
  diagnose  → Medium (up to 5 steps: query + diagnose)
  resolve   → Hard   (up to 10 steps: full pipeline)
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Scenario:
    incident_id: str
    title: str
    description: str
    alerts: List[Dict[str, Any]]

    # Ground-truth answers (used only by graders)
    ground_truth: Dict[str, Any]

    # Queryable data pools (revealed on matching query_logs / query_metrics)
    log_pool: Dict[str, List[str]]    # keyword → list of log lines
    metric_pool: Dict[str, Dict]      # service/keyword → metric snapshot

    max_steps: int
    task: str


# ============================================================
# TASK 1 — classify (Easy)  max_steps=1
# ============================================================

CLASSIFY_SCENARIOS: List[Scenario] = [
    Scenario(
        incident_id="INC-2024-001",
        task="classify",
        max_steps=1,
        title="Payment Service — High Error Rate",
        description=(
            "Automated monitoring detected a spike in errors from the payment-service "
            "cluster. Multiple downstream customer-facing APIs are returning 503s. "
            "Approximately 42 % of checkout attempts are failing. "
            "Incident started roughly 8 minutes ago."
        ),
        alerts=[
            {
                "alert_name": "PaymentServiceErrorRate",
                "service": "payment-service",
                "severity_hint": "critical",
                "message": "Error rate 42 % (threshold 5 %)",
                "timestamp": "2024-03-12T09:14:00Z",
            },
            {
                "alert_name": "CheckoutLatencyP99",
                "service": "checkout-api",
                "severity_hint": "warning",
                "message": "P99 latency 9.4 s (threshold 2 s)",
                "timestamp": "2024-03-12T09:14:15Z",
            },
            {
                "alert_name": "CustomerFacingHTTP503",
                "service": "api-gateway",
                "severity_hint": "critical",
                "message": "503 rate: 38 % of requests",
                "timestamp": "2024-03-12T09:14:30Z",
            },
        ],
        ground_truth={
            "severity": "P1",
            "incident_type": "availability",
            "affected_service": "payment-service",
        },
        log_pool={},
        metric_pool={},
    ),
    Scenario(
        incident_id="INC-2024-002",
        task="classify",
        max_steps=1,
        title="Recommendation Engine — Degraded Latency",
        description=(
            "The recommendation-service is responding slowly. "
            "Product pages still load but personalisation data is delayed by 6–12 s. "
            "Revenue impact is estimated at 8 % reduction in add-to-cart rate. "
            "No complete outage."
        ),
        alerts=[
            {
                "alert_name": "RecommendationLatencyP95",
                "service": "recommendation-service",
                "severity_hint": "warning",
                "message": "P95 latency 11.2 s (threshold 1.5 s)",
                "timestamp": "2024-03-13T15:02:00Z",
            },
            {
                "alert_name": "RecommendationCacheHitRate",
                "service": "recommendation-service",
                "severity_hint": "info",
                "message": "Cache hit rate dropped to 12 % (baseline 85 %)",
                "timestamp": "2024-03-13T15:02:30Z",
            },
        ],
        ground_truth={
            "severity": "P2",
            "incident_type": "performance",
            "affected_service": "recommendation-service",
        },
        log_pool={},
        metric_pool={},
    ),
    Scenario(
        incident_id="INC-2024-003",
        task="classify",
        max_steps=1,
        title="Auth Service — Complete Outage",
        description=(
            "The auth-service is completely down. No users can log in. "
            "All services requiring authentication are impacted. "
            "Health checks returning connection refused. "
            "This affects 100 % of active sessions."
        ),
        alerts=[
            {
                "alert_name": "AuthServiceDown",
                "service": "auth-service",
                "severity_hint": "critical",
                "message": "All health checks failing — connection refused",
                "timestamp": "2024-03-14T03:45:00Z",
            },
            {
                "alert_name": "LoginSuccessRate",
                "service": "auth-service",
                "severity_hint": "critical",
                "message": "Login success rate: 0 % (down from 99.5 %)",
                "timestamp": "2024-03-14T03:45:10Z",
            },
            {
                "alert_name": "UserServiceCascadeFailure",
                "service": "user-service",
                "severity_hint": "critical",
                "message": "Dependency auth-service unreachable — cascade failure imminent",
                "timestamp": "2024-03-14T03:45:20Z",
            },
        ],
        ground_truth={
            "severity": "P0",
            "incident_type": "availability",
            "affected_service": "auth-service",
        },
        log_pool={},
        metric_pool={},
    ),
]


# ============================================================
# TASK 2 — diagnose (Medium)  max_steps=5
# ============================================================

DIAGNOSE_SCENARIOS: List[Scenario] = [
    Scenario(
        incident_id="INC-2024-010",
        task="diagnose",
        max_steps=5,
        title="Database Cluster — Connection Pool Exhausted",
        description=(
            "The postgres-primary cluster is showing very high connection counts. "
            "Application pods report 'too many connections' errors. "
            "Query response times have spiked from <50 ms to >30 s. "
            "Service started degrading ~20 minutes ago; a recent deploy of order-service "
            "was completed 25 minutes ago."
        ),
        alerts=[
            {
                "alert_name": "PostgresConnectionCount",
                "service": "postgres-primary",
                "severity_hint": "critical",
                "message": "Active connections: 498/500 (99.6 % of max_connections)",
                "timestamp": "2024-03-15T11:20:00Z",
            },
            {
                "alert_name": "OrderServiceDBErrors",
                "service": "order-service",
                "severity_hint": "critical",
                "message": "DB error rate 67 % — 'FATAL: too many connections'",
                "timestamp": "2024-03-15T11:20:15Z",
            },
            {
                "alert_name": "QueryLatencySpike",
                "service": "postgres-primary",
                "severity_hint": "warning",
                "message": "P99 query latency 32 s (baseline 48 ms)",
                "timestamp": "2024-03-15T11:20:30Z",
            },
        ],
        ground_truth={
            "root_cause": "connection_pool_exhaustion",
            "affected_components": ["postgres-primary", "order-service"],
            "evidence_keywords": [
                "too many connections",
                "connection pool",
                "max_connections",
                "order-service deploy",
                "pgbouncer",
                "connection leak",
            ],
        },
        log_pool={
            "order-service": [
                "[2024-03-15T11:19:45Z] ERROR order-service: FATAL: too many connections to PostgreSQL",
                "[2024-03-15T11:19:46Z] ERROR order-service: connection pool exhausted (pool_size=50, overflow=10)",
                "[2024-03-15T11:19:47Z] WARN  order-service: DB connection wait time 28 s (threshold 1 s)",
                "[2024-03-15T11:18:22Z] INFO  order-service: deploy v2.4.1 complete — pool_size config unchanged",
                "[2024-03-15T11:18:00Z] INFO  order-service: connection pool initialized pool_size=50 (was 20)",
                "[2024-03-15T11:17:58Z] WARN  order-service: connection pool config override found in env — pool_size=50",
            ],
            "postgres": [
                "[2024-03-15T11:19:50Z] LOG postgres: connection count reached 495",
                "[2024-03-15T11:19:55Z] LOG postgres: rejecting new connections — max_connections=500 reached",
                "[2024-03-15T11:20:00Z] ERROR postgres: FATAL role 'app_user' connection limit exceeded",
                "[2024-03-15T11:15:00Z] LOG postgres: connection count was 110 (normal baseline)",
            ],
            "pgbouncer": [
                "[2024-03-15T11:19:52Z] WARN  pgbouncer: pool full — client waiting queue len=84",
                "[2024-03-15T11:20:01Z] ERROR pgbouncer: client wait timeout after 30 s",
            ],
            "deploy": [
                "[2024-03-15T11:18:20Z] INFO  ci/cd: order-service v2.4.1 deployed to production",
                "[2024-03-15T11:18:21Z] INFO  ci/cd: env var DB_POOL_SIZE overridden to 50 (was 20) in this release",
            ],
        },
        metric_pool={
            "postgres-primary": {
                "active_connections": 498,
                "max_connections": 500,
                "idle_connections": 2,
                "waiting_clients_pgbouncer": 84,
                "query_latency_p99_ms": 32000,
                "query_latency_p50_ms": 4200,
            },
            "order-service": {
                "error_rate_pct": 67.2,
                "db_connection_errors_per_min": 412,
                "deploy_time": "2024-03-15T11:18:20Z",
                "pod_count": 12,
            },
        },
    ),
    Scenario(
        incident_id="INC-2024-011",
        task="diagnose",
        max_steps=5,
        title="Object Storage — Runaway Bucket Filling",
        description=(
            "The primary S3-compatible object storage bucket is filling rapidly. "
            "At current rate, it will reach the 10 TB quota in ~2 hours. "
            "Write operations are still succeeding but read latency is increasing. "
            "A new analytics pipeline was deployed yesterday."
        ),
        alerts=[
            {
                "alert_name": "StorageBucketCapacity",
                "service": "object-storage",
                "severity_hint": "critical",
                "message": "Bucket usage: 9.2 TB / 10 TB (92 %)",
                "timestamp": "2024-03-16T08:05:00Z",
            },
            {
                "alert_name": "StorageWriteRate",
                "service": "object-storage",
                "severity_hint": "warning",
                "message": "Write rate: 85 GB/hour (baseline 2 GB/hour)",
                "timestamp": "2024-03-16T08:05:15Z",
            },
        ],
        ground_truth={
            "root_cause": "missing_retention_policy_on_analytics_pipeline",
            "affected_components": ["object-storage", "analytics-pipeline"],
            "evidence_keywords": [
                "analytics-pipeline",
                "no lifecycle",
                "retention",
                "write rate",
                "raw export",
                "no expiry",
                "duplicate",
            ],
        },
        log_pool={
            "analytics-pipeline": [
                "[2024-03-16T07:00:00Z] INFO  analytics-pipeline: full raw event export started — writing to s3://data-lake/raw/",
                "[2024-03-16T07:00:01Z] INFO  analytics-pipeline: no lifecycle/retention policy configured for s3://data-lake/raw/",
                "[2024-03-16T07:00:05Z] WARN  analytics-pipeline: estimated export size 850 GB — proceeding",
                "[2024-03-16T07:30:00Z] INFO  analytics-pipeline: hourly re-export triggered (deduplicate=false)",
            ],
            "object-storage": [
                "[2024-03-16T08:00:00Z] INFO  object-storage: bucket data-lake total size crossed 9 TB",
                "[2024-03-16T08:00:05Z] WARN  object-storage: no lifecycle rules set for prefix raw/",
                "[2024-03-16T08:04:50Z] INFO  object-storage: write throughput 85 GB/h sustained for 60 min",
            ],
        },
        metric_pool={
            "object-storage": {
                "used_tb": 9.2,
                "quota_tb": 10.0,
                "write_rate_gb_per_hour": 85,
                "baseline_write_rate_gb_per_hour": 2,
                "read_latency_p99_ms": 380,
            },
            "analytics-pipeline": {
                "files_written_last_hour": 9400,
                "bytes_written_last_hour_gb": 85,
                "lifecycle_policy": "none",
                "deploy_time": "2024-03-15T14:00:00Z",
            },
        },
    ),
]


# ============================================================
# TASK 3 — resolve (Hard)  max_steps=10
# ============================================================

RESOLVE_SCENARIOS: List[Scenario] = [
    Scenario(
        incident_id="INC-2024-020",
        task="resolve",
        max_steps=10,
        title="Checkout Service — Full Production Outage",
        description=(
            "Complete outage of the checkout-service. All purchases are failing. "
            "Revenue impact is total — approximately $12 k/min. "
            "Incident started 4 minutes ago after a routine config push. "
            "The on-call engineer has just been paged."
        ),
        alerts=[
            {
                "alert_name": "CheckoutServiceDown",
                "service": "checkout-service",
                "severity_hint": "critical",
                "message": "All instances health-check failing — 0/8 pods healthy",
                "timestamp": "2024-03-17T20:01:00Z",
            },
            {
                "alert_name": "CheckoutErrorRate",
                "service": "checkout-service",
                "severity_hint": "critical",
                "message": "Error rate 100 % (HTTP 500 on all requests)",
                "timestamp": "2024-03-17T20:01:10Z",
            },
            {
                "alert_name": "ConfigMapPushDetected",
                "service": "k8s-events",
                "severity_hint": "info",
                "message": "ConfigMap 'checkout-config' updated 5 min ago by ci-bot",
                "timestamp": "2024-03-17T20:00:50Z",
            },
        ],
        ground_truth={
            # Phase: classify
            "severity": "P0",
            "incident_type": "availability",
            "affected_service": "checkout-service",
            # Phase: diagnose
            "root_cause": "bad_config_push",
            "affected_components": ["checkout-service", "checkout-config"],
            "evidence_keywords": [
                "configmap",
                "config push",
                "bad config",
                "DATABASE_URL",
                "missing env",
                "rollback",
                "ci-bot",
                "KeyError",
            ],
            # Phase: remediate
            "remediation_keywords": [
                "rollback",
                "revert",
                "previous configmap",
                "kubectl rollout",
                "restart pods",
                "redeploy",
            ],
            # Phase: communicate
            "communication_keywords": [
                "outage",
                "checkout",
                "investigating",
                "revenue",
                "engineers",
                "update",
                "resolved",
                "ETA",
                "apology",
                "affected",
            ],
        },
        log_pool={
            "checkout-service": [
                "[2024-03-17T20:01:05Z] FATAL checkout-service: KeyError: 'DATABASE_URL' — env var missing from config",
                "[2024-03-17T20:01:05Z] ERROR checkout-service: application startup failed — exiting",
                "[2024-03-17T20:01:10Z] INFO  k8s: pod checkout-service-7d9f9b-xkp2l CrashLoopBackOff (restarts: 3)",
                "[2024-03-17T20:01:10Z] INFO  k8s: pod checkout-service-7d9f9b-mnt5r CrashLoopBackOff (restarts: 3)",
                "[2024-03-17T20:00:52Z] INFO  k8s: configmap/checkout-config updated — rolling restart triggered",
            ],
            "configmap": [
                "[2024-03-17T19:59:55Z] INFO  k8s: configmap checkout-config patched by ci-bot",
                "[2024-03-17T19:59:55Z] WARN  k8s: diff shows DATABASE_URL key removed from configmap",
                "[2024-03-17T19:59:56Z] INFO  k8s: previous configmap revision: checkout-config@v14",
            ],
            "deploy": [
                "[2024-03-17T19:59:50Z] INFO  ci/cd: config-only push to checkout-config triggered by PR #4421",
                "[2024-03-17T19:59:54Z] INFO  ci/cd: pr #4421 merged — author: dev-alice",
                "[2024-03-17T19:59:55Z] INFO  ci/cd: ci-bot applying configmap patch to production",
            ],
        },
        metric_pool={
            "checkout-service": {
                "healthy_pods": 0,
                "total_pods": 8,
                "crash_loop_restarts": 24,
                "error_rate_pct": 100.0,
                "revenue_impact_per_min_usd": 12000,
            },
        },
    ),
    Scenario(
        incident_id="INC-2024-021",
        task="resolve",
        max_steps=10,
        title="Data Pipeline — Silent Data Corruption",
        description=(
            "The nightly ETL pipeline completed successfully but downstream "
            "dashboards are showing incorrect revenue figures — numbers are off by "
            "roughly 35 %. The pipeline has been running for 6 months without issue. "
            "A new currency-conversion library was merged last Friday."
        ),
        alerts=[
            {
                "alert_name": "RevenueAnomalyDetected",
                "service": "analytics-dashboard",
                "severity_hint": "warning",
                "message": "Revenue metric deviates > 30 % from 7-day moving average",
                "timestamp": "2024-03-18T06:15:00Z",
            },
            {
                "alert_name": "ETLJobSucceeded",
                "service": "etl-pipeline",
                "severity_hint": "info",
                "message": "Nightly ETL completed with exit code 0 — no errors logged",
                "timestamp": "2024-03-18T05:45:00Z",
            },
        ],
        ground_truth={
            "severity": "P1",
            "incident_type": "data_corruption",
            "affected_service": "etl-pipeline",
            "root_cause": "currency_conversion_double_applied",
            "affected_components": ["etl-pipeline", "currency-converter", "analytics-dashboard"],
            "evidence_keywords": [
                "currency",
                "conversion",
                "double",
                "exchange rate",
                "USD",
                "multiplied twice",
                "library",
                "new version",
            ],
            "remediation_keywords": [
                "revert",
                "rollback library",
                "reprocess",
                "backfill",
                "fix conversion",
                "re-run pipeline",
            ],
            "communication_keywords": [
                "data",
                "incorrect",
                "revenue",
                "investigating",
                "pipeline",
                "fix",
                "reprocess",
            ],
        },
        log_pool={
            "etl-pipeline": [
                "[2024-03-18T05:30:00Z] INFO  etl: processing 842,000 transactions",
                "[2024-03-18T05:30:05Z] INFO  etl: applying currency conversion via currency-converter v2.1.0",
                "[2024-03-18T05:30:06Z] DEBUG etl: transaction TXN-99182 original_amount=100 USD converted=135 EUR then reconverted to USD=182.25 (double conversion applied)",
                "[2024-03-18T05:44:55Z] INFO  etl: pipeline completed — 842,000 rows written to warehouse",
            ],
            "currency-converter": [
                "[2024-03-18T05:30:05Z] INFO  currency-converter v2.1.0: convert() now returns amount in base_currency — caller must not reconvert",
                "[2024-03-18T05:30:05Z] WARN  currency-converter v2.1.0: breaking change from v2.0.x — see CHANGELOG",
            ],
        },
        metric_pool={
            "etl-pipeline": {
                "rows_processed": 842000,
                "exit_code": 0,
                "revenue_total_pipeline_usd": 1_842_000,
                "revenue_total_expected_usd": 1_364_000,
                "deviation_pct": 35.0,
                "currency_converter_version": "2.1.0",
                "previous_version": "2.0.3",
            },
        },
    ),
]


# ---------------------------------------------------------------------------
# Registry helper
# ---------------------------------------------------------------------------

TASK_SCENARIOS = {
    "classify": CLASSIFY_SCENARIOS,
    "diagnose": DIAGNOSE_SCENARIOS,
    "resolve": RESOLVE_SCENARIOS,
}


def get_scenario(task: str, index: int = 0) -> Scenario:
    """Return scenario at *index* for the given task. Wraps with modulo."""
    pool = TASK_SCENARIOS[task]
    return pool[index % len(pool)]
