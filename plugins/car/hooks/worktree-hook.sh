#!/bin/sh
# Claude Code's WorktreeCreate, WorktreeRemove and SubagentStop hook for the
# CAR plugin. It reads the hook's JSON on stdin.
#
# Normally it hands the work to `car worktree hook`. A WorktreeCreate hook
# replaces Claude Code's own worktree creation entirely, so when `car` is
# missing, or is too old to have `car worktree hook`, this script does what
# Claude Code does with no hook configured (observed on Claude Code 2.1.312):
#
# - WorktreeCreate: a worktree at <main checkout>/.claude/worktrees/<name>
#   (the main checkout even when the session is in a linked worktree) on
#   branch worktree-<name> (an existing branch of that name is reset), based
#   on origin/<default branch> (refetched when the last fetch is over a day
#   old; fetched when absent; else the local HEAD), with the ignored files
#   .worktreeinclude names copied in. Prints the path.
# - WorktreeRemove: removes the worktree and its worktree-<name> branch, for
#   trees under <main checkout>/.claude/worktrees/ only.
# - SubagentStop: removes a subagent's .claude/worktrees/agent-<id> tree and
#   its branch when it holds nothing, as Claude Code does for its own; for a
#   workflow subagent (agent_type workflow-subagent), whose tree is named
#   wf_<8 hex>-<3 hex>-<digits> rather than after its id (car#3869), the
#   .claude/worktrees/wf_... tree Claude Code made for it: the worktreePath
#   of the agent-<id>.meta.json beside agent_transcript_path, never the tree
#   its cwd is in, which a nested child shares with its parent (car#5023).
#
# All three refuse a symlink at .claude, .claude/worktrees or the tree, as
# Claude Code refuses one.
#
# The fallback never pools: a repo that opted into the worktree pool gets
# ordinary worktrees until CAR is updated, and is told so on stderr.
#
# Known gap: a .worktreeinclude file whose name contains a newline, a double
# quote, a backslash or a control character is not copied, because git
# quotes such names in its line-based output and POSIX sh cannot read the
# NUL-separated form. Under Git Bash, a fetch that times out is ended by
# Git for Windows' own kill of git.exe, which takes git's Windows children
# by parent pid alone, so a process that only inherited a reused parent pid
# could be ended with them (see kill_tree, car#3740).
#
# POSIX sh only (it also runs under Git Bash on Windows): stdout carries the
# worktree path and nothing else.

say() {
  printf 'car worktree: %s\n' "$*" >&2
}

die() {
  say "$*"
  exit 1
}

input=$(cat)

hooks_off="${CAR_HOME:-$HOME/.car}/assistant-hooks-off"
if [ ! -e "$hooks_off" ] && command -v car >/dev/null 2>&1 && car worktree hook --help >/dev/null 2>&1; then
  printf '%s' "$input" | car worktree hook
  exit $?
fi

# ---- JSON ----------------------------------------------------------------------
# Top-level string field $1 of the hook input, decoded; empty when absent or
# null. Only keys of the outermost object count, so a nested "name" is never
# read as the worktree's. Exits non-zero with nothing printed when the input
# is not one object, when any top-level key appears twice (which copy is
# meant cannot be known), when the field is not a string, or when its value
# holds an escape other than \\, \" and \/, so a value is never misread. A
# top-level key with any escape is refused too (`"na\u006de"` is `name` to a
# real JSON parser), and so is anything but whitespace after the object
# closes (a second object), so no input reads two ways (car#3738).
# With a second argument `true`, the field must instead be the literal true:
# it prints `true` then, nothing when the field is absent, null or false, and
# fails on a string or anything else.
json_str() {
  # awk splits records on \001 (below) and joins them without it, so an input
  # holding that byte would read as if it were not there: refused first.
  case "$input" in
    *"$(printf '\001')"*) return 6 ;;
  esac
  printf '%s' "$input" | LC_ALL=C awk -v want="$1" -v literal="${2:-}" '
    BEGIN { RS = "\001" }
    { s = s $0 }
    END {
      n = length(s); depth = 0; key_next = 0; pending = 0; got = 0; raw = ""; closed = 0
      for (i = 1; i <= n; i++) {
        c = substr(s, i, 1)
        if (c == "\"") {
          j = i + 1
          while (j <= n) {
            d = substr(s, j, 1)
            if (d == "\\") { j += 2; continue }
            if (d == "\"") break
            j++
          }
          if (j > n) exit 6
          text = substr(s, i + 1, j - i - 1)
          i = j
          if (depth == 0) exit 6
          if (depth == 1 && key_next) {
            if (index(text, "\\") > 0) exit 4
            if (text in seen) exit 4
            seen[text] = 1
            key_next = 0
            pending = (text == want)
          } else if (pending) {
            if (literal != "") exit 5
            raw = text; got = 1; pending = 0
          }
          continue
        }
        if (closed && c ~ /[^ \t\r\n]/) exit 6
        if (c == "{" || c == "[") {
          if (depth == 0 && c != "{") exit 6
          if (pending) exit 5
          depth++
          opener[depth] = c
          if (depth == 1) key_next = 1
        } else if (c == "}" || c == "]") {
          # car#4283: a closer must match the opener it closes, as serde_json
          # requires: an object closed by ] or an array closed by } is refused.
          if (depth == 0 || opener[depth] != (c == "}" ? "{" : "[")) exit 6
          depth--
          if (depth == 0) closed = 1
        } else if (c == "," && depth == 1) {
          key_next = 1
        } else if (pending && c ~ /[^ \t\r\n:]/) {
          # Not a string. null reads as absent; anything else is refused,
          # except true and false when a literal was asked for.
          if (literal != "" && substr(s, i, 4) == "true") {
            raw = "true"; got = 1; pending = 0; i += 3; continue
          }
          if (literal != "" && substr(s, i, 5) == "false") {
            pending = 0; i += 4; continue
          }
          if (substr(s, i, 4) != "null") exit 5
          pending = 0
        }
      }
      if (depth != 0) exit 6
      if (!got) exit 0
      out = ""
      m = length(raw)
      for (k = 1; k <= m; k++) {
        c = substr(raw, k, 1)
        if (c == "\\") {
          k++
          c = substr(raw, k, 1)
          if (c != "\\" && c != "\"" && c != "/") exit 3
        }
        out = out c
      }
      printf "%s", out
    }'
}

# Field $1 decoded, or the hook fails.
field() {
  json_str "$1" || die "cannot read $1 from the hook input safely (a repeated key, a value that is not a string, or an escape this fallback does not decode)"
}

# Input that cannot be read safely fails the hook (for SubagentStop, exit 1
# is a non-blocking error; only exit 2 would keep the subagent running).
event=$(field hook_event_name) || exit 1

case "$event" in
  WorktreeCreate | WorktreeRemove | SubagentStop) ;;
  *) exit 0 ;;
esac

if [ -e "$hooks_off" ]; then
  :
elif command -v car >/dev/null 2>&1; then
  say "this car has no \`car worktree hook\` (update CAR); doing what Claude Code does with no hook"
else
  say "no \`car\` on PATH; doing what Claude Code does with no hook"
fi

# ---- git helpers ---------------------------------------------------------------

# The physical path of existing directory $1.
real_dir() {
  (cd "$1" 2>/dev/null && pwd -P)
}

# Where Claude Code keeps .claude/worktrees/ for the repository containing
# $1: its main checkout (git's first listed worktree; for a bare repository,
# the repository itself), even from a session in a linked worktree. Create,
# remove and SubagentStop all use it, so a tree is always found again. git
# prints it as the physical path, spelled the way Claude Code spells paths on
# this OS (C:/... on Windows, not Git Bash's /c/...).
main_checkout() {
  # git's first listed worktree; for a bare repository, the repository itself.
  # In a submodule or a --separate-git-dir repo that first entry is the git dir,
  # not a checkout (car#3738). The root is then the repository's main
  # checkout, found the same way from it and from any tree made under it, so
  # create, remove and SubagentStop agree: the common git dir's core.worktree
  # (a submodule); else this checkout's top level when its git dir is the
  # common one; else, from <root>/.claude/worktrees/<name>, that <root> when
  # its git dir is the common one; else, for a linked tree of a repo whose git
  # dir names no checkout, the checkout `car` recorded, a checkout beside a
  # registered tree whose .git is a file, then git's first listed tree.
  # Anything else prints nothing, and the caller makes or removes nothing
  # (Rust twin: hook.rs claude_root, mod.rs main_checkout_of).
  _list=$(git -C "$1" worktree list --porcelain 2>/dev/null)
  _first=$(printf '%s\n' "$_list" | sed -n '1s/^worktree //p')
  if printf '%s\n' "$_list" | sed -n '2p' | grep -qx bare; then
    printf '%s\n' "$_first"
    return
  fi
  _common=$(git -C "$1" rev-parse --path-format=absolute --git-common-dir 2>/dev/null) || return 0
  [ -n "$_common" ] || return 0
  _wt=$(git --git-dir="$_common" config --get core.worktree 2>/dev/null)
  if [ -n "$_wt" ]; then
    case "$_wt" in /*) ;; *) _wt="$_common/$_wt" ;; esac
    # git spells it, as it spells every other root here (C:/... on Windows).
    _wt=$(git -C "$_wt" rev-parse --show-toplevel 2>/dev/null)
    if [ -n "$_wt" ] && is_main_checkout_of "$_wt" "$_common"; then
      printf '%s\n' "$_wt"
      return
    fi
  fi
  _top=$(git -C "$1" rev-parse --show-toplevel 2>/dev/null) || return 0
  if is_main_checkout_of "$_top" "$_common"; then
    printf '%s\n' "$_top"
    return
  fi
  _parent=$(dirname "$_top")
  if [ "$(basename "$_parent")" = worktrees ] && [ "$(basename "$(dirname "$_parent")")" = .claude ]; then
    _root=$(dirname "$(dirname "$_parent")")
    if is_main_checkout_of "$_root" "$_common"; then
      printf '%s\n' "$_root"
      return
    fi
  fi
  # An ordinary linked tree of a repository whose git dir names no checkout
  # (--separate-git-dir, no core.worktree): the checkout `car` recorded in the
  # common git dir, else one beside a registered tree. Each is only a
  # candidate; the git dir decides (Rust twin: mod.rs main_checkout_of).
  _rec=$(cat "$_common/car-main-checkout" 2>/dev/null)
  case "$_rec" in /*) ;; *) _rec= ;; esac
  if [ -n "$_rec" ]; then
    _recdir=$_rec
    _rec=$(git -C "$_rec" rev-parse --show-toplevel 2>/dev/null)
    if [ -n "$_rec" ] && [ "$(cd "$_recdir" 2>/dev/null && pwd -P)" = "$(cd "$_rec" 2>/dev/null && pwd -P)" ] && is_main_checkout_of "$_rec" "$_common"; then
      printf '%s\n' "$_rec"
      return
    fi
  fi
  # Visible folders whose `.git` is a file (a checkout whose git dir lives
  # elsewhere), in name order, at most 256 in all: the Rust hook probes the
  # same set in the same order. A folder whose `.git` is the common dir itself
  # is the ordinary layout, taken from git's own list below.
  _probed=0
  _hit=$(LC_ALL=C; export LC_ALL; printf '%s\n' "$_list" | sed -n 's/^worktree //p' | while IFS= read -r _tree; do
    dirname "$_tree"
  done | LC_ALL=C sort -u | while IFS= read -r _dir; do
    for _cand in "$_dir"/*/; do
      [ -f "${_cand}.git" ] || continue
      _probed=$((_probed + 1))
      [ "$_probed" -le 256 ] || exit 0
      _top=$(git -C "$_cand" rev-parse --show-toplevel 2>/dev/null) || continue
      [ "$(cd "$_cand" 2>/dev/null && pwd -P)" = "$(cd "$_top" 2>/dev/null && pwd -P)" ] || continue
      if is_main_checkout_of "$_top" "$_common"; then
        printf '%s\n' "$_top"
        exit 0
      fi
    done
  done)
  if [ -n "$_hit" ]; then
    printf '%s\n' "$_hit"
    return
  fi
  # git's first listed tree is the main checkout of an ordinary repository.
  # Asked last: a git dir called `.git` makes git list its parent, which the
  # record and the scan above tell apart from the real one when they can.
  if [ -n "$_first" ] && [ "$_first" != "$_common" ] && [ -e "$_first/.git" ]; then
    _top=$(git -C "$_first" rev-parse --show-toplevel 2>/dev/null)
    if [ -n "$_top" ] && [ "$(cd "$_first" 2>/dev/null && pwd -P)" = "$(cd "$_top" 2>/dev/null && pwd -P)" ] && is_main_checkout_of "$_top" "$_common"; then
      printf '%s\n' "$_top"
    fi
  fi
}

# Whether checkout $1's git dir is the common git dir $2 (the repository's
# main checkout, not a linked tree).
is_main_checkout_of() {
  [ "$(git -C "$1" rev-parse --path-format=absolute --git-dir 2>/dev/null)" = "$2" ]
}

# Claude Code's own check: none of .claude, .claude/worktrees (under root $1)
# and tree $2 may be a symlink, because a committed symlink there could send
# a worktree, or its removal, outside the repository. Says why and fails.
refuse_symlinks() {
  for link in "$1/.claude" "$1/.claude/worktrees" "$2"; do
    if [ -L "$link" ]; then
      say "$link is a symlink; a symlink at .claude, .claude/worktrees or .claude/worktrees/<name> could send the worktree outside the repository. Remove the symlink and retry"
      return 1
    fi
  done
}

# The listed entry for tree $2 under worktrees dir $3 in the repo at $1, only
# when that worktree physically sits directly in $3: a path that resolves to a
# worktree somewhere else is not one this hook made.
listed_under() {
  entry=$(find_tree "$1" "$2")
  [ -n "$entry" ] || return 0
  [ "$(dirname "$(real_dir "${entry%%|*}")")" = "$(real_dir "$3")" ] || return 0
  printf '%s\n' "$entry"
}

# "<path>|<branch or empty>|<locked: 1 or 0>" per worktree of the repo at $1.
worktrees() {
  git -C "$1" worktree list --porcelain | awk '
    /^worktree / { if (p != "") print p "|" b "|" l; p = substr($0, 10); b = ""; l = 0; next }
    /^branch refs\/heads\// { b = substr($0, 19); next }
    /^locked/ { l = 1; next }
    END { if (p != "") print p "|" b "|" l }'
}

# The listed entry whose physical path is that of $2, in the repo at $1.
find_tree() {
  want=$(real_dir "$2") || return 1
  worktrees "$1" | while IFS= read -r line; do
    path=${line%%|*}
    if [ "$(real_dir "$path")" = "$want" ]; then
      printf '%s\n' "$line"
      break
    fi
  done
}

# Remove worktree $2 of the repo at $1, then its branch $3 when that is
# worktree-<the tree's directory name>.
remove_tree() {
  cd "$1" || return 1
  git -C "$1" worktree remove --force "$2" >&2 || {
    say "could not remove $2"
    return 1
  }
  if [ -n "$3" ] && [ "$3" = "worktree-$(basename "$2")" ]; then
    git -C "$1" branch -D --end-of-options "$3" >/dev/null 2>&1 ||
      say "removed $2, but not its branch $3"
  fi
  say "removed $2"
}

# Why tree $1 on branch $2 holds work; empty when it holds none.
holds_work() {
  gitdir=$(git -C "$1" rev-parse --absolute-git-dir 2>/dev/null) || {
    echo unreadable
    return
  }
  for marker in rebase-merge rebase-apply MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD BISECT_LOG; do
    if [ -e "$gitdir/$marker" ]; then
      echo "unfinished git operation ($marker)"
      return
    fi
  done
  status=$(git -C "$1" status --porcelain --untracked-files=all 2>/dev/null) || {
    echo "git status failed"
    return
  }
  if [ -n "$status" ]; then
    echo "uncommitted or untracked files"
    return
  fi
  ahead=$(git -C "$1" rev-list -n1 HEAD --not "--exclude=$2" --branches --remotes --tags 2>/dev/null) || {
    echo "cannot tell whether it holds commits"
    return
  }
  if [ -n "$ahead" ]; then
    echo "commits only $2 holds"
  fi
}

# Whether process $1 is still this shell's own child. Its name is not
# checked: a `git` on PATH may be a wrapper script, whose process is `sh`, and
# a name check then let the fetch's whole tree live on (car#3742). The parent
# check is enough because $1 is the fetch this shell has not yet waited for:
# until `wait` reaps it, even exited, its pid cannot be given to any other
# process.
is_our_child() {
  [ "$(ps -o ppid= -p "$1" 2>/dev/null | tr -d ' ')" = "$$" ]
}

# Kill git child $1 and every process it started, and nothing else. (Job
# control would give it a process group to kill, but dash turns job control
# off without a terminal, and a hook has none.)
#
# Only the fetch's own descendants can be reached. $1 is checked to be this
# shell's child before it is stopped and again after. Each process is
# stopped before its children are listed. A stopped parent cannot reap a
# child, so a listed pid stays reserved until it is killed, and none of them
# can start another process unseen. The kills go children first, so no
# listed pid is freed before its turn.
kill_tree() {
  case "$(uname -s 2>/dev/null)" in
    MINGW* | MSYS* | CYGWIN*)
      # git.exe is a native Windows process, so ps cannot list its Windows
      # children and the walk below cannot run. Under Git for Windows this
      # kill of git.exe also ended its hung ssh transport on the Windows CI
      # runner, and the hook's output was never held (the car3740_* tests in
      # worktree_pool_cli.rs). That is the runtime's exit_process_tree,
      # which, like taskkill /T, matches children by parent pid without
      # comparing creation times, so it is not limited to the fetch's own
      # descendants (car#3740).
      kill -KILL "$1" 2>/dev/null
      return
      ;;
  esac
  if ! command -v ps >/dev/null 2>&1; then
    # No ps (a minimal container): git alone, as it is still our child.
    kill -KILL "$1" 2>/dev/null
    return
  fi
  # Not our child any more: it has exited, and there is nothing to kill.
  is_our_child "$1" || return 0
  # A hook killed before the KILL pass (Claude Code's hook timeout, a cancel)
  # would leave a stopped process stopped: so each one is listed in doomed,
  # with the traps that kill doomed on the way out already set, BEFORE it is
  # stopped (car#3742). $1 is still our unreaped child, so its pid cannot
  # name another process here.
  doomed=$1
  trap 'for pid in $doomed; do kill -KILL "$pid" 2>/dev/null; done' EXIT
  trap 'exit 143' TERM
  trap 'exit 130' INT
  if ! kill -STOP "$1" 2>/dev/null; then
    trap - EXIT TERM INT
    return 0
  fi
  if ! is_our_child "$1"; then
    trap - EXIT TERM INT
    kill -CONT "$1" 2>/dev/null
    return 0
  fi
  pending=$(ps -A -o pid= -o ppid= 2>/dev/null | awk -v parent="$1" '$2 == parent { printf " %s", $1 }' | tr -s ' ' | sed 's/^ //; s/ $//')
  while [ -n "$pending" ]; do
    next=
    for pid in $pending; do
      doomed="$pid $doomed"
      kill -STOP "$pid" 2>/dev/null
      next="$next $(ps -A -o pid= -o ppid= 2>/dev/null | awk -v parent="$pid" '$2 == parent { printf " %s", $1 }')"
    done
    pending=$(printf '%s' "$next" | tr -s ' ' | sed 's/^ //; s/ $//')
  done
  for pid in $doomed; do
    kill -KILL "$pid" 2>/dev/null
  done
  trap - EXIT TERM INT
}

# Run git fetch of origin's branch $2 in $1 for at most 5 seconds. On timeout
# the fetch is killed with everything it started (its ssh or https transport,
# a credential helper): killing git alone leaves those running, and they
# could keep this hook's stdout open, so Claude Code would wait.
fetch_default() {
  GIT_TERMINAL_PROMPT=0 git -C "$1" fetch -q --upload-pack=git-upload-pack origin "$2" \
    </dev/null >/dev/null 2>&1 &
  fetch_pid=$!
  waited=0
  while kill -0 "$fetch_pid" 2>/dev/null; do
    # Fifths of a second where sleep takes fractions (macOS, GNU, Git Bash).
    if [ "$waited" -ge 25 ]; then
      kill_tree "$fetch_pid"
      wait "$fetch_pid" 2>/dev/null
      return 1
    fi
    sleep 0.2 2>/dev/null || sleep 1
    waited=$((waited + 1))
  done
  wait "$fetch_pid"
}

# ---- WorktreeCreate ------------------------------------------------------------

create() {
  name=$(field name) || exit 1
  [ -n "$name" ] || die "hook: no worktree name in the hook input"
  # Claude Code's own rule: "/"-separated segments of letters, digits, dots,
  # underscores and dashes; no "." or ".." segment; no ".git" segment.
  case "/$name/" in
    *//* | */./* | */../*) die "hook: \"$name\" is not a usable worktree name" ;;
  esac
  case "$name" in
    *[!A-Za-z0-9._/-]*) die "hook: \"$name\" is not a usable worktree name" ;;
  esac
  for segment in $(printf '%s' "$name" | tr '/' ' '); do
    trimmed=$(printf '%s' "$segment" | tr '[:upper:]' '[:lower:]' | sed 's/\.*$//')
    [ "$trimmed" != ".git" ] || die "hook: \"$name\" is not a usable worktree name"
  done
  slug=$(printf '%s' "$name" | tr '/' '+')
  branch="worktree-$slug"

  cwd=$(field cwd) || exit 1
  [ -n "$cwd" ] || cwd=$(pwd)
  root=$(main_checkout "$cwd")
  if [ -z "$root" ]; then
    # car#4271: inside a repository whose main checkout cannot be found, name
    # that and the fixes (Rust twin: hook.rs no_root_message).
    _err=$(mktemp "${TMPDIR:-/tmp}/car-hook-git.XXXXXX") || die "cannot create a worktree: cannot make a temp file"
    _common=$(git -C "$cwd" rev-parse --path-format=absolute --git-common-dir 2>"$_err")
    _code=$?
    _msg=$(cat "$_err" 2>/dev/null)
    rm -f "$_err"
    if [ "$_code" -ne 0 ]; then
      case "$_code:$_msg" in
        128:*"not a git repository"*) die "cannot create a worktree: $cwd is not in a git repository" ;;
      esac
      die "cannot create a worktree: \`git rev-parse --path-format=absolute --git-common-dir\` in $cwd failed (exit status: $_code): ${_msg:-no output from git}"
    fi
    die "cannot create a worktree: cannot find the main checkout of the linked worktree $cwd: run Claude Code from the main checkout, or write the main checkout's absolute path to $_common/car-main-checkout"
  fi
  if [ -f "$root/.car/worktree-pool.toml" ]; then
    say "this repo may use the worktree pool, which needs a newer car; making an ordinary worktree"
  fi
  path="$root/.claude/worktrees/$slug"
  refuse_symlinks "$root" "$path" || exit 1

  if [ -e "$path" ]; then
    if [ -n "$(find_tree "$root" "$path")" ]; then
      say "resuming the existing worktree at $path"
      printf '%s\n' "$path"
      exit 0
    fi
    die "$path exists and is not a worktree of this repository; remove it if it holds nothing to keep, or choose a different worktree name"
  fi

  default=$(git -C "$root" symbolic-ref -q --short refs/remotes/origin/HEAD 2>/dev/null)
  default=${default#origin/}
  if [ -z "$default" ] || ! git -C "$root" show-ref -q --verify "refs/remotes/origin/$default"; then
    if git -C "$root" show-ref -q --verify refs/remotes/origin/main; then
      default=main
    elif git -C "$root" show-ref -q --verify refs/remotes/origin/master; then
      default=master
    else
      default=main
    fi
  fi

  base=
  if git -C "$root" show-ref -q --verify "refs/remotes/origin/$default"; then
    fetch_head=$(git -C "$root" rev-parse --git-path FETCH_HEAD)
    case "$fetch_head" in
      /* | [A-Za-z]:*) ;;
      *) fetch_head="$root/$fetch_head" ;;
    esac
    if [ ! -f "$fetch_head" ] || [ -n "$(find "$fetch_head" -mmin +1440 2>/dev/null)" ]; then
      fetch_default "$root" "$default" ||
        say "could not refresh origin/$default; using the copy already here"
    fi
    base=$(git -C "$root" rev-parse --verify -q "refs/remotes/origin/$default^{commit}")
  elif fetch_default "$root" "$default"; then
    base=$(git -C "$root" rev-parse --verify -q "refs/remotes/origin/$default^{commit}")
  else
    say "could not fetch origin/$default: basing the worktree on the local HEAD"
  fi
  [ -n "$base" ] || base=$(git -C "$root" rev-parse --verify -q "HEAD^{commit}") ||
    die "cannot create a worktree: $root has no commit to start from"

  mkdir -p "$root/.claude/worktrees" || die "cannot create $root/.claude/worktrees"
  git -C "$root" worktree add --no-track -B "$branch" "$path" "$base^{commit}" >&2 ||
    die "could not create $path on $branch"

  copy_worktreeinclude "$root" "$path"
  printf '%s\n' "$path"
}

# Copy into $2 the files .worktreeinclude names that git ignores.
copy_worktreeinclude() {
  [ -f "$1/.worktreeinclude" ] || return 0
  dest_real=$(real_dir "$2") || return 0
  git -C "$1" -c core.quotepath=off ls-files --others --ignored \
    "--exclude-from=$1/.worktreeinclude" 2>/dev/null |
    git -C "$1" -c core.quotepath=off check-ignore --stdin 2>/dev/null |
    while IFS= read -r relative; do
      case "$relative" in
        '"'*)
          say "skipping $relative from .worktreeinclude: its name needs quoting"
          continue
          ;;
      esac
      source="$1/$relative"
      target="$2/$relative"
      if [ -L "$source" ]; then
        say "skipping symlink $source named by .worktreeinclude"
        continue
      fi
      [ -f "$source" ] || continue
      parent=$(dirname "$target")
      existing=$parent
      while [ ! -d "$existing" ]; do
        existing=$(dirname "$existing")
      done
      case "$(real_dir "$existing")/" in
        "$dest_real"/*) ;;
        *)
          say "skipping $target: it would land outside the worktree"
          continue
          ;;
      esac
      mkdir -p "$parent" || continue
      [ -L "$target" ] && continue
      cp "$source" "$target" || say "could not copy $relative from .worktreeinclude"
    done
}

# ---- WorktreeRemove ------------------------------------------------------------

remove() {
  tree=$(field worktree_path) || exit 1
  [ -n "$tree" ] || die "hook: no worktree_path in the hook input"
  case "$(uname -s 2>/dev/null)" in
    # Claude Code on Windows may spell it C:\...; dirname splits on / only.
    MINGW* | MSYS* | CYGWIN*) tree=$(printf '%s' "$tree" | tr '\134' '/') ;;
  esac
  # Through a symlink, "remove this tree" would remove whatever it points at:
  # possibly another worktree, and the work in it.
  [ ! -L "$tree" ] || die "$tree is a symlink, not a worktree this hook made; nothing was removed"
  [ -e "$tree" ] || exit 0
  main=$(main_checkout "$tree")
  [ -n "$main" ] || exit 0
  tree_real=$(real_dir "$tree")
  [ "$tree_real" != "$(real_dir "$main")" ] || die "$tree is the main checkout; it is never removed"
  if [ "$(real_dir "$(dirname "$tree")")" != "$(real_dir "$main/.claude/worktrees")" ]; then
    say "$tree is not under $main/.claude/worktrees; left as it is"
    exit 0
  fi
  refuse_symlinks "$main" "$tree" || exit 1
  entry=$(listed_under "$main" "$tree" "$main/.claude/worktrees")
  [ -n "$entry" ] || exit 0
  listed=${entry%%|*}
  rest=${entry#*|}
  remove_tree "$main" "$listed" "${rest%%|*}" || exit 1
}

# ---- SubagentStop --------------------------------------------------------------

# Whether $1 is the worktree name Claude Code gives a workflow subagent:
# wf_<8 hex>-<3 hex>-<digits>.
workflow_tree_name() {
  case "$1" in
    wf_[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F]-[0-9a-fA-F][0-9a-fA-F][0-9a-fA-F]-[0-9]*) ;;
    *) return 1 ;;
  esac
  case "${1#wf_*-*-}" in
    *[!0-9]*) return 1 ;;
  esac
}

# Remove $main/.claude/worktrees/$1 with its worktree-$1 branch when git lists
# it there on that branch, unlocked, holding nothing.
remove_clean_tree() {
  tree="$main/.claude/worktrees/$1"
  if ! refuse_symlinks "$main" "$tree"; then
    say "subagent $id: left as it is"
    return 0
  fi
  [ -d "$tree" ] || return 0
  entry=$(listed_under "$main" "$tree" "$main/.claude/worktrees")
  [ -n "$entry" ] || return 0
  listed=${entry%%|*}
  rest=${entry#*|}
  branch=${rest%%|*}
  locked=${rest#*|}
  [ "$branch" = "worktree-$1" ] || return 0
  [ "$locked" = 0 ] || return 0
  why=$(holds_work "$listed" "$branch")
  if [ -n "$why" ]; then
    say "subagent $id: kept $listed ($why)"
    return 0
  fi
  remove_tree "$main" "$listed" "$branch"
}

subagent_stop() {
  id=$(json_str agent_id) || exit 0
  case "$id" in
    '' | *[!A-Za-z0-9_-]*) exit 0 ;;
  esac
  cwd=$(json_str cwd) || exit 0
  [ -n "$cwd" ] || cwd=$(pwd)
  main=$(main_checkout "$cwd")
  [ -n "$main" ] || exit 0
  remove_clean_tree "agent-$id"
  # A workflow subagent's tree is named wf_..., not after its id. It is the
  # worktreePath of the .meta.json beside the agent's transcript, when
  # spawnedWithWorktree is true and it sits directly in .claude/worktrees;
  # never the tree its cwd is in, which a nested child shares with its
  # parent (car#5023). No meta, or one that cannot be read: nothing goes.
  agent_type=$(json_str agent_type) || exit 0
  [ "$agent_type" = workflow-subagent ] || exit 0
  transcript=$(json_str agent_transcript_path) || exit 0
  case "$transcript" in
    ?*.jsonl) ;;
    *) exit 0 ;;
  esac
  meta="${transcript%.jsonl}.meta.json"
  [ -f "$meta" ] || exit 0
  input=$(cat "$meta") || exit 0
  spawned=$(json_str spawnedWithWorktree true) || exit 0
  [ "$spawned" = true ] || exit 0
  top=$(json_str worktreePath) || exit 0
  [ -n "$top" ] || exit 0
  top=$(real_dir "$top") || exit 0
  name=$(basename "$top")
  workflow_tree_name "$name" || exit 0
  [ "$(dirname "$top")" = "$(real_dir "$main/.claude/worktrees")" ] || exit 0
  remove_clean_tree "$name"
  exit 0
}

case "$event" in
  WorktreeCreate) create ;;
  WorktreeRemove) remove ;;
  SubagentStop) subagent_stop ;;
esac
