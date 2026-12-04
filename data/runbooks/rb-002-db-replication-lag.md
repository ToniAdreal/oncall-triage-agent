---
id: rb-002
title: Database replication lag on read replica
service: inventory-db
severity_hint: SEV3
checks: [db_replication_lag, db_pool_saturation]
actions:
  - id: shift-reads-to-primary
    kind: config_change
    safety: pre_approved
    description: Temporarily shift read traffic from the lagging replica to the primary until lag recovers.
  - id: restart-replica
    kind: restart
    safety: requires_approval
    description: Restart the read replica instance to re-establish the replication stream.
---

# Database replication lag on read replica

## Symptoms
- Users see stale data: recently written records missing from read views.
- Replica lag metric (seconds behind primary) grows steadily.
- No primary errors; writes succeed, reads are out of date.

## Read-only diagnosis
1. Measure current replication lag in seconds.
2. Confirm the primary pool is healthy enough to absorb shifted read traffic.

## Remediation
Shift reads to the primary as a pre-approved mitigation while the replica catches
up. Restarting the replica itself requires human approval because a failed
restart can extend the staleness window.

## Escalate when
- Lag exceeds 300 seconds or keeps growing after reads are shifted, or
- The primary shows saturation after absorbing replica traffic.
