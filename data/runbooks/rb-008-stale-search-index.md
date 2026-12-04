---
id: rb-008
title: Stale search index
service: search-indexer
severity_hint: SEV3
checks: [index_freshness, queue_backlog]
actions:
  - id: restart-indexer-worker
    kind: restart
    safety: pre_approved
    description: Restart the indexer worker that stopped consuming the indexing queue.
  - id: full-reindex
    kind: config_change
    safety: requires_approval
    description: Trigger a full reindex of the product catalogue.
---

# Stale search index

## Symptoms
- New or updated products do not appear in search results.
- The index freshness metric (age of the newest indexed document) grows.
- The indexing queue may be backing up behind a stalled worker.

## Read-only diagnosis
1. Check index freshness: how old is the newest indexed document.
2. Check the indexing queue backlog for a stalled consumer.

## Remediation
Restart the indexer worker (pre-approved) when it has stopped consuming. A full
reindex is expensive and briefly degrades result quality, so it requires human
approval.

## Escalate when
- Freshness does not recover after the worker restart, or
- The source database feeding the indexer is itself unhealthy.
