---
name: car-usage
description: Chart AI coding subscription usage, headroom, rate limits, reset times and stale or offline readings across an owner's CAR devices. Use for Claude Code, Antigravity, Codex and other tracked accounts.
---

Call the read-only MCP tool `fleet_usage` with no arguments. If unavailable, run
`car accounts usage --fleet`. Both return schema 1. If refused, report the refusal.
Never ask for credentials, read token files, start a login, spend a reset or upload data.

For a terminal dashboard, run `car accounts usage --fleet --chart`. Preserve the
fixed-width output. With MCP alone, render the same two charts as follows.

## Draw the live dashboard

1. Lead with the tightest fresh window, the next known reset in the user's time zone
   and the number of devices reporting. Flag missing personal sync and offline devices.
2. Group by device, source and opaque account. Name openai as Codex and anthropic
   as Claude Code. Keep native observations separate from enrolled accounts.
   Render every window, including model lanes. For unknown durations use its ordinal.
3. Draw a 20-cell horizontal chart per window. Each filled block represents five
   percentage points used. Print exact reported usage and remaining percentage
   beside it. Mark headroom below 10% with ! and zero with EXHAUSTED.
4. Draw a second chart sorted by future reset time, with the next 24 hours as
   a horizontal axis. Put later resets in a dated list. Include banked resets
   separately. Never infer a reset time from window duration.
5. End with coverage gaps and the observation age. Mark benched, unverified and
   needs-login rows. Never sum overlapping windows, seats or devices. Never
   recommend dispatch based on an unverified reading.

Example layout with illustrative numbers only

```text
DEVICE     ACCOUNT        WINDOW   USED                  USED    LEFT
Studio     Claude · 1842  5h       ██████████████████░░  92%      8% !
                          weekly   ██████░░░░░░░░░░░░░░  30%     70%
Laptop     Codex · 9031   5h       ── stale ──                    unknown

RESETS                     now      +6h      +12h     +18h     +24h
Claude · 1842  5h           ├──◆──────┼────────┼────────┼────────┤  14:30
```

Use Unix seconds. Treat offline devices, stale windows, future observations,
observations over five minutes old, elapsed resets and null headroom as unknown.
An empty window list is unavailable. Never convert missing values to zero.
Refresh by calling the tool again. A snapshot alone cannot show a historical trend.
