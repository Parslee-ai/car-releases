# CAR for Kimi Code

CAR adds durable graph memory, sandboxed task delegation, coding-session
collaboration, and your existing CAR policy checks to Kimi Code's native plugin
system.

## Install

Install CAR and Kimi Code separately. Both `car` and `car-mcp` must be on the
PATH Kimi Code inherits, and collaboration needs a running compatible CAR daemon
and your CAR sign-in. On Windows, install [0.83.0](https://car.parslee.ai/DISTRIBUTION.html) for now; we
withdrew 0.84.0 there because of a security alert.

From a checkout of the public CAR releases repository, enter this in Kimi Code:

```text
/plugins install /absolute/path/car-public/plugins/kimi/car
```

Then run `/reload` or start a new session. Use `/plugins info car` to inspect the
manifest and diagnostics. Kimi Code copies local installs to
`$KIMI_CODE_HOME/plugins/managed/car/`; reinstall the package to update it.

## What you get

- `/car:do <task>` delegates a task to CAR's governed autonomous agent and
  reports its execution receipts and unsupported operational claims.
- `/car:remember <fact>` saves a fact or standing constraint to durable memory.
- `/car:recall <query>` searches the same memory used by CAR's other surfaces.
- The `car` and `car-reason` custom agents handle delegated execution and code
  reasoning.
- The `car-work-board`, `car-collaboration`, and `car-team-admin` skills are
  available as `/skill:car:<name>`. The work-board skill also loads at session
  start.
- Three MCP servers provide CAR tools, collaboration tools, and local peer
  discovery. They can be managed independently with `/plugins mcp`.

Kimi Code subagents share their parent session's CAR identity. The plugin does
not install an asynchronous idle waiter: inbox and collaboration updates arrive
on prompt submission, after tools, and at turn completion. A Stop hook can request a continuation
when CAR has actionable work. The plugin does not add Claude-specific worktree
hooks or per-tool subagent identity vouchers.

## Policy and identity

`PreToolUse` runs `car policy-check-hook` for every tool. CAR's deny and ask
responses use Kimi Code's `hookSpecificOutput.permissionDecision` envelope. CAR
hooks are one layer of control; Kimi Code's own permission rules still apply.
Hooks fail open if their command cannot run, so keep the CAR CLI available and
check `/plugins info car` after installation.

The MCP entries set `CAR_INVOKED_BY=kimi`, and hook commands set
`CAR_HOOK_HOST=kimi`. A plainly started Kimi Code session enrolls through the
collaboration server as `kimi-session-*` when run with a CAR version that
includes Kimi support. The manifest itself embeds no daemon address, account
credential, or agent token.

See Kimi Code's [plugin documentation](https://www.kimi.com/code/docs/en/kimi-code-cli/customization/plugins.html)
and [hook documentation](https://www.kimi.com/code/docs/en/kimi-code-cli/customization/hooks.html)
for activation, MCP controls, and hook behavior.
