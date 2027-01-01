{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### mail

Every result below that carries `{ available, backend, reason? }` may also
carry `access`: why the source could or could not be read, typed so a client
does not parse `reason`. It is absent when the backend has not said.

```
access: {
  state: "admin_blocked" | "disconnected" | "unsupported" | "empty" | "unknown",
  source: "mail" | "gmail" | "google_chat",
  basis: "checked" | "person_reported",
  evidence: string,
  fix?: string,
  it_request?: { subject: string, body: string }
}
```

- **`admin_blocked`**: the person's organization does not allow it. `basis` is
  `checked` only when the provider's answer showed it, and `person_reported`
  when the person said so and CAR has not verified it.
- **`disconnected`**: no account is signed in, the sign-in was revoked, or this
  Mac has not allowed CAR to use the source yet.
- **`unsupported`**: CAR has no reader for the source here.
- **`empty`**: everything asked for was read, and nothing matched.
- **`unknown`**: the source was not read, and CAR cannot tell which of the
  other states it is.

`it_request` appears only on `admin_blocked`. It is a request to the
person's IT team in fixed wording, chosen by `source` and `basis`. It holds no
provider error text, no addresses and no ids. CAR never saves or sends it.

#### `mail.accounts`
- **Params**: `{}`
- **Returns**: `{ accounts: MailAccount[] }`
- **Access**: requires the daemon auth token when daemon authentication is
  enabled. It is **not** in the default approval-transport gate. On macOS the
  Mail.app path uses the daemon process's Mail Automation permission (and can
  fall back to Internet Accounts, but an empty fallback keeps Mail's own failure and reason instead of reporting no accounts); it does not require Full Disk Access.
- **Outlook accounts**: `car mail connect --client-id <id> [--tenant <tenant>]`
  signs a person in to an Outlook or Microsoft 365 account through Microsoft
  Graph, on macOS as well as Windows and Linux. The client id is an Azure app
  registration that allows public client flows and the delegated permissions
  `User.Read`, `Mail.ReadWrite` and `Mail.Send`; CAR ships none. The account is
  then listed here with the id `outlook:<address>`, and
  `car mail disconnect <address>` forgets it. There is no daemon method for
  either: signing in needs the person at the terminal. Every other `mail.*`
  method reaches the account when a call names it, by that id in `account_ids`
  or `account_id`, or by the `id` of one of its messages (`msgraph-account:…`).
  Name one such account per call, by itself; a call that names no account reads
  what it read before. `shared_mailbox` cannot be combined with one yet.
  Listing accounts reads no secret; the saved sign-in is read from CAR's secret
  store when a call names the account.

#### `mail.inbox`
- **Params**: `{ account_ids?: string[] }`
- **Returns**: `{ available, backend, reason?, summaries: InboxSummary[], unresolved?: UnresolvedInbox[] }` where
  `InboxSummary` is `{ account_id, unread, total, most_recent_subject? }` and
  `UnresolvedInbox` is `{ account_id, reason }`
- **Access**: requires the daemon auth token when daemon authentication is
  enabled. It is **not** in the default approval-transport gate. On macOS the
  Mail.app backend uses the daemon process's Mail Automation permission, and
  Full Disk Access when available for the read-only Envelope Index, falling
  back to Automation alone when the index is unreadable.
- **Note**: returns counts per account, **not** message rows — use
  `mail.messages` for rows. (This entry previously documented
  `{ messages: Message[] }`, which the code has never returned.)
- **Note**: on macOS, `unread` and `total` come from Mail's Envelope Index
  row for the INBOX, the same row `mail.mailboxes` reads, and
  `most_recent_subject` from the newest INBOX row, so the call never asks
  Mail.app to load the whole INBOX. Through Apple Events (no readable index,
  or an account the index has no INBOX row for) the INBOX is found the way
  `mail.messages` finds it, so an Exchange inbox Mail names `Inbox` is read;
  the counts come from Mail's message count and the mailbox's unread count and
  the subject from one bulk date read, not one Apple Event per message
  (`most_recent_subject` is `null` when Mail cannot return the dates). A
  locked or slow index returns `available: false` with the reason.
- **Note**: an unreadable INBOX is never reported as a `total: 0` summary.
  The two surfaces differ here: `mail.inbox` reports an inbox whose counts it
  cannot read as unresolved (counts unknown), while `mail.mailboxes` reports
  a count it cannot read as `0`. On the Microsoft Graph backend (Linux and
  Windows), `mail.mailboxes` stays `available: true` and its `reason` names
  each folder path whose `unreadItemCount` or `totalItemCount` was missing or
  not a number (`Graph returned no unread or total count for: <paths>; those
  rows show 0`); a folder Graph counted as `0` is not named.
  A selected account whose INBOX cannot be found or read has no entry in
  `summaries` and is listed in `unresolved` with the reason (`no mailbox named
  INBOX in the selected account(s) — list them with mail.mailboxes`, the
  wording `mail.messages` uses, the error Mail returned, or `INBOX message
  count unreadable` / `INBOX unread count unreadable` when Mail answered with
  no value instead of an error). `unresolved` is
  **omitted** when every selected account read, so the reply's shape is unchanged.
  When no selected account reads, the call returns `available: false` with a
  `reason` naming each account, and `unresolved` lists them. An `account_ids`
  filter matching no account returns `available: false` naming the unmatched
  ids. The Microsoft Graph backend (Linux and Windows) follows the same rule:
  an inbox Graph returns without a numeric `unreadItemCount` or
  `totalItemCount` is `available: false` with `unresolved: [{ account_id:
  "msgraph", reason }]`, the reason naming the missing count, not a summary of
  `0`.

#### `mail.mailboxes`
- **Params**: `{ account_ids?: string[], shared_mailbox?: string }` — omit
  `account_ids` to enumerate all accounts. `shared_mailbox` lists the folders
  of a Microsoft 365 shared mailbox the signed-in account has delegated access
  to, by its address (see `mail.messages`).
- **Returns**: `{ available, backend, reason?, mailboxes: Mailbox[] }` where
  `Mailbox` is `{ account_id, name, full_name, unread, total }`
- **Access**: requires the daemon auth token when daemon authentication is
  enabled. It is **not** in the default approval-transport gate. On macOS it
  uses Full Disk Access when available for the read-only Envelope Index, but
  falls back to the daemon process's Mail Automation permission when the index
  is unreadable; Full Disk Access is therefore not a hard gate for this method.
- **Notes**:
  - Nested mailboxes are included on **both** backends. `full_name` is the
    **selector** — pass it back verbatim as `mail.messages`'s `mailbox`. On
    macOS it is the slash-joined path from the account root (`"Travel"`,
    `"Travel/2026"`); on the Microsoft Graph backend it is the folder id.
    `name` is the leaf label.
  - Graph's `/me/mailFolders` returns only root-level folders, so nested ones
    come from a bounded `childFolders` walk: depth 8 (matching the macOS walk),
    at most 64 requests, following `@odata.nextLink` up to 5 pages per listing.
    A folder tree deeper or wider than that is truncated.
  - An `account_ids` filter that matches no account returns `available: false`
    with a reason naming the unmatched ids — not an empty list.
  - On the Microsoft Graph backend, a folder whose `unreadItemCount` or
    `totalItemCount` is missing or not a number is still listed, with `0`, and
    the reply stays `available: true` with a `reason` naming each such folder
    path. A folder Graph counted as `0` is not named.
  - On macOS, `total` (and `unread` for nested mailboxes) is read from Mail's
    read-only local **Envelope Index** rather than live Apple Events, so both
    can lag Mail's live state by a sync cycle. When that index is unreadable
    (no Full Disk Access, fresh profile) the listing falls back to per-mailbox
    Apple Events — slower but live; a mailbox the index has no row for keeps a
    best-effort `total: 0` and its observed unread rather than failing the
    listing.

#### `mail.messages`
- **Params** (the params object *is* the `MessageQuery`; every field defaults):
  `{ account_ids?: string[], mailbox?: string | null, limit?: number (maximum
  `500`), since?: string (RFC3339), until?: string (RFC3339),
  include_undated?: boolean, cursor?: string, include_body?: boolean,
  all_mailboxes?: boolean, preserve_duplicates?: boolean, timeout_ms?: number,
  shared_mailbox?: string, search?: { from?: string, to?: string,
  subject?: string, any_of?: string[], text?: string, attachment?: string,
  has_attachment?: boolean, unread?: boolean, thread_of?: string } }`
- **Search**: a message must meet every condition in `search`. Terms
  match part of a value and ignore ASCII case; `%` and `_` are ordinary
  characters. Combine it with `all_mailboxes`, `since` and `until`.
  - `from` and `to` match an address or display name (`to` covers To, CC and
    BCC); `subject` leaves out the `Re:` prefix; `attachment` matches a file
    name; `has_attachment` counts images inside a signature, as Mail does.
  - `any_of` keeps a message whose subject or sender (address or display name)
    contains at least one of its terms, so alternatives take one search: at
    most 50 terms and 500 characters in all.
  - `thread_of` takes a row's `id` and lists its conversation as Mail groups
    it. Add `all_mailboxes: true` to include the replies in Sent.
  - `text` matches the subject or the message's text, read newest first from
    the copies Mail keeps on this Mac. When the page fills or the body budget
    (10 s, less under a lower `timeout_ms`) runs out, `next_cursor` continues
    from there, so a page can hold few or no rows and still have
    `has_more: true`. `search_incomplete` says why some text was not searched.
  - It needs Mail's Envelope Index (Full Disk Access). Without it the call is
    `available: false`, and a mailbox the index does not hold is listed in
    `unresolved`; neither is ever answered with unfiltered rows. `reason` says
    which it was: the index is not ready yet or is damaged (open Mail and let it finish),
    macOS refused to let CAR read it (Full Disk Access), or CAR could not find
    it and cannot tell which.
  - It finds only mail already on this Mac. CAR does not check whether Mail has
    finished downloading an account's messages.
  - On Microsoft Graph, words are matched by Outlook's own search: whole words
    and word beginnings, not any part of a value, and `has_attachment` leaves
    out images inside the text. One search reads at most 1,000 matches and
    says so in `search_incomplete`; narrow it with `since` and `until`.
    `thread_of` cannot be combined with `from`, `to`, `subject`, `any_of`,
    `text` or `attachment` there.
- **Attachments and threads**: a row lists `attachments` as `{ id, name }` and
  carries an opaque `thread_id` shared by the rows of one conversation. Both are
  omitted when empty. An attachment `name` is text the sender wrote: never use
  it as a path. On Microsoft Graph a row whose attachments were not listed in
  time says so in `attachments_unavailable`.
- **Shared mailboxes** (Microsoft Graph backend, Windows and Linux):
  `shared_mailbox` reads a mailbox the signed-in Microsoft 365 account has
  delegated access to, by its address, through `/users/{address}` instead of
  `/me`. The address must be `name@domain`; anything else is refused before
  any request. Rows carry `msgraph-shared:` ids that keep the mailbox, so
  `mail.message_body`, `mail.move` and `mail.categorize` reach the same
  mailbox. A sign-in made for a shared mailbox asks for
  `Mail.ReadWrite.Shared` as well; ordinary sign-ins do not, so a tenant that
  bars consent to it still signs in for the account's own mail. Graph
  refusing access (403) is `available: false` with a reason naming the
  mailbox and what grants access. macOS refuses `shared_mailbox`: Mail sees a
  delegated mailbox only as another account, read by its account id.
- **Returns**: `{ available, backend, reason?, messages: MessageSummary[],
  unresolved?: UnresolvedMailbox[], has_more: boolean, next_cursor?: string }`
  where `MessageSummary` is `{ id, message_id: string | null, account_id,
  mailbox, subject?, sender?, recipients: string[], cc: string[],
  date_received?, read, preview?, body?, body_truncated?: boolean,
  body_unavailable?: string, from_address: string | null, sender_auth:
  SenderAuth }`, `SenderAuth` is `{ verdict: "pass" | "fail" | "internal" |
  "unknown", authserv: string | null, dmarc: string | null, header_from:
  string | null, reason: string, rules: number }` (see **Sender
  authentication** below) and
  `UnresolvedMailbox` is `{ account_id, mailbox: string | null, reason,
  timed_out: boolean }`
- **Errors**: a Mail.app read that does not finish within its bound fails
  with error code `timeout` (not `backend`); passing both `mailbox` and
  `all_mailboxes: true`, passing `until` earlier than `since`, or passing a
  malformed, tampered, legacy unsigned (`mailcur:v1:`), unsupported-version,
  wrong-backend, or mismatched-query `cursor` is invalid params (`-32602`).
- **Access**: requires the daemon auth token when daemon authentication is
  enabled. It is **not** in the default approval-transport gate. On macOS the
  Mail.app backend uses the daemon process's Mail Automation permission.
  Mailbox reads also use Full Disk Access when available, for the read-only Envelope
  Index, and fall back to Automation alone when the index is unreadable; Full
  Disk Access is therefore not a hard gate for this method.
- **Notes**:
  - `mailbox: null` (or omitted) reads `INBOX`, and `limit` defaults to `50`, so
    `{}` reproduces the pre-existing INBOX-only read for every current caller.
  - `recipients` is the **To** line only, in header order, as it always was;
    `cc` is the **CC** line, in header order, and is `[]` when the message has
    none or the backend could not read it. Every backend fills it: Mail.app's
    `cc recipients`, the Envelope Index's CC rows, Microsoft Graph's
    `ccRecipients`. BCC is not exposed.
  - On macOS, a read that reaches at least one selected account lists in
    `unresolved` each one for which Mail showed no mailboxes, so its missing
    messages are not taken for an empty answer. `mailbox` is `null`, or `INBOX`
    in a read of the inbox, which also lists an account that has mailboxes but
    no inbox. An account that only lacks another named mailbox is not listed.
    When no selected account could be read the call is `available: false` with a
    `reason`, and `unresolved` can be empty.
  - `all_mailboxes: true` reads every mailbox of the selected accounts in one
    call (with `mailbox` unset), merged newest first **inside the backend**, so
    the ordering is global rather than "whichever mailboxes were visited
    first", and deduped by `message_id` within each account unless
    `preserve_duplicates: true` is passed (a Gmail message in INBOX and
    under a label is one row; the same message in two accounts is two; with
    `preserve_duplicates: true`, distinct physical copies sharing a
    `message_id` within an account are all preserved). On macOS every mailbox the
    Envelope Index can place is read by one index query bounded by `limit`;
    the rest (all of them without Full Disk Access) go through Apple Events one
    mailbox at a time, smallest first when Mail's counts are known. No mailbox
    read starts once `timeout_ms` has elapsed (a read already running is
    itself bounded by `timeout_ms`), and after one read times out none
    starts, since Mail keeps working on the abandoned request. Every mailbox
    not read is listed in `unresolved` with a `reason` and `timed_out`
    (`true` when time ran out: retry later or with a larger `timeout_ms` or a
    `since` window). `unresolved` is omitted when nothing was skipped; when
    nothing could be read the call is `available: false`, and `unresolved`
    still names what was not read. When the Envelope Index is locked, no
    message is read through Apple Events, but one Apple Events walk of the
    mailbox names (no messages, bounded by the index's own 2 s or
    `timeout_ms` if lower) lists every mailbox (`timed_out: true`); if that
    walk does not finish, each requested account is listed with
    `mailbox: null`. When Mail reports it cannot list the accounts'
    mailboxes, each requested account is listed with `mailbox: null` too. In
    both whole-account cases, with `account_ids` empty there is no account to
    name and `unresolved` is empty. A walk that times out or fails outside a
    locked index is still an error, as before. On Microsoft Graph
    the read is `/me/messages` and each row's `mailbox` is its folder id.
    Every mailbox includes Sent, Drafts, Junk and Trash.
  - `timeout_ms` bounds each Mail.app Apple Events script the read runs
    (default 15,000; clamped to 1,000–120,000), the Envelope Index message
    query (never below its 2 s bound; a locked index still answers at about
    1 s), and on Graph the HTTP request.
    A Mail.app read that does not finish fails with error code `timeout`; a
    Graph request that times out is `available: false` with the reason. The
    `timeout` message still says Mail.app may stay busy; once Mail has
    answered earlier in the same process it no longer suggests checking
    automation permission, since a permission problem is then unlikely. With `include_body`, the index body
    budget is 10 s, less under a `timeout_ms` below 15 s.
  - On a Mac, `sender_auth` is judged after the read, so the call can run up
    to 500 ms past `timeout_ms`: the check always gets at least 500 ms, even
    when the read used the whole timeout. Rows it does not reach in that time
    are `unknown`. Graph reads have no such extension.
  - Rows come back newest first, and that ordering is **global, not per
    account**: rows from every matched account are merged into one date-ordered
    list before `limit` is applied, so `limit: 1` across two accounts that both
    hold the mailbox returns the newer of the two messages rather than
    whichever account the backend enumerated first. Equal `date_received` rows
    have a defined, stable tie-breaker order: Mail.app numeric message id
    (Envelope Index `ROWID`) descending, then `account_id`, `mailbox`, and
    opaque `id` descending; dateless rows sort last. `since` (inclusive lower
    bound, `date_received >= since`) and `until` (exclusive upper bound,
    `date_received < until`) form the half-open window `[since, until)` and
    are applied **before** `limit`, so adjacent periods tile without
    double-counting at the boundary and a narrow window still returns the
    newest `limit` matches. By default dateless rows are excluded when `since`
    or `until` is set; set `include_undated: true` to retain dateless rows
    alongside the dated window. When `include_body` returns a body that was cut
    off at the listing body cap, `body_truncated` is `true` (omitted when
    `false`). Passing `until < since` is rejected before any
    backend call.
  - For a dated Mail.app inbox or folder window starting after the Unix
    epoch, CAR also passes the lower bound directly to the Envelope Index.
    That lets SQLite seek to recent messages for both mailbox and label
    matches. The same whole-second comparison still governs filtering,
    ordering and cursor ties, including fractional timestamps.
  - **Pagination and explicit completeness**: `has_more` is always present
    (`false` when the listing is exhausted — including an exact-`limit` final
    page — and `true` whenever at least one additional matching row exists
    beyond this page). When `has_more` is `true`, `next_cursor` carries an
    opaque, integrity-protected continuation token (`mailcur:v2:`) bound to the
    query parameters (`account_ids`, `mailbox`, `all_mailboxes`, `since`,
    `until`, `include_undated`, `preserve_duplicates`, `shared_mailbox` and
    `search`) and authenticated with an HMAC-SHA256 tag
    under the local daemon key (`mail-cursor.key`); pass it back as `cursor`
    with the same query to walk the next page without dropping or duplicating
    rows across equal-timestamp boundaries. On the final page
    (`has_more: false`) and on unavailable listings, `next_cursor` is omitted.
    A malformed, oversized, tampered, altered, or legacy unsigned
    (`mailcur:v1:`) cursor, or one issued for a different query, key, or
    backend, fails closed (`-32602`) rather than silently skipping messages or
    restarting from page 1.
  - On macOS, a mailbox read (INBOX, and since Parslee-ai/car-releases#93 any
    filed mailbox) comes from Mail's read-only local **Envelope
    Index** (the store `mail.mailboxes` reads counts from): the index query
    reads INBOX membership through Mail's own indexes and fetches details for
    at most `limit` rows, and it never asks Mail.app to load the whole
    mailbox. Through Apple Events, Mail answers an INBOX read by loading the
    whole mailbox: a Gmail INBOX label inside a large All Mail outlasted the
    15 s bound. Gmail's INBOX label members are included, rows Mail has marked
    deleted are not, and rows can lag Mail's live state by a sync cycle. An
    account the index has no INBOX row for is read through Apple Events and
    merged newest-first; when the index is unreadable (no Full Disk Access,
    an older schema), the whole read uses Apple Events. An index that is
    locked or does not answer within its 2 s bound returns `available: false`
    with the reason instead, because the Apple Events fallback is the slow
    read this path replaces. With `include_body`, bodies are fetched only for
    the rows returned. Each is read from the copy of the message Mail keeps on
    disk (which needs Full Disk Access, as the index does). Mail itself is
    asked only for a row whose copy is missing, not fully downloaded, held
    twice under one id, unreadable (an encrypted message, for example), or
    whose Message-ID is not the row's: one lookup per such row, and no new
    lookup starts once a 10 s budget is spent. That budget covers every account's body lookups
    from the index together: each account's lookups get what the earlier
    accounts left. Rows for an account read through Apple Events get their
    bodies in that read, outside this budget. It is checked between lookups
    and cannot interrupt work already running, so a call can take the budget
    plus at most one lookup or one account/mailbox resolution already
    running (a script that starts resolves its account and mailbox through
    Apple Events before its first budget check), and a single slow step can
    still run to the 15 s bound. Bodies are
    best-effort: a row Mail cannot find by id, a row past the budget, a row
    whose lookup failed, or one whose Message-ID does not match the index row
    keeps `body: null`. A
    sender whose display name holds an RFC 5322 special other than `.` is rendered
    quoted (`"Doe, Jane" <jane@example.com>`), the form Mail's scripting
    `sender` is expected to use; that match is not verified live.
  - A filed mailbox is first resolved against Mail's own mailbox tree, by the
    same rules Apple Events use, and then placed on the index (Gmail's
    `[Gmail]/All Mail` is the `All Mail` Mail shows); rows are stamped with
    Mail's name for it. A mailbox the index has no row for, and every mailbox
    when the index is unreadable, is read through
    Apple Events: ordering uses an ID/date snapshot of the mailbox (or
    supported filed-mailbox date window), then reads details for at most
    `limit` candidates per account. This preserves newest-first results
    regardless of Mail's collection order without reading every message's
    details. An unreadable ordering snapshot returns `available: false`, never
    an arbitrary prefix reported as newest mail. So does a detail read that
    falls back to per-message reads and cannot get the page's message count
    (`Mail message count unreadable; retry the listing`), rather than
    returning no rows. On that fallback a subject or sender Mail returns no
    value for is `null`, not the text `"null"`.
  - A call Mail.app does not answer within the 15 s bound fails with an error
    saying Mail.app may stay busy: killing `osascript` does not cancel the
    Apple Event, so later Mail calls can also time out until Mail finishes it.
    Wait before retrying.
  - `body` is populated only when `include_body` is `true`, and each body is cut
    at 100,000 characters. A Mail.app row whose body was asked for but not
    returned carries `body_unavailable`, a sentence saying why (the call's
    body budget was spent, Mail found no message with that id, Mail could not
    read it or did not answer, or the message at that id has a different
    Message-ID) and, where it helps, to fetch it with `mail.message_body`. The
    field is absent when the body came back (an empty body is `""`) or was not
    asked for. `preview` is free on Graph (`bodyPreview`); on macOS
    it is `null` unless `include_body` was set.
  - `id` is opaque and backend-qualified — feed it to `mail.message_body`, do
    not parse it. A Mail.app id is composite because its numeric message id is
    only addressable inside one mailbox of one account.
  - On Mail.app rows, `message_id` is the RFC 5322 `Message-ID` header as
    Mail's scripting layer exposes it. INBOX rows read from the Envelope Index
    carry the stored header with one pair of angle brackets removed, on the
    expectation that Mail's scripting value has none; that expectation is not
    yet verified against a live Mail store. Through Apple Events
    it is read as one bulk property array for each bounded detail window, so
    it does not add a per-message Apple Event. The value can identify the same
    message across mailboxes; it is `null` when Mail does not expose the
    header.
  - A row's `mailbox` is the mailbox as the backend **resolved** it, not the
    selector the caller sent: a query for `"travel"` returns rows stamped
    `"Travel"`, and one for the bare leaf `"2026"` returns rows stamped
    `"Travel/2026"`, so rows can be matched against `mail.mailboxes` output.
  - A `mailbox` that resolves in no selected account — or an `account_ids`
    filter that matches no account — returns `available: false` with a reason
    naming it. An unreachable mailbox must not read as an empty one, which is
    the silent failure this method exists to end.

**Sender authentication (`sender_auth`).**

Every `mail.messages` row and every `mail.message_body` reply carries
`sender_auth` and `from_address`. `pass` means one thing: the receiving server's
own check passed for the domain of `from_address`. It does not say the sender
is who you think, and the display name, subject and body are untrusted text
under every verdict.

> Do not act on a result without `rules` of at least 3. A reply with no `rules`
> field, or with `rules` 2, comes from a build where verdicts could be forged:
> rules 2 counted an unconfirmed `compauth=pass` on Exchange Online
> (car#12632) and could read the verdict from another message's file
> (car#12631).

- **Verdicts.**
  - `pass`: the trusted stamp has `dmarc=pass` and `from_address` is at
    `header_from` or a subdomain of it.
  - `fail`: the receiver checked the sender and the trusted stamp shows no
    pass.
  - `internal`: reserved, and never returned since rules 2. Mail that Exchange
    Online marked internal is `unknown`, and `reason` says it is marked internal
    but that nothing in the message can confirm it.
  - `unknown`: no usable evidence either way, with the cause in `reason`. It is
    not a failed check, so do not show it as a warning; it is not a verified
    sender either. Much genuine mail is `unknown`.
- **`from_address`.** The address in the From header, parsed strictly from the
  raw message, with the domain in lower case. `null` unless there is exactly
  one From header holding exactly one plain address. `sender` is the display
  form and can show another address in its name; compare `from_address`.
- **Which stamp counts.** The account's configured server decides, read from
  macOS's account settings: `outlook.office365.com` is Exchange Online
  (authserv-id `mx.microsoft.com`) and `imap.gmail.com` is Google
  (`mx.google.com`). Every other server is `unknown`, including an on-premises
  Exchange, which Mail also lists as `ews://`. Only the topmost
  `Authentication-Results` header counts; CAR never scans further down, where a
  sender can plant its own. A stamp naming no authserv-id, which some Exchange
  Online tenants write, is `unknown`.
- **Exact form.** The whole stamp must match the text that receiver writes:
  the same results, properties, order and comments, with plain domains and
  addresses where the sender's text goes. Anything else is `unknown`, including
  a second `dmarc=` or `compauth=`, and any unexpected quote, bracket,
  parenthesis, backslash, `;` or folded line. A few genuine stamps with rare
  wording are `unknown` too.
- **Added by the receiver.** The headers from the top of the message down to
  the stamp must be exactly the ones that receiver writes, in its order, with
  each `Received` header in its exact form (the sending server's name in
  Google's entry hop is not checked, and neither verdict nor `reason` uses it).
  Google's entry hop, `by mx.google.com`, is just above its `Received-SPF` and
  stamp. Two headers Google adds to some mail, `X-Forwarded-Encrypted` and
  `X-Google-Smtp-Source`, are skipped. Exchange Online's
  `by *.outlook.office365.com` hop is just above its stamp, and its
  `Received-SPF` is right below. Mail that took another route inside the
  receiver is `unknown`.
- **ARC copy.** Both receivers repeat the stamp in an
  `ARC-Authentication-Results` header among those headers. `pass` and
  `fail` need that copy. Google's must be the same text; Exchange Online's must
  show the same `dmarc` result and domain. It has no `compauth`, so nothing
  Exchange writes confirms one. Exchange Online
  leaves the copy off some mail, which is `unknown`: it also leaves some
  outside mail unstamped, and a stamp the sender planted there could otherwise
  be taken for a real one.
- **Exchange Online.** `pass` and `fail` also need a `compauth` result, exactly
  one `X-MS-Exchange-Organization-AuthAs: Anonymous` header and exactly one
  `X-MS-Exchange-Organization-MessageDirectionality: Incoming` header.
  `compauth=pass` over any `dmarc` result but `pass` is `unknown`: over
  `none` or `bestguesspass` (shown as `other`) because the ARC copy cannot
  confirm it, and a stamp the sender planted on mail Exchange left unstamped
  could otherwise make a domain without DMARC pass; over `fail`, `temperror`
  or `permerror` because Exchange can report it for reasons of its own, such
  as a tenant's allow list.
- **The message's own file.** On Mail.app the verdict and `from_address` are
  read from the `.emlx` file only when its one `Message-ID` header is the one
  Mail's index holds for that row and the row is not deleted, the checks the
  body path makes before it uses the file. A `mail.message_body` reply gets a
  verdict only when the index shows the message in the account and mailbox its
  id names. Otherwise the verdict is `unknown` and `from_address` is `null`,
  even when Mail itself returns the body.
- **Mail marked internal.** An `X-MS-Exchange-Organization-AuthAs: Internal`
  header makes the message `unknown`. Exchange puts no ARC copy of the stamp on mail
  from inside the organization, and Microsoft does not say that Exchange Online
  always removes a planted header. Its Exchange team says such headers are
  ["typically stripped off"](https://techcommunity.microsoft.com/blog/exchange/demystifying-and-troubleshooting-hybrid-mail-flow-when-is-a-message-internal/1420838)
  when mail enters another organization, and that "a non-authenticated message
  received from external sources may be marked as Internal". Two connector
  settings can do it:
  [`CloudServicesMailEnabled`](https://learn.microsoft.com/en-us/powershell/module/exchange/set-inboundconnector),
  which turns `X-MS-Exchange-CrossPremises-*` headers into these, and
  `TreatMessagesAsInternal`.
- **`rules`.** The version of these trust rules, a constant in the CAR build
  and never read from the message. It goes up whenever a forgery is fixed or
  the rules change, so compare it with a minimum, not an exact value.
- **Fields.** Every field is always present. `authserv`, `dmarc` and
  `header_from` describe the trusted stamp and are `null` without one or
  where the message lacks Exchange's marks for outside mail. They can be set on
  an `unknown` (a pass for another domain, an unclear From header, or
  `compauth=pass` over a DMARC result that is not a pass), so decide on `verdict`, not on `dmarc`. `header_from` is the domain
  DMARC was evaluated for. Google reports the organizational domain, so on a
  `pass` it can be a parent of the `from_address` domain. A second check should
  accept the same domain, or a `from_address` domain ending in `.` plus
  `header_from`, and never the reverse. `dmarc` is one of `pass`, `fail`,
  `softfail`, `neutral`, `none`, `temperror`, `permerror`, `policy` or `other`.
  `reason` is written by CAR and never repeats text from the message.
- **Limits.** CAR reads the headers as stored; it never verifies an
  `ARC-Seal`. `pass` relies on the receiver putting its own full set of headers
  above mail from outside: if it ever delivered such mail with only its first
  few, a sender could plant the rest, ARC copy included. The receiver whose
  stamp counts is the one configured for the account that holds the copy. A
  message that reached a Gmail or Exchange Online account without that
  receiver's own headers on top (copied from another account by a Mail.app
  drag or rule, imported from an mbox or `.eml` file, or appended by another
  client over IMAP or EWS) can carry a whole header block its sender wrote,
  Exchange's `AuthAs` and directionality marks included, and read as `pass`.
  Normal SMTP delivery cannot produce such a message.
- **How Mail.app is read.** CAR finds the message's own mailbox in Mail's
  Envelope Index (for a Gmail label that is All Mail), then reads only the
  header block of Mail's raw `.emlx` copy under `~/Library/Mail`, which needs
  the same Full Disk Access as the index. A listing makes one index query and
  one account-settings query for all its rows, within the read's `timeout_ms`
  (at least half a second is always left for them).
- **Microsoft Graph** rows and bodies are `unknown` for
  now: CAR has not yet verified that Graph's `internetMessageHeaders` keeps
  header order and carries Exchange's `AuthAs` header.

#### `mail.message_body`
- **Params**: `{ message_id: string }` — an `id` from a `mail.messages` row
- **Returns**: `{ available, backend, reason?, id, content_type: "text" | "html",
  body: string | null, new_text?: string, truncated: boolean, sender: string |
  null, subject: string | null, mailbox: string | null, from_address:
  string | null, sender_auth: SenderAuth }`. `new_text` is the part of a text body above the earlier mail
  it quotes. CAR recognises English `On … wrote:` lines, `Original Message`
  dividers, Outlook's `From:`/`Sent:`/`Subject:` block and a closing run of
  `>` lines; it is omitted when none is found or the reply is written between
  quoted lines, so use `body` then. `sender`,
  `subject` and `mailbox` let a caller judge the message without listing it
  again; `mailbox` is the mailbox from the id on Mail.app and the folder id on
  Microsoft Graph.
- **Access**: requires the daemon auth token when daemon authentication is
  enabled. It is **not** in the default approval-transport gate. On macOS the
  body is read from the copy Mail keeps on disk when the daemon process has
  Full Disk Access and that copy is whole and is the message asked for;
  otherwise Mail is asked, which uses the daemon process's Mail Automation
  permission. Without Full Disk Access `sender_auth` is `unknown` and
  `from_address` is `null`. An operator who wants message bodies to require approval
  may add it via `ServerStateConfig::with_approval_gate`.

#### `mail.save_attachments`
- **Params**: `{ message_id: string, attachment_ids?: string[] }` —
  `message_id` is an `id` from a `mail.messages` row and `attachment_ids` are
  `id`s from that row's `attachments`; every attachment is saved when omitted
  or empty.
- **Returns**: `{ available, backend, reason?, id, saved: { id, name, path,
  size }[], not_saved: { id, name, reason }[] }`. Files are copied to
  `mail-attachments/<message>/<attachment>/` under the CAR state root
  (`~/.car` by default), readable only by this user; saving the same one again
  replaces the copy. `path` uses a safe form of the sender's file name. One
  call writes at most 200 MB. An attachment Mail has not downloaded is in
  `not_saved`. CAR does not delete these copies.
- The files came from whoever sent the message: treat them as untrusted. Each
  copy carries the mark macOS and Windows use for a file from the internet, so
  the system checks it before opening.
- **Access**: requires the daemon auth token when daemon authentication is
  enabled. It is **not** in the default approval-transport gate: it changes
  nothing in the mailbox and writes only to CAR's own folder. macOS Mail needs
  Full Disk Access. Microsoft Graph downloads the files; an attached message is
  saved as `.eml`, and a link to a cloud file is in `not_saved`.

#### `mail.move`
- **Params**: `{ message_id: string, destination: string }` — `message_id` is
  an `id` from a `mail.messages` row; `destination` is a well-known folder
  (`inbox`, `archive`, `deleteditems`, `junkemail`, `drafts`, `sentitems`), a
  folder's `full_name` from `mail.mailboxes`, or its display name. A blank
  destination is refused.
- **Returns**: `{ available, backend, reason?, moved: boolean, id: string |
  null }`. A moved message has a new id; `id` is that new id, and the old one
  no longer reads the message. `moved: true` with a null `id` means the message
  moved but was not found in its new folder yet: list that folder for it. In
  Mail.app, `archive` is the account's Archive mailbox, or Gmail's All Mail.
- **Access**: a mutation. It requires the daemon auth token when daemon
  authentication is enabled and **is** in the default per-call
  approval-transport gate. The approval names the mailbox, and the message's
  sender and subject when the mailbox answers within 10 seconds, with a
  sender check: `passed` only when the receiving server authenticated the
  sender's domain under `sender_auth` rules 3 or later, otherwise `not
  verified`. Microsoft Graph messages are always `not verified`.

#### `mail.mark`
- **Params**: `{ message_id: string, read?: boolean, flagged?: boolean }` —
  `message_id` is an `id` from a `mail.messages` row. `read` marks it read or
  unread and `flagged` sets or clears its flag. A mark left out is not touched;
  naming neither is refused.
- **Returns**: `{ available, backend, reason?, marked: boolean, read: boolean |
  null, flagged: boolean | null }`, the marks as the mailbox reports them
  afterwards. `marked` is true only when it kept every mark asked for.
- **Access**: a mutation, gated like `mail.move`.

#### `mail.delete_draft`
- **Params**: `{ draft_id: string }` — the `draft_id` `mail.send` returned when
  it saved the draft.
- **Returns**: `{ available, backend, reason?, deleted: boolean }`. CAR deletes
  only a draft it has a record of saving and that still reads as it was saved:
  same recipients, subject, text and files. Otherwise `deleted` is `false` and
  `reason` starts with `draft_unknown:`, `draft_changed:` (a person edited it),
  `draft_gone:` (it was sent, edited or deleted) or `draft_unreadable:`. A draft
  that was deleted is in the account's Trash or Deleted Items.
- CAR keeps its record in `mail-drafts` under its state root, on the device that
  saved the draft: the recipients, subject and a fingerprint of the rest, never
  the text. It keeps the newest 500.
- **Access**: a mutation, gated like `mail.move`. The approval names the
  account, recipients and subject.

#### `mail.categorize`
- **Params**: `{ message_id: string, categories: string[] }` — replaces the
  message's categories; an empty list clears them. A blank name is refused.
  Names need not already be in the mailbox's category list.
- **Returns**: `{ available, backend, reason?, categorized: boolean,
  categories: string[] }`, the categories Graph reports afterwards.
- **Access**: a mutation. It requires the daemon auth token when daemon
  authentication is enabled and **is** in the default per-call
  approval-transport gate. Microsoft Graph only: on macOS, the messages of a
  connected Outlook account. A Mail.app message is refused with an
  `unavailable` error, because Apple Mail has no categories.

#### `mail.send`
- **Native reply** on macOS accepts `{ reply: { message_id, mailbox, request } }` as the entire parameter object. Use the original row’s opaque `id` and resolved `mailbox` from `mail.messages`. Supply the approved send parameters below in `request` with the same account and empty Bcc; `draft_only: true` saves the reply as a draft instead (see **Native reply drafts and reply-all** below). Older daemons reject this envelope. Never retry a reply as a new composition.
- **Params**: `{ account_id: string, to: string[], cc?: string[], bcc?: string[], subject: string, body: string, draft_only?: bool, attachments?: string[], replaces_draft?: string }`. `draft_only: true` saves a draft in `account_id`'s Drafts instead of sending. For a new message on Mail.app, `account_id` may also be an account's address or name, and an exact id always wins; the same rule applies to `account_ids` in the read methods. A native reply takes the id only. `attachments` are files to attach to the draft or the send, new message or native reply. Stage each first in the attachment outbox, `outbox` under the CAR state root (`~/.car/outbox` by default; CAR creates it owner-only), and pass its absolute path. A path that is not absolute, is a symlink or a directory, resolves outside the outbox (`..` or a symlinked folder included), or is named like a credential (`id_rsa`, `*.pem`, `*.key`, `.env`, a keychain), or more than 10 files or 20 MB in all, refuses the whole call before Mail is asked (`available: false`, `sent: false`, an `attachment_refused: …` reason). On Microsoft Graph attachments go as `fileAttachment`s, at most about 4 MB for the text and files together (the encoded request must fit Graph's 4 MB limit). On Mail.app a message on which Mail does not list every file is neither sent nor saved (`attachment_failed: …`); a draft Mail saved but then lists short of its files is reported the same way, and its reason says to delete it from Drafts. The approval for `mail.send` carries the full attachment list in `details.attachments`, beside the capped `params_preview`; a list that cannot be shown whole (not a list of paths, more than 10, or a path with a control character) is refused before approval.
- **Native reply drafts and reply-all**: the reply envelope takes `reply_all?: bool` (default `false`) to reply to everyone on the original, and honours `request.draft_only`: the reply is created, its text placed above the quoted original (Mail's own quote when Mail has filled the reply in, otherwise one CAR builds from the original's sender, date and text), attachments added, and it is saved to the account's Drafts without a send, refused with `drafts_unavailable: …` when Mail lists Drafts mailboxes for other accounts but none for this one. Its `to` and `cc` replace Mail's recipients as before; only a reply-all draft with both empty keeps the recipients Mail's reply-all chose, since a send must name who it goes to. Example: `{ "reply": { "message_id": "<id from mail.messages>", "mailbox": "INBOX", "reply_all": true, "request": { "account_id": "<account>", "to": [], "subject": "Re: Planning", "body": "Invitation attached.", "draft_only": true, "attachments": ["/Users/<you>/.car/outbox/invite.ics"] } } }`.
- **Changing a saved draft**: a saved draft's result carries `draft_id`. Pass it as `replaces_draft`, with `draft_only: true` and the complete new message (for a reply, inside `request`), to put a new draft in its place. CAR saves the new draft first and then deletes the old one; `replaced_draft: false` means the old one is still there too. If a person has edited, sent or deleted the old draft, nothing is saved and `reason` starts with `draft_changed:` or `draft_gone:`. `account_id` must be the one the old draft was saved with (`draft_other_account:`). The approval names the draft that is deleted, and a `replaces_draft` CAR has no record of is refused before anyone is asked. No `draft_id` means CAR could not find the draft it had just saved. `mail.delete_draft` deletes one.
- **Replies on Microsoft Graph** use the same envelope, with the row's `id` and the account's id; `mailbox` is not used. Outlook makes the reply, so it stays in its thread with the original quoted below the new text. A reply that could not be completed is deleted from Drafts and not sent. Replying from a shared mailbox is refused.
- **Returns**: `{ available: bool, backend: string, reason?: string, sent: bool, message_id: string | null, delivery?: "confirmed" | "unconfirmed" | "unverified", queued?: bool, draft_id?: string, replaced_draft?: bool }`. `sent: false` with a `reason` (e.g. `sender_override_failed: …` or `drafts_unavailable: …`, each saying what to change in Mail's account settings) when Mail will not use `account_id`'s address, or (for a draft) reports that account turned off or lists Drafts mailboxes for other accounts but none for it (when Mail cannot say, the draft goes ahead); nothing is sent or drafted from another account. On Mail.app, Mail can leave an autosaved copy of the message in Drafts: usually empty, or with the message if Mail moved the sender while it was being filled in (beside a saved draft, or after a refusal); CAR doesn't remove it. The outgoing message Mail creates for the call stays in Mail's (invisible) outgoing list until Mail quits. On Mail.app a send Mail accepts is `sent: true` only once a new message with its subject and To addresses shows up in the Outbox (read through Mail) or in the sending account's Sent (read through Mail's Envelope Index, which needs Full Disk Access); CAR looks every 5 s after each look ends, for 120 s. A send that shows up is `delivery: "confirmed"`. For these results, `queued: true` means only Outbox matched and `queued: false` means Sent matched. Older daemons omit this field, leaving the location unknown. Neither observation establishes recipient delivery. If the last look read Sent and the message was not there, `sent: false`, `delivery: "unconfirmed"` and a `send_unconfirmed:` reason: it may still go out, so check Outbox and Sent before sending it again. If Sent could not be read, `sent: false`, `delivery: "unverified"` and a `send_unverified:` reason: CAR could not check, so check Sent before sending it again. Every look after the send reads only the account Mail sent from; when Mail does not say which, the send is `unverified`. When the Envelope Index cannot be read before the send, only the Outbox is looked at, for 15 s, and a send not seen there is `unverified`. `delivery` is absent for a draft, a refused send and other backends. The call can take up to about 3 minutes after approval; the daemon client waits 300 s for it, and the daemon allows it at least 210 s.
- **Access**: this is a mutation, not a read. It requires the daemon auth token
  when daemon authentication is enabled, **is** in the default per-call
  approval-transport gate unless it only saves a new draft (`draft_only: true`
  without `replaces_draft`), and on macOS uses the daemon process's Mail
  Automation permission. It does not require Full Disk Access to send; without
  it a send that does not show up in the Outbox is `send_unverified`.
- **Approval lifetime**. The person has five minutes to answer. The connection stays responsive during the wait. One
  gated `mail.send` can be active on the connection. A second gated call, changed
  authority, refusal or approval timeout returns `-32003` before Mail dispatch.
  The error includes `data.method` set to `mail.send`, `data.reason` set to
  `approval_gate` and `data.dispatched` set to `false`.
  A disconnected or expired wait leaves a closed row in `host.approvals`. The
  daemon records the lifecycle reason separately from a person's decision.
  A transport error by itself cannot establish whether Mail ran. Check the
  outcome before considering another attempt.


{% endraw %}
