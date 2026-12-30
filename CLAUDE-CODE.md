{% raw %}
# CAR for Claude Code

Install CAR's memory tools, governed task delegation, collaboration tools, skills,
and hooks in Claude Code. The marketplace and plugin are distributed from the
public [CAR releases repository](https://github.com/Parslee-ai/car-releases).
No access to CAR's private source repository is required.

## Before installing

- Install [Claude Code](https://code.claude.com/docs/en/setup) and Git. Use
  Claude Code 2.1.295 or newer for fail-closed collaboration hook startup.
  Older releases still run every CAR hook they know: the core hook events date
  from 2.0.12 (the oldest release checked is 2.1.77), and each newer event comes
  in a file of its own, which an older release skips.
- On Mac and Linux, install or update [CAR](https://github.com/Parslee-ai/car-releases/releases/latest).
  On Windows, install [0.83.0](https://car.parslee.ai/DISTRIBUTION.html) for now; we
  withdrew 0.84.0 there because of a security alert. Both `car` and `car-mcp` must be on the PATH inherited by Claude Code.
  Run `car --version`, `car-mcp --help`, and `car doctor` to check them.
- Start CAR and sign in to the account and organization you want to use for
  collaboration. Plugin installation itself does not require a GitHub account;
  organization collaboration requires your CAR sign-in.
- Windows hook scripts run with Git Bash. Governed sandbox delegation requires
  Docker; installing the plugin does not install Docker or CAR.

## Install from the public marketplace

Inside Claude Code:

```text
/plugin marketplace add Parslee-ai/car-releases
/plugin install car@car
```

Or in a terminal:

```bash
claude plugin marketplace add Parslee-ai/car-releases
claude plugin install car@car
```

Start a new Claude Code session after installation. `/plugin` lists `car@car`;
`/mcp` shows `car`, `car-collaboration`, and `car-local-peers`. Try
`/car:car-recall` to search CAR memory. Organization tools become available when
CAR is running and the session can enroll in your signed-in organization.
No tool result is expected before those runtime prerequisites are ready.

The plugin contains two subagents, three commands, seven skills, its MCP
configuration, and Claude Code hooks. Its components live at the plugin root,
not inside `.claude-plugin/`. The marketplace uses `./plugins/car` within this
public repository; installation never fetches the private source repository.

## Update or remove

```bash
claude plugin marketplace update car
claude plugin update car@car
```

If CAR already registered a local `car` marketplace from its installed bundle,
you may keep using that bundle. To switch deliberately to this public source,
remove the old marketplace with `claude plugin marketplace remove car`, then
run the two public install commands above. This changes the source of the
`car` marketplace; do not do it for a development checkout you want to keep.

```bash
claude plugin uninstall car@car
```

## Publication

Each CAR release's documentation sync refreshes the public marketplace and
reviewed plugin distribution files together. Runtime binaries remain separate
release downloads. Plugin version metadata comes from the release checkout;
it is not a claim that CAR is installed or running. Report installation issues
in the [public issue tracker](https://github.com/Parslee-ai/car-releases/issues).

{% endraw %}
