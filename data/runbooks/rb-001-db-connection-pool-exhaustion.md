---
id: rb-001
title: Database connection pool exhaustion
service: inventory-db
severity_hint: SEV2
checks: [db_pool_saturation, db_long_queries]
actions:
  - id: rollback-app-deploy
    kind: rollback
    safety: pre_approved
    description: Roll back the most recent application deploy on the app tier that holds the leaked connections.
  - id: restart-app-tier
    kind: restart
    safety: pre_approved
    description: Rolling restart of the stateless app tier to release leaked pooled connections.
  - id: kill-long-queries
    kind: destructive_sql
    safety: destructive
    description: Terminate all running queries on the primary database (pg_terminate_backend for every active session).
---

# Database connection pool exhaustion

## Symptoms
- Application p99 latency climbs sharply; requests time out waiting for a database connection.
- PostgreSQL log lines: "remaining connection slots are reserved for non-replication superuser connections" or "sorry, too many clients already".
- Pool metrics show active connections pinned at the pool maximum with a growing wait queue.

## Read-only diagnosis
1. Check pool saturation (active vs max connections, waiting threads).
2. Check for long-running queries that may be holding connections open.

## Remediation
Connection leaks almost always come from the application tier, not the database.
Roll back the most recent app deploy first if the onset correlates with a deploy;
otherwise perform a rolling restart of the stateless app tier to release leaked
connections. Never terminate all database sessions as a first response: that is a
destructive action reserved for a human incident commander.

## Escalate when
- Saturation persists 10 minutes after the app tier restart, or
- The primary database itself is unhealthy (disk, replication, or crash signals).
