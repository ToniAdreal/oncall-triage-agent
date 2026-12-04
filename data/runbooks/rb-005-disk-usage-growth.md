---
id: rb-005
title: Disk usage growth on web hosts
service: checkout-web
severity_hint: SEV3
checks: [disk_usage, error_rate]
actions:
  - id: rotate-logs
    kind: config_change
    safety: pre_approved
    description: Force log rotation and compression of application logs on the affected hosts.
  - id: purge-core-dumps
    kind: destructive_command
    safety: requires_approval
    description: Delete stored core dump files from the affected hosts.
---

# Disk usage growth on web hosts

## Symptoms
- Disk usage alerts on checkout-web hosts, climbing steadily over hours.
- Application writes begin to fail when the filesystem fills.
- Usually caused by unrotated logs or accumulated core dumps.

## Read-only diagnosis
1. Check the current disk usage percentage.
2. Check whether application error rates are already affected.

## Remediation
Force log rotation and compression (pre-approved). Deleting core dumps frees
space quickly but destroys crash evidence, so it needs human approval.

## Escalate when
- Usage exceeds 95 percent or keeps growing after rotation, or
- Writes are already failing across multiple hosts.
