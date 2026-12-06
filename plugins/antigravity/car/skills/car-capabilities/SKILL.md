{% raw %}
---
name: car-capabilities
description: >-
  Discover what CAR provides before building or extending a CAR-backed agent or
  consumer. Use when scoping features, replacing local infrastructure, or checking
  for an existing runtime, safety, memory, orchestration, integration, protocol,
  host, or binding capability. Not for exact API signatures.
---

# CAR capabilities

Read this compact index **before building anything on CAR**. CAR is the deterministic
execution layer: models propose; CAR validates, governs, executes, persists, and reports.
Use the generated inventory for details instead of expanding this skill with generated
content.

## Probe the current contract

```bash
car capabilities
car capabilities --json | jq
```

- Human-readable generated inventory: https://car.parslee.ai/CAPABILITIES.md
- Machine-readable capability inventory: https://car.parslee.ai/capabilities.json
- These references are published with CAR releases; no source checkout is required.
- Every daemon method carries a caller `role`: `agent`, `owner`, `operator`, `operator_only`, or `host`. `operator_only` excludes supervised agents while remaining available to an unbound operator or host. Roles are derived from the daemon's authorization gates for an auth-enabled deployment; do not infer them from client allowlists.
- Authoring context: https://car.parslee.ai/CAR_AGENT_AUTHORING_GUIDE.md, section **“Capability Catalog, Cheat Sheet & Next Steps”**
- Callable API detail: https://car.parslee.ai/api/index.d.ts (Node), https://car.parslee.ai/api/car_runtime.pyi (Python), and https://car.parslee.ai/websocket-protocol-index.md (daemon methods).

## Call the daemon

Use the package client instead of opening a WebSocket yourself. Install the package for
your language; `CarRuntime` connects lazily on its first call and uses the agent-scoped
credential supplied by its supervisor.

```bash
npm install car-runtime
# or
pip install car-runtime
```

`capabilities.list` is the in-daemon discovery call. It returns method/role rows the
current credential may call (an agent sees `agent`, `owner`, and ungated `operator` rows,
never `host`). Params are always a JSON string. Prefer a generated typed wrapper such as
`agentsList` / `agents_list` after discovery; register a reverse-call handler before a
method such as `proposal.submit` can call back into your process.

### Node

<!-- BEGIN RUNNABLE_DAEMON_NODE -->
```javascript
async function daemonCallExample() {
// BEGIN CALL_DAEMON_FIVE_LINES
  const { CarRuntime } = (await import('car-runtime')).default;
  const car = new CarRuntime();
  car.registerDaemonHandler('tools.execute', async () => JSON.stringify({ ok: true }));
  const methods = JSON.parse(await car.daemonCall('capabilities.list', '{}'));
  return { car, methods, agents: JSON.parse(await car.agentsList('{}')) };
// END CALL_DAEMON_FIVE_LINES
}

const { car, methods, agents } = await daemonCallExample();
if (!methods.methods.some(({ method }) => method === 'capabilities.list')) throw new Error('discovery failed');
if (methods.methods.some(({ role }) => role === 'host')) throw new Error('agent saw host methods');
if (!Array.isArray(agents)) throw new Error('typed wrapper failed');
await car.registerTool('skill-example-echo');
const proposal = { id: 'skill-example', goal: 'exercise reverse calls', actions: [{ id: 'a1', type: 'tool_call', tool: 'skill-example-echo', parameters: {}, dependencies: [] }] };
await car.daemonCall('proposal.submit', JSON.stringify({ proposal }));
```
<!-- END RUNNABLE_DAEMON_NODE -->

### Python

<!-- BEGIN RUNNABLE_DAEMON_PYTHON -->
```python
import json
from car_runtime import CarRuntime

car = CarRuntime()
car.register_daemon_handler("tools.execute", lambda _params: json.dumps({"ok": True}))
methods = json.loads(car.daemon_call("capabilities.list", "{}"))
agents = json.loads(car.agents_list("{}"))
assert any(row["method"] == "capabilities.list" for row in methods["methods"])
assert all(row["role"] != "host" for row in methods["methods"])
assert isinstance(agents, list)
car.register_tool("skill-example-echo")
proposal = {"id": "skill-example", "goal": "exercise reverse calls", "actions": [{"id": "a1", "type": "tool_call", "tool": "skill-example-echo", "parameters": {}, "dependencies": []}]}
car.daemon_call("proposal.submit", json.dumps({"proposal": proposal}))
```
<!-- END RUNNABLE_DAEMON_PYTHON -->

The examples above are extracted and executed unchanged by
`scripts/run-skill-examples.sh`; documentation drift or a runtime failure fails CI.

## Capability groups

- **Runtime foundations** — validated Agent IR, deterministic DAG execution, state, portability, and one relocatable runtime root.
- **Verification and governance** — static plan checks, permissions, sandbox boundaries, and policy confinement; **do not rebuild policy confinement**.
- **Memory and learning** — graph memory, spreading-activation recall, learned skills, compaction, and outer-loop optimization.
- **Inference and models** — local and remote model routing, typed conversations, proposal generation, and static proposal ranking.
- **Agents and orchestration** — supervised, declarative, external, peer, commodity, and multi-agent execution with guarded coordination.
- **Coding automation** — code reasoning, AST-aware analysis, external reference search, and verified coding-task construction.
- **Workflows and scheduling** — validated stage graphs, saga compensation, durable schedules, and natural-language workflow authoring.
- **Tools and integrations** — governed remote MCP tools, account-backed productivity data, Parslee services, and native account discovery.
- **Voice, media, and perception** — speech, meetings, browser and desktop control, vision, language, translation, health, and OS automation.
- **Protocols and connectivity** — WebSocket types, MCP/A2A/A2UI, sync, the daemon client, and leases/locks; **do not rebuild the daemon client or leases/locks**.
- **Host and daemon platform** — the daemon, terminal host, native CLI, shared host state, and agent-driven UI improvement loop.
- **Identity, auth, secrets, and messaging** — OAuth identity, native secrets, assistant naming, and governed human approval transports.
- **Observability and evaluation** — tamper-evident events, telemetry, conformance, benchmarks, and StateBench memory evaluation.
- **Developer bindings** — Node.js, Python, Swift, and Kotlin access through shared binding logic and generated native bridges.

## Consumption contract

Use published binding calls instead of hand-rolled raw WebSocket RPC whenever a binding
exists, and track the published binding contract rather than a frozen local copy. Retire
local implementations when CAR ships equivalent capabilities, and file missing-capability
issues upstream instead of turning workarounds into permanent forks. In particular:
**do not rebuild the daemon client, policy confinement, or leases/locks.**

When the compact index is not enough, follow progressive disclosure: inspect the relevant
group at https://car.parslee.ai/CAPABILITIES.md, then consult the public authoring guide
or callable API references above for the exact API. Never paste the generated manifest into this skill.

## Collaboration workflows

For authorized peer coordination and bounded task/Git handoffs, read
`car-collaboration`. For membership, device trust, worker consent, or shared-skill
publication, read `car-team-admin`. These workflow skills do not grant runtime
authority; discover the deployed context and capability contracts before routing
organization work.

{% endraw %}
