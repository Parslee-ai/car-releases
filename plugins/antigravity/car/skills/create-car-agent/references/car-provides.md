{% raw %}
# What CAR provides — the no-overlap contract

The whole point of building on the Common Agent Runtime is that the **agent only
contains agent-specific logic.** Everything structural is a CAR feature you call, not
code you write. If you find yourself implementing anything in the left column below,
stop — use the right column instead.

| If you're about to write… | …use this CAR feature instead | Where |
|---|---|---|
| An HTTP client for OpenAI/Anthropic/local models | `inferTracked` / `infer_tracked` (tool-aware), request-shaped `inferTrackedWithRequest` / `infer_tracked_with_request`, or `infer` (plain) | binding method |
| Model selection / fallback logic | CAR's context-aware router (`route_model`); leave `model=null` to auto-route | binding method |
| A vector store, fact table, or "context window builder" | `add_fact` / `query_facts` + `build_context` / `build_context_fast` (4-layer assembly, PPR ranking) | binding method / `memory.*` |
| Conversation summarization / truncation | CAR compaction (semantic clustering + importance scoring), automatic | engine |
| A "is this plan valid?" checker | `verifyProposal` / `verify` (unknown tools, schema mismatches, dep cycles, unsatisfiable preconditions) | binding / `verify` |
| Retry/backoff, timeouts, idempotency, rollback | Per-action `max_retries`, `timeout_ms`, `failure_behavior`; state snapshot+rollback on abort | engine |
| Parallel tool execution / dependency ordering | The DAG executor (`executeProposal` / `submit_proposal`) runs independent actions concurrently | engine |
| "Please don't do X" prompt guarding | Declarative **policies** via `registerPolicy` — rule ∈ `deny_tool`, `deny_tool_param`, `require_state`, `deny_connector` (the set the daemon accepts; `deny_tool_callback` is rejected by the bindings) — enforced in Rust before the tool fires | `car-policy` |
| Rate limiting / response caching | Built-in rate limiter + content cache in the engine | engine |
| Learned procedures / "remember how to do X" | Skills: `ingest_skill` / `find_skill` / `report_outcome` (graph nodes with trigger edges, auto-degradation) | `car-memgine` |
| A process manager / "keep my agent running" / cron | The supervisor (`agents.upsert`, `~/.car/agents/<id>/manifest.toml`, restart policies, auto-start) + scheduler (`create_task`, triggers) | `car-registry` / `car-scheduler` |
| A WebSocket/JSON-RPC client for the CAR daemon | `daemonCall` / `daemon_call` or the generated typed wrappers from the installed `car-runtime` / `car_runtime` package | binding method |
| A dashboard / status UI for your agent | CarHost.app Dashboard & Settings "Agents" tabs (driven by `agents.list`) | `apps/host-macos` |
| Multi-agent fan-out / voting / pipelines | `run_swarm` / `run_pipeline` / `run_supervisor` / `run_map_reduce` / `run_vote` | `car-multi` |
| Talking to other agents / exposing your agent | A2A v1.0 bridge; MCP server (stdio + HTTP); A2UI surfaces | `car-a2a` / `car-mcp` / `car-a2ui` |

## So what IS "agent logic"?

Exactly three things, and they live in the agent file you fill in:

1. **Identity** — the system prompt. Who the agent is, its authority, its stopping
   condition (when to call `finish`). Behavioral, tight, no fluff.
2. **Tools** — the implementations of the domain actions the agent can take. A tool is
   a plain function `(params) -> result`. This is the only substantive code you write.
   The *schemas* (names + JSON-schema params) tell the model what it may call; the
   *implementations* do the real work in your process.
3. **Goal + guardrails** — the task phrasing and the declarative policies that bound it.

The installed package (`car-runtime/agent-loop` / `car_runtime.agent_loop`) wires
these into CAR's propose → verify → execute → observe loop. There is no harness
copy to edit or synchronize; you declare the three things above and upgrade the
runtime package when the loop changes.

## The mental test

Before adding any non-trivial block of code to an agent, ask: *"Is this about my
domain, or about running an agent in general?"* If it's about running an agent in
general (memory, inference, validation, retries, supervision, UI), it already exists in
CAR — wire to it. Keep the agent file small; a good CAR agent is mostly tool bodies and
a system prompt.

{% endraw %}
