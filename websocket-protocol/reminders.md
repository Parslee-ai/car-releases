{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### reminders

On macOS reminders are read and written through EventKit by a signed helper, `CAR Reminders Helper` (bundle id `ai.parslee.car.reminders-helper`), which needs the Reminders permission (System Settings > Privacy & Security > Reminders). It is a separate grant from Calendar. When it is not determined the first call asks for it and waits a bounded time (60 s at a terminal, 10 s otherwise); a denied, restricted or unanswered request is an answer with a reason, never a hang. When EventKit is unavailable, `reminders.lists` and `reminders.items` fall back to reading Reminders.app over Apple Events (`backend: "reminders_app"`, with a `reason` saying so); those ids are Reminders.app's, every list is `writable: false`, and the write methods cannot use them. Off macOS the Microsoft Graph backend (To Do) reads; the write methods answer `ok: false`.

#### `reminders.lists`
- **Params**: `{}`
- **Returns**: `{ available, backend, reason?, lists: ReminderList[] }` — `ReminderList` is `{ id, name, source?, writable }`: `source` is the account as Reminders shows it (`iCloud`, an Exchange account's name; `Microsoft To Do` on Graph), and `writable` says whether `reminders.create_item` can add to the list (EventKit's `allowsContentModifications`; always `false` on the Reminders.app fallback and on Graph).

#### `reminders.items`
- **Params**: `{ limit?: number = 50, list_ids?: string[] }` — `limit` 0 means no cap. `list_ids` keeps only those lists (ids from `reminders.lists`); an id that names no list answers `available: false` with `reason: "list_not_found: <ids>"`, never a wider read.
- **Returns**: `{ available, backend, reason?, reminders: ReminderItem[] }` — incomplete reminders only on macOS, ordered by due date (undated last). `ReminderItem` is `{ id, name, list?, list_id?, due?, completed, external_id? }`. `due` is ISO-8601: `YYYY-MM-DD` for a reminder due on a day, a timestamp with offset for one due at a time (Graph passes its `dueDateTime` through). On EventKit `id` is `calendarItemIdentifier`, the id the write methods take; it can change after a full resync of the account, and `external_id` (`calendarItemExternalIdentifier`) is the server's identity for the item when EventKit knows it.

#### `reminders.create_item`
- **Params**: `{ list_id, title, due?, all_day?, notes? }` — `due` is RFC3339. With `all_day: true` only the calendar date written in `due` counts (`2026-12-20T00:00:00Z` is due on 2026-12-20 whatever the Mac's time zone), and a bare `YYYY-MM-DD` is accepted. Without it the reminder is due at that instant, shown in the Mac's time zone. No alarm is added.
- **Approval**: required by the default high-risk WS gate.
- **Returns**: `{ ok: bool, reminder?: ReminderItem, reason?: string }` — on success `reminder.id` is the new reminder's id. Reasons include `list_not_found`, `list_is_read_only`, `list_id is required`, `title is required`, a `due` that does not parse, a permission reason, and `save_failed: …`. Off macOS `ok: false` with a reason that writes are macOS-only.

#### `reminders.complete_item`
- **Params**: `{ id: string }`
- **Approval**: required by the default high-risk WS gate.
- **Returns**: `{ ok: bool, reminder?: ReminderItem, reason?: string }` — completing a reminder that is already completed is `ok: true`. Reasons include `reminder_not_found` and `list_is_read_only`.

#### `reminders.delete_item`
- **Params**: `{ id: string }`
- **Approval**: required by the default high-risk WS gate.
- **Returns**: `{ ok: bool, reason?: string }` — reasons include `reminder_not_found` and `list_is_read_only`.

A write the helper did not answer in time is an error with code `timeout` whose message says the change may already have been saved; check with `reminders.items` before trying again.


{% endraw %}
