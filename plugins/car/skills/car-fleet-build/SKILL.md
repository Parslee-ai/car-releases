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
locally so tests include uncommitted edits. Put Cargo flags after `--`, such as
`car fleet test -- -p car-verify -- plan`; CAR refuses flags that move where
Cargo reads or writes. `--remote-only` fails instead of running locally. If CAR reports that the remote result is uncertain, use
the reported job ID and device to identify the attempt before running it again.

Your own devices serve each other's builds and tests by default. When a device
declines, CAR prints its reason. If it says a person turned builds off, report
who and when and the fix it names; do not turn it back on yourself. Only a
person can, in CarHost > Supervision > Live > Build jobs or with `car fleet enroll --build-jobs` in
a terminal.
