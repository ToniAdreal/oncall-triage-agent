---
id: rb-007
title: Authentication error spike
service: auth-service
severity_hint: SEV1
checks: [error_rate, upstream_latency]
actions:
  - id: rollback-auth-deploy
    kind: rollback
    safety: pre_approved
    description: Roll back the most recent auth-service deploy if the error onset correlates with it.
  - id: restart-auth-pods
    kind: restart
    safety: pre_approved
    description: Rolling restart of the auth-service pods to clear wedged token-validation workers.
---

# Authentication error spike

## Symptoms
- Login failures spike; users report being signed out or unable to sign in.
- auth-service 5xx rate jumps, often right after a deploy.
- Token validation errors dominate the error log.

## Read-only diagnosis
1. Measure the auth error rate over the last window.
2. Check whether an upstream identity provider is adding latency.

## Remediation
If the onset correlates with a deploy, roll back (pre-approved). Otherwise a
rolling restart of the auth pods clears wedged validation workers.

## Escalate when
- Errors persist after rollback and restart, or
- The spike is caused by an attack pattern rather than a defect.
