{% raw %}
# Distribution

Every way to get CAR, the platforms it supports, and the release-asset naming
contract you can build tooling against.

## Platforms

| Platform | Binaries | Python wheel |
|----------|----------|--------------|
| macOS ARM64 (15+) | `car-darwin-arm64.tar.gz` | `macosx_15_0_arm64` |
| Linux x86_64 | `car-linux-x64-gnu.tar.gz` | `manylinux_2_28_x86_64` |
| Linux aarch64 | `car-linux-arm64-gnu.tar.gz` | `manylinux_2_28_aarch64` |
| Windows x86_64 | `car-win32-x64-msvc.zip` | `win_amd64` |

Intel Macs (`x86_64-apple-darwin`) are **not** supported — macOS is Apple Silicon
only. Windows aarch64 is pending.

### Linux requirements

- **glibc 2.39 or newer.** The Linux binaries are built on Ubuntu 24.04, so
  they run on Ubuntu 24.04+, Debian 13+, Fedora 40+, or another distribution
  with glibc 2.39 or newer. Check with `getconf GNU_LIBC_VERSION`. On an older
  system (Ubuntu 22.04, Debian 12) they fail to start with a
  `GLIBC_2.xx not found` error, and the install script stops before
  installing them. musl distributions such as Alpine are not supported.
- **D-Bus**, which minimal images and servers often lack. Without it `car` and
  `car-server` fail to start. **ALSA** is needed only for voice and meeting
  audio: without it CAR runs, and audio features say audio isn't available.
  - Debian 13 / Ubuntu 24.04+: `sudo apt install libdbus-1-3`, plus
    `libasound2t64` for audio
  - Fedora: `sudo dnf install dbus-libs`, plus `alsa-lib` for audio
- **No desktop app.** There is no CAR Host app for Linux. The daemon serves the
  browser dashboard at `http://127.0.0.1:9101/`. `car ui` prints a one-time
  sign-in link for it; on Linux it prints the link without opening a browser.
  On a server, forward the port with `ssh -L 9101:127.0.0.1:9101 <server>`
  and open the link on your own machine.

### What each nightly runs on Linux

Every nightly that builds Linux runs these startup tests against the files it
published to this repository, and marks the Linux files ready only when they
pass. The container tests start from a stock image and add only the ALSA and
D-Bus libraries listed above.

| Test | Distribution | Architecture | What it runs |
|------|--------------|--------------|--------------|
| `smoke-linux-archives` | Ubuntu 24.04 (`ubuntu:24.04` container) | x64 | `car --version` and `car-server --version` from `car-linux-x64-gnu.tar.gz`, and `car-server-linux-x64-gnu --version` |
| `smoke-linux-archives` | Ubuntu 24.04 (`ubuntu:24.04` container) | arm64, **emulated** | the same three commands for `car-linux-arm64-gnu.tar.gz` and `car-server-linux-arm64-gnu` |
| `smoke-linux-archives` | Debian 13 (`node:22-trixie` container) | arm64, **emulated** | loads `car-runtime.linux-arm64-gnu.node` with `require()` and reads `clientVersion()` |

`smoke-linux-archives` checks every reported version against the release tag
and its build ID. A nightly whose Linux smoke fails is not promotable.

After a stable release is published to PyPI and npm, an install check runs
`pip install car-runtime` and `import car_runtime` on Ubuntu x64 and arm64,
macOS and Windows, and `npm install car-runtime` plus `car-server --help` on
all but Ubuntu arm64. It reports a registry problem; it does not hold back the
release.

The arm64 rows run under QEMU emulation on an x64 runner, not on arm hardware.
They show that the files load and start on an arm64 Linux userland, not that
they perform correctly on a real arm64 machine.

No nightly test runs Fedora or any distribution other than Ubuntu 24.04 and
Debian 13; the glibc list above comes from the build, not from those tests.
No test runs `car-mcp`, `car-memgine-eval`, `car-host`, or the `.node` copies
inside the archives. Stable releases promote a nightly's files unchanged, so a
stable is covered by the nightly it came from.

### What each nightly runs on Windows

| Test | Runner | What it runs |
|------|--------|--------------|
| `smoke-windows-archives` | `windows-latest` | `car.exe --version` and `car-server.exe --version` from `car-win32-x64-msvc.zip`, and `car-server-win32-x64-msvc.exe --version` |
| `smoke-windows-installer` | `windows-latest` | installs `CAR-setup-x64.exe` silently, starts `car-tray.exe`, waits for the daemon on 9100, runs the CLI against it, and checks the Apps & Features version |

Both check every reported version against the release tag (and its build ID,
for the binaries), and the Windows files are marked ready only when both pass:
a nightly whose Windows smoke fails is not promotable. A promoted stable's
installer is rebuilt with the stable version, and the promotion installs it and
fails unless Apps & Features shows that version. The stable install check above
also covers pip and npm on Windows.

## Packages

### macOS app + CLI — `.pkg` (no terminal)

Download **`CAR-darwin-arm64.pkg`** from the
[latest release](https://github.com/Parslee-ai/car-releases/releases/latest) and
double-click. Installs **CarHost.app** → `/Applications` (the menu-bar app:
agents, chat, approvals, diagnostics — it embeds and supervises `car-server`) and
the **`car` CLI** → `/usr/local/bin`. Self-updates via Sparkle. Signed + notarized.

There is no Homebrew cask. The Homebrew path was **removed** in May 2026
(`bec680d90`): the `.pkg` installs CAR Host and updates it in place via
Sparkle, and the cask carried a `car-server install` step that wrote a launchd
LaunchAgent — the flow the `.pkg` exists to replace. The `.pkg` above is the
macOS install.

### Windows app + CLI — `.exe` installer (no terminal)

> **Still on 0.84.0?** We withdrew it for Windows on December 30, 2026, because Microsoft
> Defender flagged `car-tray.exe` in it. Microsoft confirmed on December 31 that this was a
> false alarm and removed the detection. Please update to the newest version.

Download **`CAR-setup-x64.exe`** from the
[latest release](https://github.com/Parslee-ai/car-releases/releases/latest) and
double-click. This is the Windows counterpart to the macOS `.pkg`. Installs
**CarHost** (`car-tray.exe` — the system-tray host: daemon supervision, a native
dashboard and setup wizard) together with the **`car` CLI**, `car-server`,
`car-mcp`, and `car-memgine-eval` into `C:\Program Files\CAR`, adds that
directory to the system PATH, creates a Start Menu shortcut (desktop shortcut
optional), and registers an uninstaller that also clears the run-at-login entry.
Requires admin rights.

It is not yet Authenticode-signed, so Windows may warn you about an unknown publisher
when you download and open it. Use **Check for Updates…** in the tray or **Settings → General → Updates**.
Both show the installed version and channel. **Receive nightly builds** is off
by default and persists across launches. Turn it on to check nightly releases;
turn it off to check stable releases newer than the installed build. Turning
it off does not downgrade a nightly installation.

When an update is available, choose **Download and Install…**. CAR downloads
`CAR-setup-x64.exe` from the public release into your local Windows profile,
checks the complete file size and SHA-256 against the release's published
checksum record (`release-manifest.json` for nightlies,
`published-installer.json` for stable installers), then opens Setup. Missing
assets or checksums, interrupted downloads, and mismatched hashes stop the
update before the installer can run. No verification bypass is offered.
Windows asks for administrator approval. Setup asks to close CAR and its daemon
before replacing them and offers to launch CarHost when finished. Save active
work before installing. If a check, download, or launch fails, the update panel
shows the error and **Open release page** for a manual retry. Windows' normal
SmartScreen and installer approval checks still apply.

`car update` refreshes the CLI and daemon only, and needs an elevated terminal
because `C:\Program Files` is not user-writable.

### Python — PyPI

```bash
pip install car-runtime
```

PyPI auto-resolves the right wheel. Python 3.9+, abi3. Import name is
`car_runtime`. Direct wheel download (if PyPI is unavailable): pick the matching
`car_runtime-<ver>-cp39-abi3-<platform>.whl` from the latest release.

### Node.js — npm

```bash
npm install car-runtime
```

The post-install hook downloads the platform `.node` module from the latest
GitHub release. Air-gapped: set `CAR_RUNTIME_SKIP_DOWNLOAD=1` and drop the `.node`
file in by hand, or load it directly:

```bash
curl -OL https://github.com/Parslee-ai/car-releases/releases/latest/download/car-runtime.darwin-arm64.node
```

```javascript
const native = require('./car-runtime.darwin-arm64.node');
const rt = new native.CarRuntime();
```

### Swift / Apple — `CarFfi.xcframework`

Signed, notarized xcframework (macOS arm64 + iOS device + iOS simulator):

```bash
curl -sL https://github.com/Parslee-ai/car-releases/releases/latest/download/CarFfi.xcframework.zip -o CarFfi.xcframework.zip
ditto -x -k CarFfi.xcframework.zip .
```

Add the unzipped `CarFfi.xcframework` to your target (Xcode → Frameworks, or a
Swift Package `.binaryTarget(path:)`). The generated Swift glue is bundled inside.
Kotlin/Android `.aar` parity is tracked separately.

### CLI + server

The CLI (`car`), server (`car-server`), eval bridge (`car-memgine-eval`), and
stdio MCP server (`car-mcp`) ship
as native binaries.

- **Homebrew**: **not supported.** Removed in May 2026 (`bec680d90`) when the
  signed `.pkg` + Sparkle became the macOS path; the tap
  `Parslee-ai/homebrew-car` is gone. Use the install script or a tarball below.
- **Scoop** (Windows): `scoop bucket add car https://github.com/Parslee-ai/scoop-car && scoop install car`
  Per-user, no admin. CLI binaries only — it does **not** install the CarHost
  tray app; use `CAR-setup-x64.exe` above for that.
- **Winget** (Windows): `winget install Parslee.Car`. Each stable is submitted
  to `microsoft/winget-pkgs` from the manifests under `winget/`; a new version
  appears once Microsoft's moderators merge its pull request.
- **Install script** (macOS + Linux — the recommended CLI install today):
  `curl -fsSL https://raw.githubusercontent.com/Parslee-ai/car-releases/main/install.sh | sh`
  — installs to `~/.car/bin`, prints the PATH line. Pin with `CAR_VERSION=…`,
  redirect with `CAR_INSTALL=…`. (See [SECURITY.md](./SECURITY.md) for the
  inspect-then-run alternative.)

### Manual tarball / zip

```bash
# Apple Silicon
curl -sL https://github.com/Parslee-ai/car-releases/releases/latest/download/car-darwin-arm64.tar.gz | tar -xz
# Linux x86_64
curl -sL https://github.com/Parslee-ai/car-releases/releases/latest/download/car-linux-x64-gnu.tar.gz | tar -xz
# Windows x86_64 (PowerShell)
Invoke-WebRequest -Uri https://github.com/Parslee-ai/car-releases/releases/latest/download/car-win32-x64-msvc.zip -OutFile car.zip
Expand-Archive car.zip -DestinationPath .
```

Each tarball / zip also contains the Node.js native module
(`car-runtime.<platform>.node`) for users who prefer not to use npm.

## Release-asset naming contract

Stable, version-independent — `…/releases/latest/download/<name>` always resolves
to the newest:

| Asset | Contents |
|-------|----------|
| `car-<platform>.tar.gz` / `.zip` | `car`, `car-server`, `car-memgine-eval`, `car-mcp`, the `.node` module; on macOS also `car-host` and the MLX `mlx.metallib` with its `.sha256`. Never the installers below, which are assets of their own |
| `car-runtime.<platform>.node` | Node native addon, standalone |
| `car_runtime-<ver>-cp39-abi3-<platform>.whl` | Python wheel (carries the version — no `latest` URL) |
| `CAR-darwin-arm64.pkg` | macOS app + CLI installer (signed/notarized) |
| `CAR-setup-x64.exe` | Windows tray app + CLI installer (not yet signed) |
| `CarFfi.xcframework.zip` | Swift/Apple binding (signed/notarized) |
| `appcast.xml` | Sparkle update feed (EdDSA-signed) |

`<platform>` ∈ `darwin-arm64`, `linux-x64-gnu`, `linux-arm64-gnu`,
`win32-x64-msvc`.

## Release mechanism

Releases here are **auto-mirrored** from the private `Parslee-ai/car` source repo
via its CI (`build.yml`, job `mirror-to-car-releases`) on every `v*` tag push —
there is no manual asset-upload path. The manual `mirror-release.yml` workflow in
this repo is a fallback for backfilling older tags. User-facing docs (this file,
the README, `SECURITY.md`, `SPEC.md`, `GUIDE.md`, `BENCHMARKS.md`, `install.sh`,
examples, winget manifests) are generated from `release-mirror/` in the source
repo during the release, so they can't drift.

{% endraw %}
