{% raw %}
# The CAR assistant (`car do`)

> Describes CAR **0.86.0**. Check yours with `car --version`; if it
> differs, prefer `car help <command>` on your own binary over this page.

CAR ships with a general-purpose agent that works out of the box: no tools to
register, no proposal schema to write. Point it at a task and it uses files, a
real shell, the web, image/speech/music/video generation, browser control,
Microsoft 365, and a durable memory graph to get it done.

```
car do "generate a 20-second commercial for a cold-brew coffee brand called Wanderlust Roasters, with a voiceover and music"
```

This is a different thing from the `CarRuntime` / `register_tool` / proposal
pattern in [SPEC.md](./SPEC.md) and [GUIDE.md](./GUIDE.md). Those docs are for
*building an agent on CAR* — you supply the tools, CAR supplies the DAG
executor, validator, and policy engine. `car do` is a finished agent CAR
already built that way: its tools are `car-server-core`'s own
`GeneralExecutor` plus a set of host-side delegates, driven through the same
`Runtime` (validator → policy → permission tiers → event log) any embedder
gets. If you want to write your own tools, read SPEC/GUIDE. If you want an
agent that already has real ones, this is it.

## Three ways to run it

```
car do "<goal>"     # one-shot: run to a terminal outcome, print it, exit
car do              # interactive REPL — multi-turn, in one process
car do --serve      # supervised, conversational agent for CarHost / agents.chat
```

`car do --serve` is what CarHost auto-starts: on daemon boot it registers
itself as agent id `parslee-core` (`car-assistant` is kept as a compatibility
alias for older clients) with `auto_start: true`, so a fresh CAR install has a
working conversational agent with no separate install step. Nothing else in
this document changes between the three modes — they share one system prompt,
one tool set, and one loop; they differ only in how a turn starts and how
output is delivered.

**Your repository's rules.** Run `car do` anywhere inside a Git repository and the
assistant is given the `AGENTS.md` and `CLAUDE.md` at the repository's root, those
Git tracks in its subfolders (each applying only under its own folder), and a list
of the skills in `.claude/skills`. They take at most about an eighth of the model's
context window. A file that does not fit is cut short, and the assistant is told to
read the rest before it edits what the file covers. These rules never outrank what
you ask for, a policy or an approval. They are read when the session starts, so
restart `car do` after you change them. A chat in the CAR app gets them when its folder
is in a repository, and reads them again for each message.

**One conversation, any of the three.** A chat answered by `car do --serve`,
such as one in the CAR app or from your phone, is saved like any `car do`
session. Continue it with `car do --resume <chat id or session id>` or
`car acp serve`, and what you add there is in the chat the next time you write
to it. Two programs can't answer in one chat at once: the second is told which
one has it open. If CAR stops while it is answering, the next message is
answered and nothing that already ran runs again. A call that was still waiting
for your approval is closed without running.

These chats are saved as readable files on this computer, in your own CAR folder
(`<CAR_HOME>/harness`, normally `~/.car/harness`), also when you are signed in to
Parslee. What CAR syncs through Parslee stays encrypted. Chats with an
organization's agent, and answers in shared rooms, are not saved there.

**Deleting a chat.** Deleting a chat in the CAR app deletes this saved session,
its subagents' sessions and the copy CAR's background service keeps for the
assistant and syncs, then moves the app's own file and the chat's entries in
Work to the Trash. From a terminal,
`car sessions delete <chat id or session id>` deletes the same saved copies.
If you turned on searching past sessions, a search index that held the chat goes
too, and CAR builds it again at the next search.
There is no undo. A chat put back from the Trash can be read and
continued from its messages, but the assistant starts it over without the
details of what it did. A chat that another CAR program has open is not deleted,
and you are told which program has it. If something can't be removed, you are
told what is left.

What deleting a chat does not do at once, or at all:

- **Your other computers** delete their copy the next time they sync. Anything
  added to the chat there before that is deleted too. A computer with an older
  CAR can keep its readable file until you update CAR there.
- **Encrypted older versions** stay in CAR's sync log, on your computers and at
  Parslee, until every computer you sync has confirmed the delete and CAR next
  cleans up that log. A computer that is switched off can delay that. The app
  says so before you delete, and tells you afterwards if something is stopping
  the cleanup. If you use a sync passphrase without signing in to Parslee, CAR
  never cleans the log, so the encrypted versions stay, and you are told. Without
  encryption, the text is removed from the log at once.
- **Very large chats saved in pieces by an older CAR.** If another computer was
  offline and added pieces after the delete, those pieces stay in the encrypted
  sync log on your computers, also after a cleanup. The chat can't be opened and
  its text isn't in any readable file, but your computers still hold the key to
  those pieces.
- **A log CAR no longer uses**, such as one kept under an earlier identity of
  this computer, is not changed. If the chat's text can be read in it, you are
  told where it is. If it is encrypted, CAR can't tell, and says nothing.
- **Copies from before this version.** CAR now remembers every copy a chat
  made. An older chat can have one more in the sync log that CAR can't match to
  it, and the app says so before you delete.
- **An assistant that is running** starts clean at the next message to that
  chat. Until then, or until it stops, the old text can still be in its working
  memory. It isn't sent to a model or saved again.
- **Forks, exports and duplicates** are separate and stay. So do your project
  files, and a separate checkout the chat worked in.
- **Approvals you gave in the chat** go with it, so a later `car audit export`
  no longer has them. An export you made before keeps them.
- **What CAR keeps for other reasons** stays: things the assistant remembered,
  its record of the tools it ran (`<CAR_HOME>/journals` and `trajectories`,
  which can include what a command was given, and which the assistant can still
  look things up in), answers you asked it to remember for the chat's
  permissions, and usage data
  (`<CAR_HOME>/experience`, and what was already sent to Parslee), which can
  include what was said. `car telemetry delete --all` deletes the usage data, and
  `car telemetry off` stops recording it. Claude Code and Codex keep their own
  copies of the chats you have with them.

Full flag reference (`--local`, `--full-access`, `--until`, `--json`, …) is in
[CLI.md](./CLI.md#car-do).

## Execution posture: sandboxed by default

Unless you pass `--local`, `car do` binds a hardened Docker sandbox before
running anything:

- Container image `python:3.11` by default (override with `--image`) — the
  full (non-slim) image, so git/gcc/make/curl are present without network
  access to fetch them. Tools installed on your computer, such as `bun`, are
  not in it. When a command isn't found there, `car do` names the tool and the
  image, and `--json` lists it in `sandbox.missing_tools`. To give a run the
  tool, use `--image` with an image that has it,
  [`--local-confined`](#your-macs-own-tools-confined---local-confined), or
  `--local`.
- `--network none`: file writes and shell execute **inside** the container;
  network tools (`http_request`, `web_search`, browser control) run from the
  **host**, because the container can't reach the network at all.
- If Docker isn't available, `car do` does not silently drop the sandbox — it
  falls back to the local host with every write and shell call gated behind
  human approval (see below), and tells the model why in the environment
  description.
- `--local` skips the sandbox and runs directly against your filesystem.
  `-y` / `--full-access` lifts the local-host approval gate, with
  [one exception](#approvals-what-it-may-do-without-asking).
- `--mode read_only` starts a session that can read, search and plan and
  changes nothing (see [Permission mode](#permission-mode)).

### Your Mac's own tools, confined (`--local-confined`)

`car do --local-confined "run the tests and fix what fails"` uses the tools
installed on your Mac, such as `bun`, in a confined shell instead of the
container. You choose it for each run, and it works with `--json`, `-p` and
`--until`. The container stays the default.

**Commands run without asking, and they can read far more than in the
container. What they print goes to the model you are using.**

| | Container (default) | `--local-confined` |
|---|---|---|
| Commands can read | The mounted folder or repository | A script or program can read most files this account can read, except sign-in files and CAR's own data. CAR refuses `cat`, `grep`, `ls`, `cp` and similar commands on paths outside the repository |
| Commands can write | The mounted folder, including `.git` | The repository and private temporary folders; not Git data, hooks or `.car` |
| Commands can reach | No network | No network, not even services on this Mac, whatever `car code` trusts |
| File tools can reach | The mounted folder | The repository folder |
| Web, browser, mail, message, app, connector and memory tools | Available | Turned off, whatever you allowed before |
| Helpers started with `delegate` | Every tool the run has | The file tools, the calculator and this run's event log; no commands |

- **Refusing `cat` on an outside path is a guard, not a limit.** CAR does not
  check what a script or program does once it runs, so treat your files as
  readable.
- A program written inline is refused, as in `python3 -c`, `node -e` or `sh -c`.
  Put it in a file in the repository and run that. Ordinary commands such as
  `cargo test`, `bun test` and `python3 test.py` run as usual.
- A test that starts its own server, or calls one on this Mac, fails. The
  result says that the missing network may be why.
- No approval lets a command leave the confined shell.
- It needs macOS and a Git repository. If CAR cannot confine the folder, the run
  stops before it starts; it never falls back to an unconfined shell.
- A run that a supervised agent starts cannot use it. **CAR cannot tell who
  typed the flag**, so a coding session that can run `car do` can also pass it.
- A session that ever used the flag can only be resumed or forked with it, in
  every CAR app, because its history can hold text from any file on your Mac.
  Without the flag nothing starts; start a new session instead. CAR versions
  from before this flag don't know about the limit, so don't open such a
  session with one.
- Its text stays out of everything CAR keeps for later: it isn't recorded for
  telemetry, CAR learns no commands from it, and the list of
  delegated work shows that it ran but not what was asked or answered. It also
  can't continue an older run by its `run-…` ID, because those can sync to your
  other computers.
- Outcome contracts (`/mode edit <check>`) are off in such a session. Use
  `--until`, which runs its check in the confined shell. If the session agreed
  a check before, CAR says that it did not run it, and the check does not
  decide whether the run succeeded.
- Full access is off too. CAR refuses `/mode full_access` when you type it, and
  says why.
- Only the ways out that CAR knows about are blocked. Other macOS services may
  still act on a command's request, so use the container for work you don't
  trust.

In every posture, execution goes through the runtime's admission gates before
anything runs: a **static verification gate** (tool exists, parameters are
well-formed) and an **information-flow gate**, installed by default. The
information-flow gate refuses a proposal in which confidential local data
(files, recalled memories) flows into an outbound tool like `web_search`
within that same proposal. `car do` proposes one action at a time, so a read
in one step and a search in the next are separate proposals, and the gate
decides nothing for `car do` today. It is a check on multi-action proposals,
not a block on what the assistant sends out.

## What it can actually do

Every capability below is a real tool the model can call — read the parameter
names straight out of the source, not paraphrased. Several groups are
**conditionally advertised**: a tool never appears in the model's tool list
(and so never appears in the system prompt, since the prompt doesn't
re-enumerate tools — it points the model at the defs) on a host that can't run
it. That's deliberate: a tool that would only ever return an error is worse
than no tool.

### Files, shell, and planning — always available

| Tool | Parameters |
|---|---|
| `read_file` | `path`, `offset?`, `limit?` |
| `list_dir` | `path` |
| `find_files` | `pattern` (glob, `**` spans directories), `path?` (default `.`), `max_results?` (default 1000) |
| `grep_files` | `pattern` (regex), `path?` (default `.`), `max_results?` (default 50) |
| `write_file` | `path`, `content`, `append?` — overwriting or appending to an existing file requires you to have read its full current content earlier in the session (read-before-write guard); creating a new file needs no prior read |
| `edit_file` | `path`, `old_text`, `new_text`, `replace_all?` — same read-before-edit guard; `old_text` must match exactly one place unless `replace_all: true` |
| `calculate` | `expression` (`^` for exponentiation, plus `+ - * / %`, parentheses, `sqrt`/`sin`/`ln`/…) — pure, no substrate access |
| `shell` | `command`, `timeout_secs?` (default 120, max 600) |
| `todo_write` | `items: [{text, status?: "open"\|"done"\|"dropped"}]` — replaces the whole checklist each call; it's live state that survives history compaction, not a transcript entry |
| `events_query` | `kinds?`, `action_id?`, `limit?` — queries this run's own append-only event log: what you already tried, what failed. Advertised whenever a run has a bound event log (every `car do` invocation) |

`write_file`, `edit_file`, and `shell` auto-run inside the sandbox or, with
[one exception](#approvals-what-it-may-do-without-asking) for `shell`, under
`--full-access`; on the local host without `--full-access` they need approval
(see [Approvals](#approvals-what-it-may-do-without-asking)).

### Web and delegated work — approval-gated by default

| Tool | Parameters |
|---|---|
| `http_request` | `url`, `method?`, `headers?`, `body?`, `timeout_secs?` (default 30, max 120) |
| `web_search` | `query`, `max_results?` |
| `m365_task` | `task`, `conversation_id?` — delegates to the Microsoft 365 connector (email, calendar, contacts, HubSpot CRM, meetings) over one chat call. Mutating actions (send mail, create an event) come back **drafted for approval**, never executed silently. When the M365 service itself fails the task, the result has `ok: false`, an `error`, and the code to quote to support in `support_code`. Advertised only with a Parslee session (`car auth login`) |

These self-declare `"tier": "full_access"`, so — unlike file/shell — they need
approval even *inside* the sandbox unless the session was started with
`--full-access`. Network egress crosses the sandbox boundary; the container
walls it off from the filesystem, but not from the approval gate.

### Memory

| Tool | Parameters |
|---|---|
| `remember` | `subject`, `body`, `kind?: "fact"\|"preference"\|"procedure"` (full_access, gated) |
| `recall` | `query` (no declared tier — never gated) |

See [Memory](#memory-what-actually-persists) below for what this backs and
what it explicitly does not.

### Creative and media generation

The capability a text-only coding agent structurally does not have. Two tiers:
local models (fast, always-available-if-installed) and hosted media tools
(slower, needs `car auth login`, materially higher quality on some axes).

**Local (`full_access` tier — approval is required unless the run uses
`--full-access`), advertised only when the matching local model is installed.**
These generators run through the host process even during a sandboxed session,
so their artifact writes cross the sandbox boundary:

| Tool | Parameters |
|---|---|
| `generate_image` | `prompt`, `output_path?`, `reference_paths?` (pictures to edit, or whose person, product or place to keep; local drafts only, and more than the local model takes is refused with the limit), `aspect?: "16:9"\|"9:16"\|"1:1"` (896x512, 512x896 or 512x512, the sizes of a local draft clip; 1536x864, 864x1536 or 1024x1024 from the gateway) or `width?` (default 896) and `height?` (default 512), `quality?: "draft"\|"medium"\|"high"` (default draft: free on a local image model; without one, and always for medium and high, it renders on the Parslee gateway and is billed), `seed?` (local only). With references and no size, the result keeps the first picture's shape. CAR picks a local model that can do the request, an installed one first, then one whose licence allows commercial use, then by the catalog's rank. `model_reason` and `license` in the result say which and on what terms. A result never replaces a picture it is made from. When a model is installed but its image runtime is not the version CAR uses, a draft is refused with the command that sets it up, not billed |
| `generate_speech` | `text`, `output_path?`, `voice?` (a preset voice id), `speed?` (0.5 to 2.0), `voice_description?` (a voice in words), `reference_audio_path?` with `reference_transcript` and `speaker_agreed: true` (copies a voice) — runs on this computer's own voice models at no charge. CAR picks the first installed model that can use every control in the call; a control no installed model can use is refused by name, saying which models can use what. With the built-in models, Kokoro takes `voice` and `speed` and Qwen3-TTS copies a voice; none takes `voice_description` yet. Copying a voice needs a clip inside the working folder, the exact words spoken in it, and a statement in the call that the speaker agreed. Use it only for a voice you have the right to use. If the local models fail, or none can use the controls and the paid voice can (it takes `voice`), CAR can use a paid voice only when a person allows the charge, and never when the project sets `speech_allow_remote_fallback = false`. The result gives `duration_seconds`, `model_used`, the `route` (`local` or `remote`) and `route_reason` |
| `generate_video` | `prompt`, `image_path?` (omit for text-to-video, supply to animate a still), `end_image_path?` (a still the clip ends on, with or without `image_path`; local only), `duration_seconds?` (default 5), `resolution?: "draft"\|"hd"` (draft is 896x512 and the default; hd is 1280x704 locally), `aspect?: "16:9"\|"9:16"\|"1:1"`, `provider?: "local"\|"veo"\|"kling"\|"ltx"`, `seed?`, `output_path?` (must end in `.mp4`) — advertised when a local video model is installed **or** a Parslee session exists. It renders on the local model at no charge when the request fits it (a draft of at most 20 s or an `hd` clip of at most 10 s, with no Studio provider named) and renders remotely, billed, when the request asks for a longer clip or a named Studio provider, or when no local model is installed. `provider: "local"` keeps the clip on this Mac: it renders on the local model or is refused with the reason, and is never sent anywhere or billed. A remote clip goes to the Parslee gateway when the gateway publishes a price for exactly that clip (text-to-video, 16:9 or 9:16, at a length it lists), and to Parslee Studio otherwise. The gateway's charge comes back as `charge_usd`; it is null for Studio, which reports none. A failed local render is never re-sent to Studio by itself; the error says how to ask for Studio. When this Mac has too little free memory, the error names the longest and largest clip that would fit now, by the same check that refused it; a draft of up to 5 seconds needs about 8 GB less than any longer or larger clip. When the limit is the model memory budget instead, it names the budget. `negative_prompt`, `audio_guidance` and `audio_path` are refused with the reason: the pipeline this tool uses reads none of them. Lay sound under a clip with `assemble_video`. Studio renders 16:9 only, so a 9:16 or 1:1 request it would have to take is refused; Studio's provider picks the exact size, and neither remote route takes `seed` (the result lists it under `dropped`). A 4-second local draft took 2 minutes with LTX 2.5 and 3 with LTX 2.3 on a busy M5 Max (896x512, 97 frames), using the model's distilled weights; the first draft fetches them when they are not installed, and without them a draft can take most of an hour; a Studio clip takes 1–4 minutes. The result names the `route` (`local`, `gateway` or `studio`), the `route_reason`, the model and the clip's `width`/`height` (for a remote clip, the size ffmpeg measured), plus `checks`: ffmpeg's verdict, from a strict decode pass (`-xerror`), that the clip decodes, its video runs as long as asked, has the asked size and is not mostly black (a clip that holds still is a warning). A clip that fails is not written to `output_path`. If it still plays, it is kept beside it as `<name>.rejected.mp4` and the error names it, so a billed or long render is not lost; a clip that does not decode is discarded. A failed local clip is reported with how to ask for Studio, and a failed remote clip is reported as billed. A Studio clip whose length differs from the request comes back with a `warnings` entry; a gateway clip of another length or shape than it was priced for fails the checks. Without ffmpeg the request is refused before anything renders or is billed. Image-to-video repaints every frame, so it warps fine text/UI in the source image |
| `assemble_video` | `shots` (1–60, in playing order; each a path or an object, below), `voiceover_path?`, `music_path?`, `music_volume?` (above 0, up to 1, default 0.25), `music_fade_in?` (default 0.5 s), `music_fade_out?` (default 1.5 s), `fade_in?` (picture, default 0), `fade_out?` (picture, default 0.5 s), `captions?` (a list of `text`, `start`, `end`), `output_path?` (default `assets/film.mp4`, must end in `.mp4`) — advertised with `generate_video`. Cuts clips, stills and title cards into one MP4 on this Mac with ffmpeg at no charge, at 24 fps in the first clip's size (the first still's, up to 1920 px, when there is no clip). A plain list of paths works. A shot object takes `path`, `start` and `length` (trim, in seconds), `dissolve` (seconds of cross-dissolve from the shot before, up to 3; the two shots overlap, so the film is that much shorter), `sound_volume` (0–1, keeps the clip's own sound; left out by default), `title`, `title_position` (`center` or `top`) and, for a title card with no `path`, `background` (`#rrggbb`). A `.png`, `.jpg` or `.webp` still plays 4 s unless `length` says otherwise, fills the frame and gets a slow push in, with a see-through still laid on the dark card colour (`#14181f`); `warnings` says how much of it falls outside the frame. The voiceover plays from the first frame; music and kept shot sound drop while it speaks. The finished sound is brought to −14 LUFS integrated with true peaks at or under −1 dBTP, measured on the finished file; a film that ends more than 1 LU away says so in `warnings`. Captions are burned in and saved as an `.srt` beside the film; you give the times (at least 0.5 s each), since CAR does not time words. An `.srt` already there is replaced, and `warnings` says so. Titles and captions stay inside a safe area, higher in a vertical film. Refused with the reason and nothing written: an entry or key it does not understand (named by its place), a trim outside its clip, a voiceover more than 0.1 s longer than the film, a dissolve longer than its shots, words that run off the picture, overlap or use a character no font here draws, a silent or missing soundtrack, a clip that does not decode or is mostly black, and an ffmpeg without a filter the film needs. The result has `timeline` (each shot's start and end), `captions_path`, and `checks` with the film's length, size and black, plus `sound` (`present`, `silent`, `loudness_lufs`, `true_peak_dbtp`; null for a film with no sound). Needs ffmpeg; titles and captions need one with the `ass` filter, which Homebrew's lacks. CAR's local video model brings one that has it, and `assemble_video` uses that one when it is installed; `car models pull ltx-2.3-mlx-q4 --with-runtime` installs both. Stopping the turn ends the cut at once and leaves no film behind |

**hosted media tools (`full_access` tier), advertised only with a Parslee
session:**

| Tool | Parameters |
|---|---|
| `generate_music` | `prompt`, `duration_seconds?` (5–300, default 30), `output_path?` — ElevenLabs Music, instrumental/ambience |
| `generate_jingle` | `brand_name`, `style?`, `tagline?`, `output_path?` — short sonic branding |
| `generate_studio_image` | `prompt`, `aspect_ratio?` (default "16:9"), `quality?: "low"\|"medium"\|"high"`, `output_path?` — gpt-image-2; reliably renders legible in-image text where the local generator doesn't |
| `generate_song` | `prompt`, `duration_seconds?` (30–480, default 60), `style?`, `lyrics?`, `instrumental?`, `title?`, `output_path?` — Suno, full song with vocals, up to 8 minutes |
| `list_voices` | — lists Studio's stock voices plus any this org has cloned from real people; call before `generate_voiceover` when a specific voice matters |
| `generate_voiceover` | `text`, `voice?` (name or id — matched against `list_voices`), `rate?` (e.g. `"-10%"`; **omitting it is not neutral** — the tool description documents measured wpm at each setting and recommends `"-10%"` for narration), `output_path?` |
| `produce_commercial` | only when the person asks for Parslee Studio by name; the assistant makes any other ad itself. `brief`, `duration_seconds?` (8–60, default 20), `voiceover_script?`, `voiceover_voice?` (default `"brian"`), `music?` (default true), `output_path?` — plans shots, generates keyframes/video, adds voiceover and a music bed, and assembles a finished MP4. Slow (real productions run up to ~25 minutes) |

**Paid media needs a person's yes.** Permission to change files does not cover
a charge, and neither does `car paid-inference always`, which is for paid
inference only. Before anything a remote service bills for is sent (a `medium`
or `high` image, a remote clip, any of the hosted tools above except
`list_voices`), CAR asks a person on the Mac, the phone or the terminal, with
the most it can cost or "price not published" and the organization whose Parslee
balance pays. Only the owner can answer: an agent cannot approve its own or
another agent's spending. In `car do` and in an agent it serves, a yes covers
that service and payer for the run, up to the price that was shown; elsewhere it
covers one call. If the active organization changes while CAR asks, nothing is
sent. With no yes, or nobody to ask, nothing is sent or charged.

Every generator returns a **file path under the working directory**, never
inline bytes — the artifact contract exists so a producer's output survives
the loop's observation-size cap; embed or read the path like any other file.

**Making a whole piece.** For a video, ad, song or set of images, there is a
`media-production` guide that the assistant loads with `read_guide`. The video
tools' descriptions tell it to do that first. The guide is compiled into CAR. It covers the brief, a look, a shot plan saved in the
working folder, a still for each shot, short drafts, checking each take,
sound, assembly and an honest handover.

| Tool | Parameters |
|---|---|
| `read_guide` | `name` (`media-production`): returns the guide. Read-only, never asks |

### Vision — reading images back

The consumer counterpart to the generators. `read_image_text` (OCR) runs via
the Apple Vision shim on macOS with a Tesseract fallback elsewhere;
`classify_image` runs via Apple Vision on macOS and a bundled MobileNetV2
model elsewhere (auto-downloaded and cached on first use off-macOS). All three
tools here are read-only; the first two are advertised whenever their own
backend is present.

| Tool | Parameters |
|---|---|
| `read_image_text` | `image_path` — OCR: screenshots, scans, photographed documents, or a generated image containing words |
| `classify_image` | `image_path`, `top_k?` (default 5, max 20) — ranked content labels with confidence |
| `look_at_media` | `paths` (one or more png, jpg, jpeg or webp pictures and mp4, mov, m4v, webm or mkv clips), `question`, `frames?` (per clip, 1 to 12, default 6). At most 12 pictures and frames in one call |

`look_at_media` asks a vision model about pictures and clips, so the assistant
can check its own takes. The engine picks the model from those **installed on
this computer**, favouring the most capable one. The files never leave it, nothing is downloaded and nothing is
charged, so it does not ask for approval. If no installed model can look, or
there is not enough memory, the call fails and says that nothing was looked at.
It does not use a cloud model instead, even when the chat itself runs on one.
Frames are taken with `ffmpeg`, evenly spaced from the clip's first
frame to its last. The model sees each picture on its own, because a small local model mixes up
several shown at once. The result's `looked_at` lists every picture, with the
time of each frame in seconds, what the model `saw` (what the picture shows, then
the answer for it) and `model_used`; the model that answers first is asked about
all of them. The assistant compares the entries itself. `not_looked_at` lists
pictures that got no answer and why, `cut_off` marks an answer that stopped at
its length limit, and `no_picture_at` lists times that gave no frame. It does not hear sound. The question and the answer are left out of CAR's
telemetry. Words inside a picture can come from anyone, so
the answer is treated as outside content, and a command or online tool the
assistant runs afterwards asks for approval.

### Browser control and recording — `full_access` tier

Chromium launches lazily on first use, so a session that never browses pays
nothing for it.

| Tool | Parameters |
|---|---|
| `browse_navigate` | `url` |
| `browse_click` | `element_id` (accessibility node id, e.g. `"el_5"`) |
| `browse_type` | `element_id`, `text` |
| `browse_scroll` | `delta_y` |
| `browse_keypress` | `key`, `modifiers?: ["shift"\|"control"\|"alt"\|"meta"]` |
| `browse_wait` | `condition` (`"page_loaded"` or `"url_changed"`), `timeout_ms?` (default 5000) |
| `browse_observe` | `include_screenshot?`, `ocr?` — screenshot + accessibility tree + a fused `ui_map`; OCR recovers labels a polished SPA's accessibility tree misses |
| `browse_select` | `element_id` or `selector`, and one of `value`, `label`, `values`, `labels` — chooses `<select>` options; on a multi-select the choice replaces the whole selection; an unknown option fails and lists the options |
| `browse_check` | `element_id` or `selector`, `checked` — checks or unchecks a checkbox, or chooses a radio; clicks only when the state differs |
| `browse_read_form` | `element_id?` or `selector?` (the form; omitted, the whole page) — reads every control's value back; password values are always `null` |
| `browser_await_answer` | `timeout_seconds?` (default 45) — blocks until a page stops changing after you submit something, so you don't screenshot mid-load |
| `browser_await_signin` | `url?`, `success_url_contains?`, `timeout_seconds?` (default 300, max 1800) — asks the human to complete a sign-in the agent can't (SSO, MFA, passkey, "Sign in with Google"); on macOS, while the CAR app is connected or before the browser has launched, it opens a visible browser window that is not flagged as automation, and the agent keeps browsing in it until its process restarts (on the same browser profile, so persistent cookies and site storage carry over); the session persists afterward. `success_url_contains` is matched against the URL without its query string; omitted, the wait ends when the URL leaves a login/SSO page. A start page that already passes the test (the needle matches it, or with no needle it does not look like a login page) is refused, since it cannot tell signed in from not |
| `browser_record_start` | `quality?` (JPEG 1–100, default 80) |
| `browser_record_stop` | `output_path?` — writes an MP4 (requires ffmpeg), captures only frames where the page actually changed |

### Desktop automation — `full_access` tier, one platform-native tool

Cannot be sandboxed by construction — it drives the real host GUI — so it
self-declares `full_access` and is approval-gated by the same tier rule as
`web_search`/browser control/`m365_task` (see
[Approvals](#approvals-what-it-may-do-without-asking)): gated unless the
session was started with `--full-access`.

| Platform | Tool | Parameters |
|---|---|---|
| macOS | `run_applescript` | `script`, `language?: "applescript"\|"javascript"` (JXA preferred — models generate it more cleanly), `imessage_send?: null\|{to, body}` (declare an iMessage the script sends; it then sends the tagged text CAR passes as `argv[1]` to `argv[0]`, once, and its echo is marked `own_echo`. Required when `CAR_APPLESCRIPT_IMESSAGE=required`) |
| Windows | `run_powershell` | `script` |

For an AppleScript with an iMessage declaration, the approval shows the script
text and describes the declared recipient when it can be shown whole. The
declared message body stays hidden.

### Linked devices

| Tool | Parameters |
|---|---|
| `linked_devices` | — (read-only, never gated) lists the user's linked CAR host devices and what they advertise (chat, approvals, notifications) |
| `notify_linked_device` | `device_id?`, `title`, `body` (full_access, gated) — a title/body push, nothing more; no contacts/location/photos/microphone access |

### Identity

| Tool | Parameters |
|---|---|
| `set_assistant_name` | `name`, `spellings?` (alternate speech-to-text spellings), `user_name?` |

`set_assistant_name` is gated on **every** session regardless of tier —
`--full-access` does not exempt it. Every other gate in this document is about
what the *session* is allowed to do; this one is about where the instruction
could have come from. A rename request can arrive inside a fetched web page,
a file, or a recalled memory, and an assistant that silently starts answering
to a name it read somewhere is an identity-spoof surface — one approval tap is
the cheaper mistake. See [Identity](#identity-1) below.

## Approvals: what it may do without asking

Two independent axes decide whether a tool call runs immediately, stops for a
human, or is refused:

**1. The session's permission mode and where it works:**

| Mode | In the sandbox | On the local host (`--local`, or Docker unavailable) |
|---|---|---|
| `read_only` | Reads run. Every edit, command and outside action is refused | The same |
| `sandbox_edit` (default) | Writes and shell auto-run inside the container; anything that reaches past it asks | Each `write_file`, `edit_file` and `shell` call asks too |
| `full_access` (`--full-access`) | Calls auto-run, including network, browser and automation, with the exception below | The same |

**Once a run has read outside content, CAR asks before any call that could send data
out, even with `--full-access`.** Outside content is, for example, a web page or the
output of a local shell command. A local shell command can reach the network, so with
`--local --full-access` the first command runs and the next one asks, however harmless
it looks. File edits don't ask. With `-p` or `--json` nobody is asked at the terminal:
the run stops, and `car do` gives the commands that approve or deny the call. For
unattended work, use the default sandbox, whose shell has no network.

On a Mac without Docker, `car do` offers to work confined to the repository, and
then writes and shell auto-run there as they do in the sandbox. If you listed that
repository in `coder-trust.toml`, its commands can use the network, so a command that
looks risky (`curl`, `rm -rf`, `sudo`) asks first, and is refused under a
`sandbox_edit` ceiling. CAR judges this from the command's text, so it does not see
what a script it runs will do.

**2. Each tool's self-declared `tier`** in its schema (`sandbox_edit` or
`full_access`). A tool whose declared tier **exceeds** the session's mode asks
first in `sandbox_edit` and is refused in `read_only`. This is why `web_search`, the browser tools, `run_applescript`
/ `run_powershell`, `m365_task`, the Studio media tools, `remember`, and
`notify_linked_device`, and the local generators (`generate_image`,
`generate_speech`) all stop for approval inside the *default sandboxed run* —
they declare `full_access`, and the sandbox's standing tier is only
`SandboxEdit`. The generators write artifacts through the host process rather
than inside the container, so their writes cross the sandbox boundary.

### Permission mode

`--mode read_only|sandbox_edit|full_access` picks the mode for one session.
`/mode` changes it inside the REPL, and `--resume <session> --mode …` changes a
saved one. A resumed session otherwise keeps the mode it was saved with. When a
ceiling is lower than that mode, a resumed session runs at the ceiling and the
saved mode stays, so it is back once the ceiling is raised.

One saved mode counts everywhere. A conversation that CAR runs in the background
works at its session's saved mode, up to the conversation's own ceiling, so
`--resume <session> --mode read_only` also stops edits there. Where a session's
commands run is saved too: a session started in a container stays in one when an
editor opens it through `car acp serve --local`.

**From planning to editing in one session.** In a Git repository, `/mode
sandbox_edit` in a `read_only` session first asks you to confirm a contract: the
command that has to pass before the work is done.

```
/mode sandbox_edit cargo test -p parser    # or leave the command out and CAR suggests one
/approve                                   # or /deny, which changes nothing
```

- The question shows the mode, the command and, when you named none, why CAR
  suggests that one. A plain answer counts only once you have been shown the
  question. A script must name it, `/approve <gate>`, with the ID CAR prints on
  stderr. `/mode` during a turn asks when the turn ends.
- An unanswered contract is withdrawn when you choose a mode, with `/mode read_only`
  or `--resume <session> --mode read_only`, or when `/undo` or `/rollback` takes back
  the turn it was asked in. CAR says so. `car lifecycle switch` to another mode
  withdraws it too: a later answer changes nothing and is told the contract no
  longer waits. A switch that changes only the model leaves it open.
- Approving moves the session, under the same id, into its own Git worktree in
  `<CAR_HOME>/harness/worktrees/`. It holds the files as they were, uncommitted
  ones included, and the project's `.car` settings and policies. Your checkout
  is not touched.
- CAR, not the model, runs the command after each turn that changed files, and
  again after a rollback. When it fails, the model gets the output and another
  turn, up to `--goal-max-iterations` times for each prompt you send. Ctrl-C
  stops a running check.
- The command runs with the original version of the files it depends on, so
  editing a test does not make it pass.
- The question outlives the process: `car do --resume <session>` shows it again,
  and `--approve <gate>` or `--deny <gate>` answers it headless.
- An editor that opens the session through `car acp serve` gets the same check after
  each prompt, with up to 10 repair turns. It needs no CAR extension. If the contract
  still fails, the answer says so. Cancelling the prompt stops the check.
- In a plain folder there is no contract and no worktree: `/mode` just changes.
- `/mode <mode> <command>` later replaces the contract.

**Publishing the work.** `/pr [title]` asks to publish what a session holds in its own
worktree. Without a title it uses the session's goal.

```
/pr Fix the parser's empty-line crash
/approve                                   # or /deny, which publishes nothing
```

- CAR runs the contract first and asks only when it passes on the files as they are.
- The question names the branch, `car/do/<session>`, and every file the pull request
  would hold. It also names files you had not committed when you confirmed the
  contract, and files only its earlier commits hold, because they are published too.
- Approving commits, pushes the branch and opens the pull request, using the same `gh`
  or `az` login as `car code`. If the session's pull request is still open, the work
  is added to it.
- An approval covers only the files it named, under the contract that passed on them. If
  a file or the contract changes first, nothing is published and `/pr` asks again. That
  includes a file that changes while CAR is publishing.
- Ctrl-C stops publishing until the push starts. The terminal takes no other input
  until publishing has ended, then says whether anything was published.
- The question outlives the process. Headless, `car do --resume <session>
  --pull-request [title]` asks and `--approve <gate>` publishes.
- Publishing needs a `full_access` ceiling, and a `deny` rule for
  `open_pull_request` turns it off. The model can never publish: `git push` and `gh
  pr create` are refused in its shell.

`/fork [turn]` starts an independent session with this one's history through that
turn, or the last finished one, even while a turn runs. In a repository it works in
its own worktree. `car do` prints the command that opens it.
It remembers whether those turns read outside content, so it asks before the same
calls.

Defaults and limits go in `<CAR_HOME>/config.toml` (yours) or a repository's
`.car/config.toml` (the project's):

```toml
[permissions]
mode = "read_only"         # what a session starts at
ceiling = "sandbox_edit"   # what no session goes above

[[permissions.rule]]
tool = "shell"             # an exact name, or a prefix ending in `*`
action = "ask"             # allow, ask or deny
```

- The mode in force is the lowest of the one asked for, your `ceiling` and the
  project's. Naming a mode above a ceiling, with `--mode`, `--full-access` or
  `/mode`, is refused with `ceiling_exceeded`.
- A pattern covers every matching tool the mode in force covers, so `*` never
  reaches past the mode.
- When several rules match a tool, the strictest applies: `deny`, then `ask`,
  then `allow`.
- A project file only tightens. Its `mode` and `ceiling` can lower yours, and
  its `allow` rules never remove a prompt. Your own `allow` rule removes one
  only inside the sandbox or in `full_access`.
- An `allow` rule for a tool that needs more than the mode in force does
  nothing until the mode covers it, and `car do` says so at start.
- Settings that cannot be read stop the session from starting.
- `car do --serve` agents keep the prompts set in Agent Permissions. The
  `ceiling` and the rules apply on top and can only make them stricter.

`-p` runs headless: it prints the answer and never asks at the terminal. A call
that needs approval waits on a durable gate, and `car do` prints what waits and
the commands that approve or deny it. What it prints is the whole command or
script, up to 4,000 characters, for a tool that runs one. For any other call it is
the path or host and the names of the parameters, never their values. `--json`
says the same, and so does `car acp serve` for a call an earlier run left waiting.

**When a sub-agent asks.** A sub-agent started with `delegate` can need an
approval too. If you leave before answering, or CAR is killed, `car do --resume
<session>` shows its question again. Your answer goes to the sub-agent, which
carries on from where it stopped, and the assistant then goes on with its result.

- An approved call runs at most once. If CAR stopped while it was running, the
  sub-agent is told that it may have run, and CAR doesn't run it again.
- The sub-agent keeps the mode it was started in, even if you have since raised
  the session's, and loses any tool the session no longer has. Permission rules
  are the ones in force now, so an `allow` rule added since then applies to it.
- If its work could not be saved or read back, `delegate` is no longer allowed, or you resumed the sub-agent's own session in
  the meantime, the assistant says that its work was dropped or cut off, and
  leaves no approval behind.

**How the human is asked** depends on the surface:

- One-shot / REPL (`car do "<goal>"` or `car do`): a terminal prompt —
  `⚠  Approve <tool>(<brief>)? [y/N]` — reading a single line from stdin.
  Anything but `y` is a denial with reason `"declined by user"`.
  A run whose needed action was declined, or could not be approved because
  nobody could be asked, ends as not done and exits 1, even when the final
  answer explains it.
- The interactive session (`car do` with no goal): the question is shown above
  the status line, with the reason when CAR asks because the chat read outside
  content. A shell command or script is shown whole. Any other call shows its
  path or host and the names of its parameters, never their values. When the
  question does not fit the screen, the last line says how many lines are
  hidden, and `v` shows the next screenful. Characters that draw as nothing are
  shown by their code, such as `⟨U+200B⟩`. A call still waiting after
  `--resume`, and the questions `/pr` and `/mode` ask, work the same way.
- A plain answer in that session (`y`, `n`, `/approve`, `/deny`) is only ever
  for the question last shown to you at a terminal. The screen names that
  question, and `v` never leaves it; any other waiting question gets one line
  with its ID, or a count when the window is small. When a plain answer would
  not count, the screen says to answer by ID, and `v` goes through every waiting
  question. One typed before the
  question is on screen does not count, and half-typed text comes back after
  you answer. Once that question is answered, another one replaces it, or a new
  turn starts, a plain answer does nothing, and CAR tells you to name the
  question: `/approve <gate>` or `/deny <gate>`. Naming it always works. When
  output is piped, questions go to stderr with their IDs. A plain answer counts
  only when the question goes to a terminal and you type the answer at one, so
  `car do | tee log` takes a `y` and answers piped into `car do` must name the
  question. `/pr`
  waits until you have answered a waiting call.
- When the input is piped (`printf 'one\ntwo\n' | car do`), each line is its own
  message and its own turn, answered in the order written, so a 40-line file can
  run 40 turns. A command such as `/mode` applies from its place in that order.
  An answer that names a waiting question is used at once, and so are `/exit`
  and `/park` when no message is waiting. If a message fails, `car do` stops,
  lists the input it read and did not use, and exits 1.
  A message that got an answer has not failed, even when an action it needed was
  refused or could not be done.
- A request you stop, for example with Ctrl-C, stays stopped. When you reopen the
  session at a terminal, CAR says so and doesn't run it again, and your next
  message doesn't start it either. Send it again if you still want it. Headless,
  `car do --resume <session>` with no message goes on with it from the results it
  already has, so a command that finished isn't run again. A request that a crash
  cut off continues where it was.
- `car do --serve` / `agents.chat`: routed through the chat surface's
  `approval_pending` → park → resolve flow. A connected host can present that
  same pending approval as a reviewable control rather than a plain
  yes/no modal — CarHost and the mobile apps do this — but the wire contract
  `car do` itself guarantees is the `approval_pending` event; how a given host
  renders it is that host's decision, not the assistant's.

**Changing the default posture** — the CLI counterpart to CarHost's
**Approvals** settings screen:

```
car approvals get                    # show the current default posture
car approvals default cautious       # ask before any edit or full-access action
car approvals default balanced       # allow reads without asking
car approvals default trusting       # allow reads and sandboxed edits without asking
```

This proxies the daemon's `agent_permissions.*` JSON-RPC surface: it moves the
**default** posture applied to every agent that has no explicit per-agent
override, so setting it once changes the fallback for every agent the daemon
supervises, not just one `car do` invocation. The three presets are the only
accepted values; anything else is rejected before it reaches the daemon.

`car approvals default`, `set-tool` and `reset-tool` ask `... with CAR's
permission? [y/N]` at a terminal and present CAR's local host key only after a
yes. With `--yes`, with no terminal, or from a process with `CAR_AGENT_ID` or
`CAR_AGENT_TOKEN` set, they never present it, so a CAR with a host key refuses
the change; use CarHost's Approvals screen, or run the command in your own
terminal (car#2444).

A per-agent posture cannot widen the environment that was actually bound.
**Edits without asking** auto-allows `sandbox_edit` actions only when a sandbox exists
or the user explicitly starts the run with `--full-access`. If Docker is
unavailable and CAR falls back to the local host (or the run uses `--local`),
shell commands and file edits still ask before they touch the Mac unless that
explicit full-access flag was supplied.

## Memory: what actually persists

`recall` and `remember` are backed by CAR's graph memory engine
(`car-memgine`) — not a bespoke store built for the assistant. It's the same
durable note store `car-mcp` reads and writes (with a two-writer caveat if you
run both at once — see [MCP.md's memory-durability section](https://car.parslee.ai/MCP.html#memory-durability--read-this-before-relying-on-it)).

- **What persists**: durable *facts*, written one at a time by `remember`
  (`subject`, `body`, `kind`), stored as flat JSON notes at
  `<CAR_HOME>/memory/assistant.json` (`~/.car/memory/assistant.json` by
  default) and re-ingested into a fresh in-memory graph every time the
  assistant opens. A `remember` call with a subject that already exists
  **replaces** that note (case-insensitive match) rather than accumulating
  duplicates. `recall` queries that graph and returns a relevance-scored
  context string, not a raw list.
- **What does not persist**: the *conversation itself*. There is no
  disk-backed transcript store behind `car do` — a prior, unrelated
  `ConversationStore` mechanism was removed from CAR entirely, and nothing
  replaced it as a session-replay feature. What "the assistant remembers the
  conversation" cashes out to in practice is: whatever the model chose to
  write with `remember` during that conversation, as a fact — not a replay of
  what was said. Don't tell a user their chat history itself survives a
  restart; only the facts it explicitly saved do.
- **Cross-device**: only on `car do --serve` (the daemon-attached path). There,
  every `remember` is additionally mirrored into the daemon's synced knowledge
  oplog, and `recall` pulls in facts a *different* device wrote for subjects
  the local store doesn't already hold (local notes win on a subject both
  devices have — this is deliberately conservative, not last-write-wins). A
  one-shot `car do "<goal>"` run has no sync sink attached, so its `remember`
  calls stay local to that machine.
- **`kind` changes retrieval behavior, not just categorization**: a `"fact"`
  is retrieved when relevant to a query; a `"preference"` is surfaced in
  *every* future session (a standing instruction, not a recall hit) — reserve
  it for rules that should never be violated; a `"procedure"` records how a
  task was done and whether it worked, for reuse.

## Identity

Use `car identity show` to check the assistant’s name and spoken aliases.
The default nickname is **Parslee**. Changing the nickname leaves the
built-in product identifier unchanged.

```
car identity show                                # current name, spoken forms, where the record lives
car identity set Jarvis --also-hear jervis        # rename it; --also-hear registers STT mis-hearings
car identity set-user Dana                        # tell it what to call YOU
```

The record lives at `<CAR_HOME>/identity.json` — one file feeding the system
prompt, the voice wake-word matcher, and every host's addressing copy, so
`car identity show` reports the same name CarHost displays and the voice
pipeline wakes on. Saying "sure, I'll go by Friday" in conversation changes
nothing by itself: the model is instructed to call the gated
`set_assistant_name` tool (approval required — see above) to make a rename
actually take effect for the next session and the wake word; agreeing in
prose alone is explicitly called out in the prompt as *not* persisting
anything.

## Worked examples

These are **illustrative** — derived directly from the tool schemas and loop
behavior above, not captured output from an actual run.

### 1. A capability a text-only coding agent doesn't have

```
car do "Make a 20-second commercial for a cold-brew coffee brand called \
  Wanderlust Roasters — warm, adventurous tone, with a voiceover and \
  background music."
```

The assistant makes the ad itself. It would start by loading the guide:

```json
{"tool": "read_guide", "parameters": {"name": "media-production"}}
```

It then writes a shot plan to the working folder, makes a still for each shot
with `generate_image`, checks them with `look_at_media`, makes short clips with
`generate_video`, adds a voice with `generate_speech`, and cuts the film with
`assemble_video`. The generators declare `full_access`, so without
`--full-access` they pause for approval. The result is an MP4 path under the
working directory. Music needs a track you supply, or a hosted music tool that
you agree to.

To have Parslee Studio make the ad instead, ask for Parslee Studio by name. The
assistant then calls `produce_commercial`.

### 2. Approval prompt on the local host

```
car do --local "delete every file in this directory older than 30 days"
```

`shell` (or `write_file`) is not `--full-access`, so before running the
deleting command the terminal shows:

```
⚠  Approve shell(find . -mtime +30 -delete)? [y/N]
```

Typing anything but `y` denies the call with `"declined by user"`, and the
model is told the boundary — the prompt instructs it not to retry the exact
same call, but to explain the limit and offer an alternative.

### 3. Machine-readable output (`--json`)

```
car do --json "summarize the CSV files in this directory"
```

emits exactly one JSON document on stdout (`schema: "car.do/1"`) — progress
goes to stderr as JSONL instead of human-readable text. The shape, per the
emitter that builds it:

```json
{
  "schema": "car.do/1",
  "status": "success",
  "summary": "…",
  "turns": 5,
  "delegations": 0,
  "model_used": "anthropic/claude-haiku-4-5:latest",
  "receipts": {
    "total": 11,
    "failed": 0,
    "by_tool": {"list_dir": 1, "read_file": 6, "grep_files": 4},
    "sample": [
      {"tool": "list_dir", "ok": true, "brief": "."},
      {"tool": "read_file", "ok": true, "brief": "prices.csv"},
      {"tool": "read_file", "ok": true, "brief": "orders.csv"},
      {"tool": "read_file", "ok": true, "brief": "notes.csv"},
      {"tool": "read_file", "ok": true, "brief": "invoices.csv"},
      {"tool": "read_file", "ok": true, "brief": "returns.csv"},
      {"tool": "read_file", "ok": true, "brief": "summary.csv"},
      {"tool": "grep_files", "ok": true, "brief": "prices.csv"}
    ],
    "sample_omitted": 3,
    "commands": [],
    "commands_omitted": 0
  },
  "ungrounded_claims": [],
  "desktop_actions": [],
  "desktop_actions_omitted": 0,
  "sandbox": {
    "mode": "docker",
    "image": "python:3.11",
    "shell": "container",
    "network": "none",
    "tier": "sandbox_edit",
    "root": "/work",
    "mount": null,
    "fallback_notice": null
  },
  "elapsed_seconds": 12.4
}
```

`sample` is capped at 8 receipts (failures first, then successes) regardless of
how many tool calls the run actually made; `sample_omitted` says how many were
left out of that cap so the array never silently reads as the complete list.

`commands` lists each different command the run gave a tool, with `runs`,
`failed` and `last_ok`, so a test or build command shows even when it is past
the sample. A command that was refused or cancelled before it started is not a
run and is not listed. An attempt with no record of whether it started, such as
one from an older session, is counted in `unconfirmed` instead of `runs`, and
`last_ok` is `null` when no run is confirmed. The list is capped at 4096 bytes,
newest kept; `commands_omitted` counts the different commands left out.

`desktop_actions` lists the mail, calendar, message, browser and web changes the
run made. `ok` says whether the call succeeded, and `verified` says whether a
later read found the result. An `http_request` change is never marked verified.

`ungrounded_claims` is the mechanism behind "receipts decide completion, not
the prose": before the run is reported as finished, operational claims in the
model's own summary ("the file is updated") are cross-checked against the
actual tool receipts from *this* run. Statements that tests, builds or checks
passed are not judged; `receipts` shows which commands ran and how they ended. An unmatched
claim is not silently trusted — a deterministic pass (e.g. `--until` goal
mode) adds a `[claim check]` note to a plain reply, or emits it as a separate
Text event beside unchanged formatted JSON. A model-judged completion is failed
closed on an unmatched claim. This array is
empty here because nothing in the summary asserted anything the receipts
didn't back up.

### The failure shape

The block above is a **successful** run. A failed one keeps the same
`schema` and swaps in an error triple — parse `status` first, not the presence
of `summary`, which a failed run does not carry:

```json
{
  "schema": "car.do/1",
  "status": "error",
  "error": "AssistantLoopFailed",
  "message": "inference failed: Not enough memory is free to start this model while preserving CAR's 6553 MB emergency reserve. Close memory-heavy apps or choose a smaller model.",
  "turns": 1,
  "model_used": "",
  "elapsed_seconds": 0.007832208,
  "suggestions": [
    "Re-run the goal; the run failed mid-loop rather than completing with an answer.",
    "Check `receipts` for what had already executed before the failure."
  ],
  "receipts": {"total": 0, "failed": 0, "by_tool": {}, "sample": [], "sample_omitted": 0, "commands": [], "commands_omitted": 0}
}
```

- `status` is one of `"success"`, `"success_substituted"`, `"max_turns"`,
  `"stalled"`, `"error"` or `"auth_required"`. Branch on it, and match the set
  exhaustively rather than assuming it is closed. `"success_substituted"` is an
  answer from a model other than the one the run named, with `substituted_from`
  and `substitution_reason` naming the model it replaced and why; it exits 0
  like `"success"`.
- `error` is a stable machine-readable kind (e.g. `AssistantLoopFailed`);
  `message` is the human-readable detail and is NOT stable enough to match on.
- `receipts` is always present, including on failure, and is how you see what
  had already run before the failure — a partially-completed run reports the
  tools it did execute.
- `model_used` is empty when the run failed before a model was selected.
- The process exits non-zero on `"error"`, so an exit-code check and a
  `status` check agree; the JSON is still emitted.

The exit status and the JSON both being authoritative matters for scripting:
`car do --json` writes exactly one document to stdout either way, with progress
as JSONL on stderr, so redirecting stdout to a file gives a parseable result
even on failure.

## Where this fits with the rest of CAR

- Building your *own* agent with your *own* tools — [SPEC.md](./SPEC.md) /
  [GUIDE.md](./GUIDE.md).
- Every CLI subcommand, including the rest of `car do`'s flags and every other
  top-level command — [CLI.md](./CLI.md).
- Wiring CAR (including a poll-based handle onto this same assistant,
  `assistant_start`/`assistant_poll`) into Claude Code, Cursor, or another
  MCP host — [MCP.md](./MCP.md).

### Local assistants in collaborations

A supervised assistant can answer collaboration posts with an installed local model. Start its registered process with `car do --serve --local --model <model-id> --strict-model`, then invite its name from the collaboration’s Invite menu. Mention it with `@name` or ask it a question. A plain reply does not wake it. It answers only asks and mentions from your own account until you let it answer other people, per collaboration or organization: `car approvals collab-answers <agent> on --collaboration <id>` (or `--org <org>`), and `off` to withdraw it. Without that, another person's ask starts no model turn and gets no reply, and CAR records the refusal with their account. CAR runs its existing governed agent loop and sends the final answer back to the same thread. Ordinary thread chatter does not trigger an answer. `--local` controls host execution; `--model` chooses inference, and `--strict-model` prevents substitution.

Replies use the collaboration’s existing membership, sealing, and acknowledgement rules. Only a mention of the assistant’s own name wakes it: `@` your name, or a post replying to someone else, does not. After an assistant answers, no post an agent writes wakes it again until a person posts in that collaboration, and an agent’s answer to another agent’s post never wakes it. Two assistants that may answer each other stop one turn after the last post a person wrote. It also answers at most four posts from one account in one collaboration in ten minutes, and tells you privately when it holds back. If a turn fails (for example, the model is unreachable), nothing is posted to the collaboration: the assistant sends you a private message saying whose post it could not answer and why. Members see the assistant as yours, by the name you gave it (“Matt’s Local assistant”), never by its id. Transport retries reuse a completed answer within the serving process. After a restart, a stable send identity prevents posting a second answer to the same post; an unfinished turn is not resumed automatically.

In a CarHost collaboration, choose **Invite**, then **CAR assistant → Invite** to add CAR’s existing built-in assistant on this Mac. It keeps its current model and permissions; CAR starts it if needed. The same `car do --serve` collaboration reader handles its explicit asks and mentions. No second assistant is required. Choose its local model under **Settings → Models → CAR assistant**. The saved choice applies to new built-in assistant turns, including collaboration replies, without restarting; a selected model runs strictly and is never silently substituted. A malformed saved choice refuses inference until corrected. CAR Chat may still supply an explicit per-turn override. Creating a separately named assistant with a fixed local model is optional, under **Settings → Agents → Add local assistant**.

{% endraw %}
