{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### notifications

#### `notifications.local`
- **Params**: `{ title: string, body: string, subtitle?: string, sound?: string, open_url?: string }`
- **Returns**: `{ delivered: boolean, platform: string, backend: string, reason?: string }`
- Shows the person a notification. `delivered: false` comes with a `reason`
  written for a person to read. From a terminal: `car notify --title <t>
  --body <b> [--subtitle <s>] [--sound <name>] [--open <url>]`, which exits 1
  with the reason when it was not shown.
- **`open_url`** is the page a click opens. It must be an `http` link on
  `127.0.0.1` or `localhost` with no user name or password; anything else,
  custom app schemes included, is refused with an error before anything is
  shown. So is a port CAR itself uses: the daemon's own listeners and its
  sign-in callbacks. Only CarHost can open a link from a notification, so with `open_url`
  the notification goes to CarHost or nowhere: with no CarHost connected, or
  an older one that does not answer, the reply is `delivered: false`.
  With `open_url`, `title`, `subtitle` and `sound` can be at most 256
  characters each and `body` 4096; longer text is refused with an error.
  When CarHost takes it (`backend: "carhost"`), `delivered` is what CarHost
  says happened: notifications turned off come back as `delivered: false`.
  A daemon older than this parameter ignores it and shows the notification
  without a link, so check that `backend` is `carhost`; `car notify --open`
  does, and exits 1 when the link was dropped.
- **Without `open_url`**, macOS daemon builds use the system notification
  Apple Event and Windows a WinRT `ToastGeneric` toast. macOS does not say
  whether the person has those turned off, so `delivered: true` means the
  system accepted it.
- **The sender** CarHost shows is the supervised agent the connection
  authenticated as, by its installed name. Every other caller is shown as a
  local command. No parameter sets it.
- **CarHost's side.** CarHost gets a `host.event` of kind
  `notification.requested` whose payload is only `{ request }`. It takes the
  content with `notifications.local { carhost: { op: "accept", request } }`,
  which returns `{ title, body, subtitle, sound, open_url, sender }` once
  (`sender` is `{ id, name }`, or `null` for a local command), then answers
  within 10 seconds with `notifications.local { carhost: { op: "report",
  request, delivered, reason? } }`. When the person clicks, CarHost asks
  `notifications.local { carhost: { op: "may_open", open_url } }`, which
  returns `{ allowed }`: the same link and port check as above, run again
  because CAR may have taken the port since. CarHost opens the link only on
  `allowed: true`; otherwise, or with no answer, it tells the person why it
  did not. Only the host connection may send
  `carhost`; any other caller is refused.
- The in-process Node `localNotification` and Python `local_notification` do
  not go through a daemon, so with `open_url` they return `delivered: false`.
  Call this method through `daemonCall` / `daemon_call` instead.
- On Windows the daemon registers its AppUserModelId in HKCU on first use, so
  that toasts from an unpackaged app appear. On iOS the signed host app
  delivers notifications itself, through `UserNotifications`.


{% endraw %}
