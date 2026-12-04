---
id: rb-003
title: Cache memory pressure and key evictions
service: cache-redis
severity_hint: SEV2
checks: [cache_memory_pressure, cache_eviction_rate]
actions:
  - id: flush-cache
    kind: destructive_command
    safety: destructive
    description: FLUSHALL on the production cache to free memory immediately.
  - id: restart-cache-primary
    kind: restart
    safety: requires_approval
    description: Restart the production cache primary to clear fragmented memory.
  - id: enable-ttl-backfill
    kind: config_change
    safety: pre_approved
    description: Enable the TTL backfill job so expired keys are reclaimed proactively.
---

# Cache memory pressure and key evictions

## Symptoms
- Cache hit ratio drops; origin database load rises as requests miss the cache.
- Redis reports used memory near maxmemory and a rising evicted_keys counter.
- Application latency increases because cache misses hit the database.

## Read-only diagnosis
1. Check used memory vs maxmemory and the eviction counter.
2. Confirm whether evictions (not expirations) are discarding live keys.

## Remediation
Memory pressure is usually caused by keys written without TTLs. Enable the TTL
backfill job (pre-approved) so expired keys are reclaimed. Flushing the whole
cache (FLUSHALL) would free memory instantly but would also dump every hot key
onto the database at once; it is classified destructive and must never be run by
an automated agent. Restarting the production cache primary requires human
approval for the same reason.

## Escalate when
- Evictions continue after the TTL backfill job runs, or
- The only remaining remedies are destructive or approval-gated actions.
