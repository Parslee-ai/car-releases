{% raw %}
---
name: car-do
description: Delegate a task to CAR's sandboxed autonomous agent
---

Delegate this task to CAR: **$ARGUMENTS**

Use the `car` subagent. It runs the task in a Docker sandbox with no network,
governed by CAR's validator and policy chain, and returns tool receipts plus a
check on whether the prose is backed by them.

Follow the subagent's reporting contract exactly — in particular, surface every
`ungrounded_claims` entry and say where the run actually executed.

{% endraw %}
