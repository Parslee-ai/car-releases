---
name: car-worktree
description: >-
  Get a git checkout for a branch from the repo's CAR worktree pool
  (`car worktree acquire`) instead of running `git worktree add`, and give it
  back when the branch has landed. Use whenever you need a separate checkout,
  a worktree, or an isolated copy of a repo for a branch or task. Not for
  Claude Code's own worktrees (subagent isolation, EnterWorktree,
  `claude --worktree`): the CAR plugin's hooks route those already.
---

# CAR worktree pool

Some repos keep a fixed pool of warm git worktrees ("slots") at
`<parent>/<repo>-pool/slot-N`. A slot keeps its build output between leases, so
an agent that takes one builds incrementally instead of from cold. A repo is in
the pool when it commits `.car/worktree-pool.toml` with `enabled = true`; every
other repo is "pool off" and nothing here applies to it.

`car` is on `PATH`; call it from the Bash tool by that name.

## Get a checkout

Instead of `git worktree add`, run:

```bash
car worktree acquire <branch> --repo <path inside the repo>
```

It prints one line on stdout, the slot path, checked out on `<branch>`: an
existing local branch, else the one on origin, else a new branch from the
repo's default branch. Work there (`cd` into it, or `git -C <slot>`). Asking
again for the same branch gives the same slot back.

| Exit | Meaning | What to do |
|---|---|---|
| 0 | the path is on stdout | work in it |
| 2 | refused or failed; the reason is on stderr | read it. "the worktree pool is off for this repo" means use an ordinary worktree as you would have; anything else, fix what it names |
| 3 | every slot is leased; the holders are listed | wait (`--wait <minutes>`), ask a holder to release, or stop and report. **Never fall back to `git worktree add`**: a full pool means the machine is already building as much as it can |

A repo can make the pool refuse an agent's own `git worktree add`
(`direct_add = "refuse"` in `.car/worktree-pool.toml`). That guard covers Claude
Code and a Codex session wrapped by `car codex`; a Codex session started
plainly is not guarded, so use `car worktree acquire` there on your own.
The guard fails closed on text it cannot read: a command whose `$(...)`,
here-doc or `xargs` text mentions `worktree add` is refused too, a commit
message written as `-m "$(cat <<'EOF' ...)"` included. Put such a message in a
file and pass `-F <file>` (or `gh pr create --body-file <file>`).

A failed fetch is fatal for a new slot. Offline, add `--offline` (or
`WT_POOL_OFFLINE=1`) to use the refs already here.

## Give it back

When the branch is merged and verified, release the slot:

```bash
car worktree release <slot path>
```

Release is refused while the slot holds work: uncommitted or untracked files,
ignored files that are not build output, an unfinished rebase or merge, or
commits only a detached HEAD holds. Commit and push, or discard, then release
again. A released slot is parked detached on the base with its build output
kept, and locked so pruners leave it alone. The one exception is what the repo
lists in `release_clears` in `.car/worktree-pool.toml` (CAR lists
`car-rs/target`): every release, reclaim and eviction stages those paths under
the pool lock, then deletes the staged output after unlocking. If staging
fails, the slot is still freed, but the output stays intact with a warning;
cleanup is retried when that slot is next freed. No deferred cleanup deletes
the original slot path, which another lease may already be using.

`car worktree status --repo <path>` shows every slot, who holds it, and
whether the holder is still running.

To delete an idle slot from disk, build output included, run
`car worktree remove <slot path> --repo <path>`. It removes only a slot of this
repo's pool that nobody leases, no process runs in, and that is clean and
pushed; otherwise it names what keeps the slot and removes nothing. An acquire
recreates the slot when the pool needs it again, so lower `git config
wtpool.size` to keep the pool smaller.

## Keep task state outside the slot

A slot is a place to build, not a place to keep a task. Put plans, review
notes, scratch files and logs in a folder named for the task outside the
checkout. Anything left inside keeps the slot leased (release refuses it), so
the pool is one slot smaller until someone cleans up.

## A tree you park yourself

If you keep an ordinary worktree you made outside the pool (in a pool-off repo)
for later, lock it so pruners do not remove it:

```bash
git worktree lock --reason "<task>: parked until <when>" <path>
```

## Who holds the lease

A lease belongs to an owner and lives as long as a holder process.

- **A restarted session keeps its slot.** The owner, not the process, names
  the lease. When a harness restarts and resumes the same session (same
  owner) in a new process, its next `acquire` of the same branch re-binds the
  lease to the new holder pid and returns the same slot, uncommitted work
  included.
- **A full pool takes a slot whose work is finished.** When every slot is
  leased and another agent asks for one, the pool takes the slot that has sat
  idle longest among those whose work is clean, pushed (every commit on the
  branch's upstream) and untouched for `wtpool.idleMinutes` (default 30), even
  while its holder is alive. Nothing is lost: the branch and the slot's build
  output stay. So after a long pause, run `car worktree acquire <branch>`
  again before you edit: it gives the branch back, in the same slot or
  another, and says so if the slot was released in between. Never keep
  working at an old slot path without asking; it may hold someone else's
  branch now. A slot with an unpushed commit, an uncommitted change, a stash
  from its branch or a process running in it is never taken.
- **A dead holder's dirty slot stays put.** While a slot holds uncommitted or
  untracked work, a different owner does not receive it for another branch:
  `acquire` leaves it leased, and only `car worktree reclaim --archive-dirty`
  saves the work and frees it. The one exception is a different owner
  acquiring the same branch, which takes the slot over with its work in it
  (the way a new session resumes a crashed one), unless a process is still
  running in the slot.
- **A damaged lease keeps its slot for a day.** When a lease cannot be read or
  names no process, CAR cannot tell whether its holder is still working, so the
  slot stays leased and the output says which slot and why. Once the lease has
  not changed for 24 hours, the slot is treated like a dead holder's.
  `car worktree release --force <slot>` frees a clean one sooner.
- **A free slot that holds work is left alone until you name it.** When
  something writes into a slot nobody leases, `acquire` skips it and names it,
  and `reclaim --archive-dirty` never archives or resets it.
  `car worktree reclaim --archive-free <slot>` saves that one slot's work (tag
  `archive/wt/...` plus `<repo>-archive/`) and only then resets it to a clean
  base for the pool; a failed save leaves it as it is.

- **Claude Code**: nothing to set. The owner is the session
  (`CLAUDE_CODE_SESSION_ID`) and the holder is the Claude Code process
  (`CLAUDE_PID`).
  A subagent shares both with its parent, so a parent's `acquire` of the
  subagent's branch would get the subagent's slot back in the middle of its
  work (car#9729). The CAR policy hook therefore refuses a subagent's
  `car worktree acquire` until it names its own owner:
  `WT_POOL_OWNER=<session>/agent-<id> car worktree acquire <branch>`. The
  same rule covers `wt-pool.sh acquire`, which leases from the same pool
  (car#11353). The refusal gives the exact string. Set it on the acquire itself, or `export`
  it earlier in the same command line. An acquire behind a wrapper such as
  `sudo`, `timeout`, `bash -c`, `eval` or `xargs` is refused, because the hook
  cannot confirm which owner that acquire gets. The parent's `acquire` of that branch is
  then refused while the subagent holds it.
  Such a slot is released when the subagent stops, like a subagent's own
  worktree, unless something still runs in it or it has uncommitted work. Its
  commits stay on the branch, and the parent acquires the branch to carry on.
  A subagent can still work in a slot its parent leased, without acquiring.
- **Codex and anything else**: set both on every call, because each shell
  command starts fresh:
  - `WT_POOL_OWNER`: the thread or ticket the work belongs to, the same
    string every time (for example `codex-ENG-1234`);
  - `WT_POOL_PID`: a process that lives as long as the work. Not `$$` of a
    one-off shell: that process ends with the command, the lease reads as
    abandoned at once, and the next agent takes the slot. In Codex, use the
    Codex process itself:

    ```bash
    p=$$
    while [ "$p" -gt 1 ] && [ "$(basename "$(ps -o comm= -p "$p")")" != codex ]; do
      p=$(ps -o ppid= -p "$p" | tr -d ' '); [ -n "$p" ] || p=1
    done
    if [ "$p" -le 1 ]; then echo "no codex process above this shell; do not acquire" >&2; false
    else echo "$p"; fi
    ```

    If it reports no codex process, stop: a pid that is not Codex's would
    make the lease look abandoned. Otherwise run `WT_POOL_OWNER=codex-ENG-1234 WT_POOL_PID=<that pid> car worktree
    acquire <branch> --repo <path>`, and the same two variables on `release`.

## Known limits

- **`claude --worktree --tmux`** creates its worktree before plugins load, so
  the CAR hook does not run for it and that worktree is an ordinary one.
- **Pooling is not yet supported on Windows.** There `acquire` refuses, and the
  hook makes ordinary worktrees even in a pool-on repo.
- **Task state kept inside a slot keeps that slot leased**: release refuses a
  slot holding files, so keep task state outside (above).
