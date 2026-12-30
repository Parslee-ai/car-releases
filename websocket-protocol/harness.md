{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### harness

#### `harness.prefs.get`
- **Params**: `{ harness?: string }`
- **Returns**: `{ prefs: { [harness: string]: HarnessPrefs } }`, every harness id to its effective preferences, or the single named harness. `HarnessPrefs` is `{ car_integration: boolean, policy: "off" | "normal" | "strict", briefings: boolean, update_plugin: boolean }`. Reads this machine's `config.toml` `[assistants.<id>]` tables — the same values the hooks enforce — so what it reports is what runs. Host role only. People use `car harness prefs [id]`.

#### `harness.prefs.set`
- **Params**: `{ harness: string, car_integration?: boolean, policy?: "off" | "normal" | "strict", briefings?: boolean, update_plugin?: boolean }`
- **Returns**: `{ ok: true, prefs: HarnessPrefs & { harness: string } }`. Validates the harness id and every value, changes only those settings in this machine's `config.toml` (comments, order and everything else in the file stay as they were), and merges the settings that changed into the prefs on its `harness_preferences.<id>` sync domain, so the user's other machines converge and keep their other settings; each machine's daemon applies converged values into its own config on the next personal pump. Unknown harnesses, unknown policy levels, non-boolean flags, and empty patches are refused. Host role only. People use `car harness set <id> key=value...` or CarHost Settings → Coding Harnesses → Preferences.

{% endraw %}
