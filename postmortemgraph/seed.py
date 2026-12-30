"""Three realistic SRE incident transcripts for demo and testing."""

from __future__ import annotations

from postmortemgraph.models import SeedIncident

SEED_INCIDENTS: tuple[SeedIncident, ...] = (
    SeedIncident(
        slug="postgres-pool-exhaustion",
        title="Checkout 504 Cascade After Connection Pool Exhaustion",
        severity="SEV1",
        service_name="checkout-api",
        incident_date="2026-12-28",
        default_timezone="UTC",
        description="Mixed EET/UTC deploy and Slack transcript with 4m detection, 21m rollback (28m alert mitigation), 38m recovery, one speculative guess, and one blame phrase.",
        raw_transcript="\n".join(
            [
                "[14:02 EET] deploy-bot: Deployed checkout-api v2.18.4 with DB_POOL_MAX raised from 20 to 60 per pod (12 pods)",
                "[14:06 EET] alertmanager: FIRING CheckoutP95LatencyHigh p95=5400ms error_rate=34% returning HTTP 504",
                "2026-12-28T12:08:00Z postgres-monitor: ERROR remaining connection slots are reserved for non-replication superuser connections (720/720)",
                "[12:11 UTC] @maya: checkout-api pods are timing out waiting for Postgres connections; orders queue backed up",
                "[14:15 EET] @david: Alex forgot to verify the cluster max_connections budget before merging the pool bump PR",
                "2026-12-28T12:18:00Z @maya: Maybe the billing batch job also ran longer than usual and added pressure",
                "[12:27 UTC] deploy-bot: Rolled back checkout-api to v2.18.3 (DB_POOL_MAX=20); active Postgres connections dropping from 720 to 198",
                "[12:34 UTC] alertmanager: MITIGATED CheckoutP95LatencyHigh error_rate dropped below 1.5% and p95=380ms",
                "2026-12-28T12:40:00Z @maya: RESOLVED checkout-api 504 rate at 0.0%, backlog drained, all SLO burn alerts cleared",
                "ACTION: improve monitoring",
                "ACTION: Add CI migration and Helm config guard checking sum(replicas * DB_POOL_MAX) against Postgres max_connections",
            ]
        ),
    ),
    SeedIncident(
        slug="webhook-retry-storm",
        title="Webhook Retry Storm Exhausts Payment Worker Queue",
        severity="SEV2",
        service_name="webhooks-worker",
        incident_date="2026-12-21",
        default_timezone="UTC",
        description="Mixed CET/UTC transcript showing exponential retry amplification without jitter after a partner gateway timeout spike.",
        raw_transcript="\n".join(
            [
                "[10:10 CET] partner-gateway: Upstream payment callback endpoint returned HTTP 502 timeouts (>10s)",
                "[09:17 UTC] alertmanager: FIRING WebhookQueueDepthHigh queued_jobs=48200 lag=9m",
                "2026-12-21T09:22:00Z worker-log: ERROR retry loop dispatched 14500 concurrent requests with fixed 5s backoff",
                "[09:28 UTC] @sara: Looks like a careless engineer disabled the circuit breaker during last week's load test",
                "[09:34 UTC] @omar: Probably the partner rate limiter started rejecting all bursts from our egress IP",
                "[09:41 UTC] @sara: Enabled temporary rate cap (50 req/s) and switched retry queue to jittered exponential backoff",
                "[09:49 UTC] alertmanager: MITIGATED WebhookQueueDepthHigh outbound 502s dropping and workers draining backlog",
                "2026-12-21T10:04:00Z @omar: RESOLVED queue depth back to 120 jobs, webhook delivery latency p95=420ms",
                "ACTION: Enforce jittered exponential backoff and dead-letter queue thresholds in webhooks-worker config",
            ]
        ),
    ),
    SeedIncident(
        slug="bad-feature-flag-rollout",
        title="Bad Feature Flag Rollout Breaks Search Autocomplete",
        severity="SEV2",
        service_name="search-gateway",
        incident_date="2026-12-15",
        default_timezone="UTC",
        description="Mixed EST/UTC transcript covering a global flag flip that bypassed canary percentage guards and triggered empty query panics.",
        raw_transcript="\n".join(
            [
                "[09:30 EST] flags-bot: Enabled search_fuzzy_v2 globally (100% traffic) without canary stage",
                "2026-12-15T14:35:00Z alertmanager: FIRING SearchAutocomplete500Rate error_rate=18.4%",
                "[14:39 UTC] search-log: ERROR TypeError cannot read property length of null on empty autocomplete query",
                "[14:44 UTC] @nina: This was a human mistake flipping the production flag to 100% instead of internal users",
                "[14:48 UTC] @liam: Seems the schema validator was skipped during the morning hotfix deploy",
                "[14:52 UTC] flags-bot: Reverted search_fuzzy_v2 to 0% for all tenants",
                "[14:59 UTC] alertmanager: RESOLVED SearchAutocomplete500Rate returned to 0.1% across all regions",
                "ACTION: add alerts",
                "ACTION: Require canary progression (1% -> 10% -> 50% -> 100%) and two-person approval for global feature flags",
            ]
        ),
    ),
)


def list_seeds() -> list[SeedIncident]:
    return list(SEED_INCIDENTS)
