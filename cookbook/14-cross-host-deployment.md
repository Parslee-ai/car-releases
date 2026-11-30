{% raw %}
# Cross-host deployment — daemon and client on different machines

CAR's FFI bindings, the `car` CLI, and the in-tree mcp-proxy all default to
talking to a daemon on `127.0.0.1:9100`. For most use cases — single user,
single workstation — that's exactly right and you don't need this recipe.

When the daemon and the client run on **different hosts** (e.g. an FFI
process on a Windows laptop talking to a daemon on a Linux dev rig or
on-prem server), two env vars steer the client without code changes.

## The two env vars

| Variable | Purpose | Default |
|---|---|---|
| `CAR_DAEMON_URL` | WebSocket URL of the remote daemon | `ws://127.0.0.1:9100` |
| `CAR_AUTH_TOKEN` | Auth token for `session.auth` handshake | read from local file at the per-platform well-known path |

Both follow the same "env var wins when set" precedence — see
[websocket-protocol.md → Cross-host clients](../websocket-protocol.md#cross-host-clients-car_auth_token)
for the full contract (trimming, empty-handling, server-side exclusion).

## Walkthrough

### On the daemon host (Linux, say `daemon.example.invalid`)

Start the daemon listening on a network interface, not loopback:

```bash
car-server --host 0.0.0.0 --port 9100
```

> **Security note:** binding to `0.0.0.0` makes the daemon reachable from any
> peer that can route to the host. Restrict to a tunnel or office subnet with
> a firewall rule, or bind to a specific interface IP (e.g.
> `--host 192.0.2.10`). See the §8.0.0 setup gates in
> [the Windows surface workstream plan](../plans/2026-05-23-001-feat-windows-surface-workstream-plan.md)
> for the full pre-bind checklist.

Read the per-launch token the daemon just wrote:

```bash
cat "$XDG_RUNTIME_DIR/ai.parslee.car/auth-token"
```

(On a non-systemd Linux box where `XDG_RUNTIME_DIR` is unset, the path is
`~/.config/ai.parslee.car/auth-token`.)

### On the client host (Windows, say from a pwsh prompt)

Set both env vars and the FFI / CLI just-works:

```powershell
# Get the token from the daemon host (avoid recording it in pwsh history)
Set-PSReadLineOption -AddToHistoryHandler { param($l) $l -notmatch 'auth-token' }
$env:CAR_AUTH_TOKEN = ssh user@daemon.example.invalid "cat `$XDG_RUNTIME_DIR/ai.parslee.car/auth-token"
$env:CAR_DAEMON_URL = "ws://daemon.example.invalid:9100"

# Now any FFI/CLI invocation talks to the remote daemon
node -e "const {CarRuntime} = require('car-runtime'); new CarRuntime().queryFacts('test').then(console.log)"
```

The token transfer is out-of-band (ssh, scp, secrets store, vault). CAR does
not ship a token-distribution mechanism — just the client-side consumption.
A token transferred via `ssh ... cat ...` typically has a trailing newline;
`read_for_client` trims it automatically.

A remote daemon gets a token only when you supply one explicitly. There are
two ways: `$CAR_AUTH_TOKEN`, or the token argument of the UniFFI daemon
client's explicit-token constructor (`with_url(url, auth_token)` in Swift and
Kotlin), which pins that token for the connection. Without either, the client
sends nothing to a non-loopback `CAR_DAEMON_URL` and an auth-enabled daemon
refuses the connection with `-32001 auth required`: the client host's own
local token file is never sent off the machine.

"Off the machine" is decided by the address the socket actually connected to,
not by how the URL is spelled. `127.0.0.0/8`, `::1` and the IPv4-mapped form
`::ffff:127.0.0.1` are loopback; `::ffff:10.0.0.1`, `0.0.0.0` and a
zone-qualified IPv6 address are not. A loopback forward you set up yourself,
such as `ssh -L 9100:localhost:9100 user@daemon.example.invalid` or a local
relay, is a loopback peer, and the forward carries whatever a client sends to
wherever it leads.

Two different local tokens can go through such a forward:

- **The client token.** An ordinary client (`car` commands that are not
  host management, and the SDKs) sends this machine's local token unless
  `$CAR_AUTH_TOKEN` is set. Setting `$CAR_AUTH_TOKEN` to the remote daemon's
  token stops that.
- **The host-management token.** The `car` commands that manage a host read
  this machine's host-management token file and send it to any loopback daemon
  URL, **whatever `$CAR_AUTH_TOKEN` says**. `$CAR_AUTH_TOKEN` does not stop
  it. These include `car ui` (its sign-in and sign-out), `car models pull`,
  `adopt`, `remove` and `register`, installing, starting, stopping and
  uninstalling agents, `car runs cancel`, `car sync enable`, `car spend
  --limits` and `car concierge maintain`.

So never point a host-management command at a loopback forward or relay: it
hands this machine's host-management token to the far end. Run host
management on the daemon's own machine (over `ssh`, for example) instead. Point
an ordinary client at a forward only with `$CAR_AUTH_TOKEN` set to the remote
daemon's token.

### Token rotation

The daemon mints a fresh token on every launch and deletes the file on graceful
shutdown. When the daemon restarts, the old token in `$CAR_AUTH_TOKEN` becomes
stale and the next `session.auth` handshake will be rejected with a clear
`-32001` error. Re-fetch the token (same one-liner as above) and update the
env var.

For long-running clients, a small wrapper that fetches the token on each
connect — rather than once per shell session — handles restarts transparently.

## See also

- [`docs/websocket-protocol.md`](../websocket-protocol.md) — full protocol
  reference, including the `session.auth` frame shape and the auth-required
  error response
- [`docs/plans/2026-05-23-001-feat-windows-surface-workstream-plan.md`](../plans/2026-05-23-001-feat-windows-surface-workstream-plan.md) —
  the Windows-surface workstream that this env var lands as F2
- [`car-rs/crates/car-ffi-common/src/auth_token.rs`](../../car-rs/crates/car-ffi-common/src/auth_token.rs) —
  the source-of-truth for `read_for_client()` and `TOKEN_ENV_VAR`

{% endraw %}
