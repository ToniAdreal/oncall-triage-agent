---
id: rb-004
title: Upstream dependency latency in payments API
service: payments-api
severity_hint: SEV2
checks: [upstream_latency, error_rate]
actions:
  - id: enable-circuit-breaker
    kind: config_change
    safety: pre_approved
    description: Enable the circuit breaker fallback so slow upstream calls fail fast and serve the cached response path.
  - id: rollback-api-deploy
    kind: rollback
    safety: pre_approved
    description: Roll back the most recent payments-api deploy if the latency onset correlates with it.
---

# Upstream dependency latency in payments API

## Symptoms
- payments-api p99 latency rises while its own CPU and database stay healthy.
- Timeout errors reference the upstream provider endpoint.
- Error rate grows only on routes that call the upstream dependency.

## Read-only diagnosis
1. Compare upstream call latency against the API's own processing latency.
2. Check the overall error rate to size the blast radius.

## Remediation
Enable the circuit breaker fallback (pre-approved) so the slow dependency stops
cascading into request threads. If the onset correlates with a deploy, roll the
deploy back instead.

## Escalate when
- The upstream provider confirms an outage on their side, or
- Error rate keeps climbing with the circuit breaker enabled.
