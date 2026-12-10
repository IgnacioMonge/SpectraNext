# Toolchain and development

Use `tools/dev` on Linux and macOS or `tools\dev.cmd` in Windows PowerShell.

[Set up the SDK](#sdk-and-build-prerequisites) · [Build and deploy](#build-and-deploy) ·
[TNFS](#tnfs-normal-hardware-transport) · [FuseX](#fusex) ·
[Run a hardware proof](#hardware-proof)

## Hardware safety

- The cart stays in the Spectrum. Insert or remove it only with the Spectrum
  powered off.
- Do not connect the cart's USB-C while the Spectrum is powered.
- Hardware delivery is Wi-Fi pull: TNFS first, HTTP as a read-only fallback.
- FuseX and `spx` are host-side conveniences. They do not change the hardware
  safety rule.
- Do not use the NMI menu's `Add and remove ROM modules` as cleanup. A measured
  removal erased the complete 16 KiB flash sector and adjacent modules; test
  ROM edits only on a disposable FuseX image.

## One entry point

Python 3.9 or newer and only its standard library are required by the tools.
The canonical entry point is:

```
tools/dev <command>
```

On Linux/macOS that executable selects `python3` and falls back to `python`.
On Windows `cmd.exe` accepts `tools\dev <command>`. In PowerShell, where the
extensionless POSIX launcher takes precedence, invoke
`tools\dev.cmd <command>` explicitly. `dev.cmd` selects a working `python`
first and falls back to `py -3`.

| Command | Role |
| --- | --- |
| `doctor` | Detect OS, CPU, LAN IPv4, compiler, TNFS, SDK, repo-local FuseX and RAMFS. |
| `bootstrap-tnfs` | Download the official native `tnfsd` into ignored `tools/tnfsd/`. |
| `bootstrap-fusex` | Download, verify and extract pinned FuseX into ignored `tools/fusex/` (Windows x64). |
| `build` | Run host tests and build the proof TAP for this host's collector IP; `--listen-port` can separate a same-host FuseX listener. |
| `installer MANIFEST OUTPUT` | Compile a generic application installer, loading screen and publishable HTTPS resource. |
| `direct [MANIFEST] [--output DIR]` | Stage the direct HTTP(S) launch resource from the same installer manifest: `boot.zx`, launch TAP with the loading screen, OVL/DAT, listing and metadata; no installer, no local copy. |
| `build-accept` | Run host tests, both TAP builds, and static gates for the separate unsafe `ACCEPT` diagnostic. |
| `build-accept-data` | Build and gate the bounded accepted-fd Q→R validation TAP. |
| `deploy PATH` | Atomically copy a build to a selected serve root (default `serve/`), regenerate its `index.txt` (kept as generated when the root is a packaged resource), and copy to FuseX RAMFS when found. |
| `tnfs` | Serve `serve/` read-write over UDP 16384. |
| `probe` | Mount, list, write and delete against a running TNFS daemon. |
| `http` | Serve `serve/` read-only over TCP 8000. |
| `proof` | Run the TCP 2000 hardware proof collector. |
| `accept-proof` | Hold the peer for the one-shot ROM `ACCEPT` diagnostic. |
| `accept-data-proof` | Run the collector that connects back, sends `Q`, and requires `R` plus both traces. |
| `fusex` | Launch repo-local FuseX at the Launcher menu with the cart and GDB enabled. |
| `fusex-test TAP` | Run a TAP unattended and decide PASS/FAIL only from cart stdout. |

Run this first on every checkout:

```
tools/dev doctor
```

The command exits non-zero only when the build essentials (`make`, `gcc`, or
`zcc`) are missing. TNFS, `spx`, and FuseX are reported separately because
they are optional for different parts of the loop. Before the first emulator
gate on Windows x64, provision the pinned local copy once:

```
tools/dev bootstrap-fusex
```

### Machine-local overrides

Discovery should normally be enough. These environment variables handle
non-standard installations without editing a script or document:

| Variable | Meaning |
| --- | --- |
| `SPXN_LAN_IP` | IPv4 advertised to the Spectrum and compiled into the proof. |
| `TNFSD` | Full path to a manually installed TNFS daemon. |
| `FUSEX_EXE` | Explicit custom FuseX executable; the repo-local pinned copy is the default. |
| `FUSEX_RAMFS` | Explicit custom directory for deploy copies; repo-local profile RAMFS is the default. |

Every command also accepts the relevant `--ip`, `--exe`, `--ramfs`, or deploy
`--root` option
for a one-off override.

## SDK and build prerequisites

The December 2026 review used the [official SDK 2.1](https://github.com/spectranext/spectranext-sdk/releases/tag/2.1).
`bootstrap-fusex` pins stable FuseX `1.10.1-fusex-0.3` with the Z80 ROM
from stable firmware `1.5-540277fd`. It
downloads the hash-pinned portable Windows x64 ZIP and uses Python's ZIP
extraction; 7z is no longer required. The versioned profile keeps older
installations separate. Compatibility assessments:
[firmware 1.1](firmware-1.1.md), [firmware 1.2](firmware-1.2.md).

| Host | Install |
| --- | --- |
| macOS | `brew tap spectranext/homebrew-spectranext` then `brew install spectranext-sdk` |
| Linux | Clone the SDK and run `./install.sh`. |
| Windows | Clone the SDK and run `install.ps1` or `install.bat`. |

Load `source.sh` on macOS/Linux or `source.ps1` on Windows. The Homebrew
package's exact command is:

```
source "$(brew --prefix spectranext-sdk)/libexec/source.sh"
```

The loaded environment supplies `SPECTRANEXT_SDK_PATH`, `ZCCTARGET=zx`,
z88dk, the headers/libraries, CMake integration, and `spx`. This repository's
Makefile currently needs z88dk but not the rest of the SDK. `spx` is therefore
optional unless using its FuseX file/GDB channel. The SDK's `spx keyboard`
and `spx screen` commands provide key replay and screen capture on compatible
devices. The 1.5 ROM in the pinned emulator passed the Vault-unavailable
check. End-to-end Vault and authenticated HTTPS acceptance uses the physical
2.1 cartridge. [Test procedure](status.md#vault-on-firmware-21).

For SDK CMake projects, `spectranext_sdk_init()` must run before `project()`.
`spectranext_add_extra_outputs(name)` adds upload and autoboot targets.

## Optional Wi-Fi checks

From `driver/`, `make wifi-check` runs the focused host suites and standalone
Z80 composition/footprint gate; `make wifi-proof` also builds a scan-only TAP.
`make wifi-join-proof` requires a private `build/wifi_proof_config.h` and builds
the explicit radio-changing diagnostic. It is not a default test or published
resource. [API, credentials, emulator limits and physical cases](wifi.md).

## Build and deploy

At driver level, `make` (alias `make check`) is reproducible and offline: host
tests plus adapter and Z80 link gates. `make proof` additionally discovers or
accepts `COLLECTOR` and builds `driver/build/proof.tap`; the ACCEPT proofs are
separate explicit targets.

Build host tests and the standalone TAP:

```
tools/dev build
```

The command detects the current LAN address and compiles it into the proof as
four numeric octets. If the collector will run on another machine:

```
tools/dev build --collector "$COLLECTOR_IP"
```

Set `COLLECTOR_IP` to the address of the machine running the collector.
For the same-host FuseX diagnostic, keep the collector on TCP 2000 and move
the emulated listener, for example with `--listen-port 2002`.

Deploy any TAP under the stable served name `app.tap`:

```
tools/dev deploy driver/build/proof.tap
```

Use `--root PATH` when a consumer owns a separate served tree; this prevents
one product deployment from sharing or overwriting the cartridge proof index.
The deploy command validates that `--name` is one portable filename, replaces
the served file atomically, regenerates the HTTP filesystem's `index.txt`,
prints the SHA-256, and copies it to an existing FuseX RAMFS when one is
detected. The generated index is deliberately ignored by Git. The Spectrum
command never changes:

```
%tapein "app.tap"
LOAD ""
```

If a network mount ever returns a cached file, deploy once with `--name` and
use that new name instead of adding cache logic to the server.

## TNFS: normal hardware transport

TNFS is read-write and uses UDP 16384. The native daemon is installed locally,
not committed:

```
tools/dev bootstrap-tnfs
tools/dev tnfs
```

The bootstrap selects the official `tnfsd` v24.0522.1 asset for Windows x64,
Linux x64, macOS x64, or macOS arm64. On a host without a prebuilt asset,
build the official source and set `TNFSD` to the resulting executable.

`tnfs` prints the detected URL, the two Spectrum commands, and firewall advice
for the current OS. It always serves the repository's `serve/` directory and
binds through the daemon to all interfaces.

Verify the server locally while it is running:

```
tools/dev probe
```

The probe mounts, lists, writes, verifies the bytes in `serve/`, deletes the
test file, and unmounts. A passing local probe proves the daemon and protocol;
it does not prove that the host firewall admits packets from the Spectrum.

The Spectrum uses the address printed by `tnfs`:

```
%mount 3, "tnfs://<printed-ip>/"
%fs 3
%cat
```

Slot 3 is the deliberate default for ordinary development mounts. SPXI
installer resources are published in slot 2; their generated hardware
checklist therefore invokes `tnfs --root <resource> --slot 2` explicitly.
Do not omit that option when serving an installer resource.

TNFS is not supported by FuseX; it is the real-cart development transport.

## HTTP fallback

HTTP mounts are read-only. Start the standard-library server with:

```
tools/dev http
```

The tool binds IPv4 `0.0.0.0`, prints the correct URL and emits platform-aware
firewall guidance. This avoids the IPv6-only and hard-coded-address failures
of ad-hoc `python -m http.server` commands.

```
%mount 3, "http://<printed-ip>:8000/"
%fs 3
%cat
%tapein "app.tap"
LOAD ""
```

HTTP(S) fetches on open, so rebuilding and deploying does not require a
remount. `%fs n` only selects a slot; it never mounts one.

`tools/dev http --root <resource>` serves a packaged resource (a directory
holding `package.json`) byte for byte: its generated `index.txt` is kept, so
the folder tested over LAN is the folder published over HTTPS and the port
gates still recognise it. Loose build folders get their listing regenerated.

## Optional power-on mount

A committed `boot.zx` can remount your TNFS server after startup.
Its IP is machine/network configuration, so use the address printed by
`tools/dev tnfs`; do not put a workstation address in this documentation.

```
 10 REM development mount
 20 PAUSE 150
 30 %umount 3
 40 %mount 3, "tnfs://<printed-ip>/"
 50 %fs 3
 60 %cat
```

Save it from slot 0 with an autostart line and commit it only when first moved
from RAM to flash:

```
%fs 0
%save "boot.zx" LINE 20
%chmod "boot.zx", 32768
```

Important hardware observations:

These observations bind the recorded older cartridge builds. Firmware 1.1
documents RAM/USB replacements over committed files, so its overwrite and
commit policy needs [renewed physical acceptance](firmware-1.1.md#storage-requires-renewed-acceptance).

- Without `LINE 20`, `%load` loads the BASIC file and does not run it.
- `%save` and `%chmod` target the current slot. Saving while slot 3 is selected
  writes to the TNFS server, not to cart XFS.
- A second commit of an existing flash path returns `I/O Error`; overwrite it
  in place without committing again.
- Autoboot is configured in the launcher's Filesystem Mounts, not in Magic.

## Hardware proof

The proof TAP contains the collector IP selected at build time. Normally the
same host builds, serves, and collects:

```
tools/dev build
tools/dev deploy driver/build/proof.tap
```

With TNFS still running, start the collector in another terminal:

```
tools/dev proof
```

Then on the Spectrum:

```
%tapein "app.tap"
LOAD ""
```

TCP 2000-2001 must reach the collector host. Port 2000 is the collector and
2001 must reach a closed socket so the OS returns a reset. A firewall that
drops 2001 leaves the ROM's blocking `CONNECT` waiting indefinitely.

The collector exits non-zero on an early `FAIL`, a missing register dump, or a
snapshot that does not show the listener changing from `SR=$14` to `$17` with
`IR.CON` set. During phase B it holds one inbound connection while the TAP
records `PRE` and `LIVE` without slow screen output. The TAP writes those two
snapshots to the TNFS-served `spxn-regdump.bin`, then stops without calling ROM
`CLOSE` or `ACCEPT`. This binds the register observation; the separate
accepted-fd proof below binds the data path.

### Installer update persistence and SRAM staging proof

Build the two deterministic resources after the installer host gates:

```
make -C driver installer-persistence-proof
```

Serve `driver/build/installer-persistence-proof/base` with `tools/dev tnfs
--root ... --slot 2` and load `boot.zx`. When the installer returns to BASIC,
select slot 0, `%tapein "UPDP.tap"`, then `LOAD ""`; require `BASE PASS`.
Power off normally, then repeat with the `update` resource and require
`UPDATE PASS` from the same direct local load. Power off once more, stop TNFS,
and repeat only that slot-0 TAP load; `UPDATE PASS` proves the renamed update
survived in flash. Both generated SPXI v2 packages are statically required to
stage in at least twelve cartridge SRAM pages and to carry a 40,000-byte file
that expands in two ZX0 blocks, as a real overlay-heavy product does. An
`ERROR P FD` report means the ROM allocator could not supply every page. Never pull the cartridge or connect
USB-C while the Spectrum is powered.

### Closed `ACCEPT` proofs

The separate unsafe TAP and the later bounded accepted-fd TAP completed the
return and data-path decisions recorded in `status.md`. Do not run either on
hardware or vary timing; normal `spxn_accept()` now uses ROM `ACCEPT`.

The artifacts may be rebuilt for host audit only:

```
tools/dev doctor
tools/dev build-accept
tools/dev build-accept-data
```

`build-accept` must end with `accept artifact gates hold`; its static checks
cover the production listen path, proof-only accessor, paging/IFF2, fd load,
and sole `HLCALL ACCEPT`. The bounded artifact checks the same ROM call and
accepted-fd data path. Hardware recorded listener `$16` → accepted `$17`,
`POLLIN=$04`, `RECV` `Q`, and `SEND` `R` (blue→yellow→green). The one-shot
run's later red was only a failed trace overwrite; carry/A were unknown there.

## FuseX

FuseX is SpectraNext-owned test infrastructure, not consumer setup. On Windows
x64, `bootstrap-fusex` downloads the official portable
`1.10.1-fusex-0.3` release (firmware image `1.5-540277fd`), verifies its pinned
SHA-256 and extracts its ZIP under the ignored `tools/fusex/` tree. It uses the
cartridge-enabled launch arguments and does not use the global
FuseX installation. On macOS or Linux, supply a platform-native build through
`FUSEX_EXE` until a local bootstrap is available.

Firmware 1.0 has no SN Index ROM module, so the launch-site patch below only
applies to older images. Earlier builds stay usable through `--exe`, for
example `tools/fusex/1.8.0-fusex-0.7/win32/fuse.exe` (firmware `0.8-f15fefb8`)
to exercise a pre-1.0 firmware path.

The Windows 1.8 build is not valid for installer
update-over-existing acceptance: its CRT `rename()` cannot replace an existing
destination and reports installer `I03`. For that discriminator, use the
patched FuseX `1.9.1-fusex-0.1` built by ZXESPEmu commit `14ef10e` and pass its
absolute `vendor/fusex/1.9.1-fusex-0.1/win32/fuse.exe` path through
`fusex-test --exe`. Physical cartridge behavior remains binding.

On Windows, every normal launch resets the repo-private mutable
`spectranet.rom`, disables
the Launcher's direct jump into Resource Index on that disposable copy, forces
`autoload=0` and `autosavesettings=0`, and removes any stale `tapefile` from
the repo-private `fuse.cfg`. This prevents an interactive close from poisoning
the next launch. FuseX receives that repo-private Windows `USERPROFILE`;
unrelated profile settings and XFS contents are preserved. The bootstrap and every reset
parse the ROM configuration and fail unless slot 0 is
`xfs://ram/` and autoboot is absent or zero. This is the binding start state:
the Launcher menu runs; Resource Index does not. The private XFS directory is
`tools/fusex/1.10.1-fusex-0.3/profile/xfs/`; no user-global FuseX ROM or XFS
state participates. The macOS/Linux interactive launcher does not yet provide
the equivalent private-profile guarantee and requires an explicit `FUSEX_EXE`.

Portable Windows builds shipping `libxml2.dll` require XML `fuse.cfg`; the
profile writer preserves XML options and migrates our former INI profile while
clearing tape/autoload/autosave settings. Older Windows builds keep INI format.

Launch the interactive emulator only when a person explicitly wants it:

```
tools/dev fusex
tools/dev fusex --tap driver/build/proof.tap
```

The launcher selects a 48K host at 100% speed, enables the
Spectranext/Spectranet peripheral, and opens the GDB server on 1337.

Consumer and CI tests do not configure or operate the FuseX UI. A self-testing
TAP writes newline-terminated diagnostics to cart stdout (`$043B`) and calls:

```
tools/dev fusex-test build/application-test.tap
tools/dev fusex-test build/application-test.tap \
  --expect "SESSION PASS" --reject "FAIL" --timeout 45
```

On Windows, if the pinned local distribution is absent, this command bootstraps
it first. The runner then creates a fresh temporary profile, pins Classic 48K
and 100%
speed, and uses a temporary XFS `boot.zx` to mount and load the TAP after cart
startup; this avoids FuseX consuming tape autoload during its known Index/boot
sequence. It captures stdout/stderr, terminates a
TAP that deliberately sits after its verdict, and exits non-zero for missing
expected text, rejected text or an early FuseX failure. Default verdicts are
expected `PASS` and rejected `FAIL`. For a multi-boot proof, each repeated `--next-boot VERDICT` starts a new
FuseX process with the same private XFS after the previous boot passes. The
profile is discarded at the end of the command.

Until the private profile/TAP bootstrap has a verified native implementation,
`fusex-test` fails closed on macOS and Linux instead of launching a test it
cannot execute.

FuseX emulates real sockets, DNS, TLS on 443, XFS, HTTP(S) mounts, stdout, and
the GDB link. Its Wi-Fi operations are stubs, and TNFS mounts are unsupported.
The current FuseX controller `GETHOSTBYNAME` path does not populate the reverse
DNS cache used by its TLS socket for SNI. SNI-dependent public servers can
therefore reject a FuseX port-443 connection even when the same TAP passes on
physical hardware. Hardware is the binding TLS proof.
For this proof specifically, the cart boot consumes the keyboard and snapshots
have no cart attached, so the complete ROM path runs on hardware only.

`fusex_run.ps1` is only a compatibility wrapper over `fusex-test`. UI injection
helpers (`fusex_key.ps1`, `fusex_click.ps1`, and `fusex_shot.ps1`) are not part
of the port or test workflow.

### Mount-management proof

The optional mount API has its own bounded artifact:

```
cd driver
make mount-proof
cd ..
tools/dev deploy driver/build/mount-proof.tap --name MOUNTP.tap
```

Before running it, slot 0 must already contain the normal `xfs://ram/` mount.
The proof owns only slot 3. Load `MOUNTP.tap`; success ends with `PASS` after
`HTTPS MOUNT S3`, remote open/read, local slot-0 directory access and
`UNMOUNT S3`. FuseX exercises the same ROM-facing API; final acceptance is one
run on stable physical firmware.

### Controller-info proof

The optional identity diagnostic has a smaller standalone artifact:

```
cd driver
make info-proof
cd ..
tools/dev deploy driver/build/info-proof.tap --name INFOP.tap
```

It prints raw operation-7 text/result (including a valid `NO MESSAGE`) and the
operation-15 firmware version, then `PASS`. It does not mount storage or open
sockets; it never interprets the message as a firmware banner.

### VFS directory-remove proof

The native VFS additions have a bounded local-XFS artifact:

```
cd driver
make vfs-proof
cd ..
tools/dev deploy driver/build/vfs-proof.tap --name VFSP.tap
```

Load `VFSP.tap` with slot 0 mounted as `xfs://ram/`. Success creates a temporary
directory, removes it through `RMDIR`, verifies that it is gone and ends with
`PASS`. The proof leaves slot 0 selected.

### LSEEK contract proof

```
cd driver
make seek-proof
cd ..
tools/dev deploy driver/build/seek-proof.tap --name SEEKP.tap
```

The proof creates `ABCDE`, seeks to byte 2, prints the `DEHL` left by the ROM
and independently requires the next read to return `C`. This separates the
portable seek guarantee from firmware-specific output-register behaviour.

### XFS directory commit proof

```
cd driver
make commit-proof
cd ..
tools/dev deploy driver/build/commit-proof.tap --name Q9.tap
```

Run `Q9.tap` once with slot 0 mounted as local `xfs://ram/`. Stop only after it
prints `ARMED`, then switch the Spectrum off normally. Power it on and run the
same TAP again. Record the complete second screen, especially `DIR CHMOD`,
`DIR PERSIST`, `CHILD CHMOD`, `PARENT PERSIST`, `CHILD PERSIST`, and
`CFG DURABLE`. `PASS OBSERVED` validates the observation even when one of those
results is `NO`. Do not rerun the setup with the same paths after deleting only
the RAM view; the proof leaves its flash evidence intact.

### RENAME existing-destination proof (Q13)

```
cd driver
make rename-proof
cd ..
tools/dev deploy driver/build/rename-proof.tap --name Q13.tap
```

Three physical runs of `Q13.tap` with slot 0 mounted as local `xfs://ram/`.
Do not reuse `/q11-rn-*` or `/q12-rn-*`. The first boot must print
`SETUP PASS 1/3`. Power the Spectrum off normally, power it on, and run the
same TAP: `RENAME PASS 2/3`, `TARGET NEW EXACT`, `SOURCE ABSENT`. Power off,
power on, and run it again: `DURABLE PASS 3/3` and `PASS OBSERVED`. Never pull
the cart or connect USB-C while the Spectrum is powered. Platform-minimum
firmware `0.9-6fc153a3` is required; stable 0.8 is an unsupported negative
control.

### Atomic replace proof (Q14)

```
cd driver
make atomic-replace-proof
cd ..
tools/dev deploy driver/build/atomic-replace-proof.tap --name Q14.tap
```

Three physical runs of `Q14.tap` with slot 0 mounted as local `xfs://ram/`.
Do not reuse `/q13-rn-*`. The first boot must print `SETUP PASS 1/3`. Power
the Spectrum off normally, power it on, and run the same TAP: `ATOMIC PASS 2/3`,
`TARGET NEW EXACT`, `SOURCE ABSENT`. Power off, power on, and run it again:
`DURABLE PASS 3/3` and `PASS OBSERVED`. Never pull the cart or connect USB-C
while the Spectrum is powered. Platform-minimum firmware `0.9-6fc153a3` is
required. The helper ignores any carry from its initial `UNLINK` of the temp:
for a missing `/`-absolute temp the firmware returns `$03`, which is not an
errno ([storage](storage.md#calls)).

### TLS/HTTPS proof

The optional TLS client has one live Internet proof:

```
cd driver
make tls-proof
cd ..
tools/dev deploy driver/build/tls-proof.tap --name TLSP.tap
```

It resolves `example.org`, connects to destination port 443, sends a plaintext
HTTP request through the controller's TLS 1.2 offload and requires a decrypted
`HTTP/` response prefix. Success ends with `PASS`. The proof checks TLS, SNI,
certificate validation, SEND/POLL/RECV and close as one bounded path; it does
not weaken raw `spxn_connect()` or enable TLS on any other port.

### Controller-engine proof

The optional engine API has one local-XFS JSONPath proof:

```
cd driver
make engine-proof
cd ..
tools/dev deploy driver/build/engine-proof.tap --name ENGP.tap
```

It creates `engine-in.json` on slot 0, invokes operation 6 with
`jsonpath $.answer`, reads the controller-generated binary result from RAM XFS
and requires the scalar value `42`. It deletes both temporary files before
returning. FuseX is useful for this path; physical hardware is the binding
mailbox, XFS and engine proof.

## `spx` and GDB

`spx` uses USB CDC on hardware and TCP against FuseX. Hardware USB is outside
the project's hardware procedure. Use `spx` with FuseX.

```
z88dk-gdb -h <host> -p 1337 -x program.map
```

Compile with `-debug` and `-m`. RAM at `$4000+` permits four software
breakpoints; ROM below `$4000` has one hardware breakpoint. On a trap the cart
maps its debugger stub at `$0000-$0FFF`; the Z80 executes that stub rather than
being electrically halted.

## Firmware and RSP diagnostics

`tools/firmware_ref.py` unpacks and disassembles an OTA image
([firmware image](firmware-image.md)). After `build`, `check` compares the
facts the driver depends on with the accepted baseline
`tools/firmware_facts.json` (`1.4-32d4e8c5`):

```
python tools/firmware_ref.py check build/firmware/<version>
python tools/firmware_ref.py check build/firmware/<version> --accept
```

`check` exits 1 when a driver fact changes or the baseline is missing. Review
each listed change against the canon before `--accept` rewrites the baseline.

`tools/rsp.py` is a diagnostics-only GDB remote-serial-protocol client for
FuseX and the cartridge's ESP32-C3 debugger bridge:

```
python tools/rsp.py HOST [--port 1337] monitor "controller-debug on"
python tools/rsp.py HOST [--port 1337] read 0x5C00 16
```

`monitor` sends a console command through `qRcmd`, such as
`controller-debug on` to trace every mailbox operation or `metadata` for the
OTA build tag; `read` reads memory with `m`. The port defaults to the FuseX
GDB port 1337; the cartridge's RSP port is not established. The debugger is
unauthenticated on the LAN, so use it only on a trusted network. The client
refuses `wifi-connect`, because the firmware logs the Wi-Fi password in clear.
Delivery stays TNFS pull.

## BASIC command traps

- TAP: `%tapein "file.tap"`, then `LOAD ""`.
- Raw bytes: `%aload "file.bin" CODE address`.
- BASIC `.zx`: `%load "file.zx"`.
- A machine-code routine invoked by BASIC `USR` returns its numeric result in
  **BC**, not HL. A loader using `IF USR address THEN STOP` must return BC=0 on
  success and a nonzero BC on failure.
- Text stream: `%open #4,"file","r"`, not `%fopen`.
- File browser: select slot 0 before `%browser`; `/sys/bin` is on local XFS.

## Community resource staging

The tested product artifacts become an official HTTPS resource with one
deterministic command; see `porting.md` for the namespace and updater contract:

```
python tools/package_resource.py path/to/resource-package.json path/to/public-resource
```

The destination must be new or empty. Publish its generated `boot.zx`, payload,
`package.json`, `index.txt` and host-root `index.html` unchanged. Verify that
the HTTPS **directory root** returns HTTP 200, then `index.txt`, `boot.zx` and
`package.json`. Submit that canonical root at
`https://spectranext.net/submit-resource.html`. GitHub Pages requires
`index.html` at the mounted directory or the cartridge reports ENOENT. An
optional TinyURL-class path-preserving alias may be used only for typing; do
not submit it to the Index. A TAP remains media and is not directly
`%load`-able: the remote `boot.zx` is the community-facing entry point.
