{% raw %}
---
name: car-recall
description: Search CAR's durable graph memory
---

Search CAR's memory for: **$ARGUMENTS**

Use the `memory_query` tool from the `car` MCP server.

This is the same memory `car do` reads and writes, stored at
`<CAR_HOME>/memory/assistant.json` — so it carries what was remembered in other
sessions and by CAR itself, not just this conversation. Retrieval is spreading
activation over a graph: a direct match's activation is how well it matches the
query (0–1), and an entry reached through a related one scores lower. Report the
activation when it is low enough to matter, and treat an entry well below the
top hit as a weak match rather than relevant memory.

If nothing comes back, say the memory is empty on that subject rather than
implying the fact is false.

{% endraw %}
