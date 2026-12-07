{% raw %}
---
name: car-fleet-build
description: Run a user-requested Cargo build or test through CAR so it picks an available
  device on the user's personal Parslee fleet. Use for ordinary cargo build or
  cargo test in a Git checkout when CAR is available.
---

Run `car fleet build` or `car fleet test` in the Cargo project directory.
Use `--repo <directory>` if the Cargo project is in a different directory.
Use the assistant's normal shell permission flow. Allow enough time for a
build to finish. CAR selects the device and prints the result, selected device,
commit, and any routing declines. Report the device and the exit result.

A clean checkout can run on an opted-in device. CAR runs a dirty checkout
locally so tests include uncommitted edits. Custom Cargo flags use the normal
local Cargo workflow. If CAR reports that the remote result is uncertain, use
the reported job ID and device to identify the attempt before running it again.

{% endraw %}
