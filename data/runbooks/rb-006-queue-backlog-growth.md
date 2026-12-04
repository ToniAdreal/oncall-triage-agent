---
id: rb-006
title: Message queue backlog growth
service: order-queue
severity_hint: SEV2
checks: [queue_backlog, error_rate]
actions:
  - id: scale-consumers
    kind: scale
    safety: pre_approved
    description: Scale out the queue consumer workers to drain the backlog faster.
  - id: purge-queue
    kind: destructive_command
    safety: destructive
    description: Purge all pending messages from the order queue.
---

# Message queue backlog growth

## Symptoms
- Order confirmations and fulfilment events are delayed.
- Queue depth grows steadily; consumer throughput is flat or falling.
- Dead-letter counts may rise if a poison message is crash-looping a consumer.

## Read-only diagnosis
1. Measure the current backlog depth and its growth rate.
2. Check the consumer error rate for poison-message crash loops.

## Remediation
Scale out consumers (pre-approved) to drain the backlog. Purging the queue
would delete real customer orders and is classified destructive; it must never
be automated.

## Escalate when
- The backlog keeps growing after scaling consumers, or
- A poison message is identified and needs manual quarantine.
