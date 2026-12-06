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
- **The host-management token.** Before sending this machine's local
  host-management token file over a loopback socket, CAR's CLI and daemon
  client issue a fresh `X-Car-Host-Challenge` header during the WebSocket
  upgrade and require the peer to return a matching HMAC-SHA256
  `X-Car-Host-Proof` keyed by that local host token. A loopback forward
  (`ssh -L`), local relay, or another daemon cannot produce the proof, so CAR
  refuses without sending the local host-management token — even when
  `$CAR_AUTH_TOKEN` is set. Commands that support dual-role fallback (such as
  `car models register`) fall back to the ordinary `$CAR_AUTH_TOKEN` session,
  and host-only commands fail closed. Run host management on the daemon's own
  machine (over `ssh`, for example) instead, or supply an explicit cross-host
  host token where supported.

Point an ordinary client at a forward only with `$CAR_AUTH_TOKEN` set to the
remote daemon's token.

### On a Mac client (CarHost)

CarHost reads `CAR_DAEMON_URL` and `CAR_AUTH_TOKEN` from its own process
environment when it starts. An app opened from Finder, the Dock or a login
item does not inherit your shell's variables, so set them on the launch with
`open --env`:

1. Quit CarHost (menu bar icon, then Quit).
2. In Terminal, type this command (don't paste it) and press Return. The
   cursor drops to a blank line with no prompt and nothing you enter there is
   echoed: the shell is waiting for the token.

```bash
read -rs CAR_AUTH_TOKEN
```

Paste the daemon's token on that blank line and press Return. The prompt
comes back. Never enter the token at a prompt: the shell would run it as a
command, show it on screen and keep it in your history. A pasted copy of
the command can run on its own, and on screen it looks the same as one
still waiting for Return, so a Return after it would send an empty token.

3. When the prompt is back, paste the next block, which opens CarHost with
   both variables and clears the shell variable, then press Return once. Your
   terminal either runs the paste on its own or holds it for that Return; a
   Return after a paste that already ran only shows an empty prompt. Don't
   paste it while `read` is still waiting: it would take the first pasted line
   as the token.

```bash
open -n -a /Applications/CarHost.app \
  --env "CAR_DAEMON_URL=ws://daemon.example.invalid:9100" \
  --env "CAR_AUTH_TOKEN=$CAR_AUTH_TOKEN"
unset CAR_AUTH_TOKEN
```

The variables last for that launch only. Opening CarHost any other way,
including the restart after an update, starts it without them, so repeat the
step after a relaunch or when the daemon restarts and mints a new token.
`launchctl setenv` would also reach CarHost, but it hands the token to every
app you open afterwards, so prefer `open --env`. While `open` runs, its
arguments are visible to other processes on this Mac, the token included.

**Point CarHost at the daemon's own address, not a loopback forward.** For a
direct loopback connection to the address and port it dialled, CarHost picks
this Mac's own key over `CAR_AUTH_TOKEN`, then sends it only after the far end
answers `session.prove` with a proof bound to that key and port. A remote daemon
behind a loopback forward cannot produce that proof, so CarHost withholds its
key and refuses the connection rather than using `CAR_AUTH_TOKEN`.

**When CarHost uses the key you gave it on a loopback URL.** For a
`ws://127.0.0.1:<port>` URL, CarHost sends its own key only when the connection
reached exactly that address and port with no proxy in the path. When it
reached something else, CarHost does not send its own key. It sends
`CAR_AUTH_TOKEN` instead if you set it, and otherwise sends nothing and says
why in its menu. That token works only if the far end listens on the same
port you dialled: before any key is sent,
the daemon proves it holds the key with a proof bound to the dialled port, and
a daemon on another port, or behind a proxy that changes the port, cannot give
it. A non-loopback `CAR_DAEMON_URL`, as in the step above, has no such
binding.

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
