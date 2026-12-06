{% raw %}
---
name: car-remember
description: Save a durable fact to CAR's graph memory
---

Remember this in CAR: **$ARGUMENTS**

Use the `memory_add_fact` tool from the `car` MCP server. Split the input into a
short `subject` and a `body`.

Pass `kind: "constraint"` when it is a **standing rule** rather than a fact —
"always run the linter before committing" is a constraint; "the deploy window is
Thursday" is a fact. A constraint lands in the always-included layer of CAR's
assembled context, so it applies to every later session regardless of what is
being asked. A fact surfaces only when a query matches it. Choosing wrong is the
difference between a rule that always applies and one that sometimes does.

Confirm what was saved and which kind it was.

{% endraw %}
