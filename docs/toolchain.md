# Toolchain and development loop

The repository supports Windows, Linux, and macOS. Platform detection belongs
to `tools/dev.py`; paths, IP addresses, executable suffixes, and firewall
commands do not belong in build instructions.

## Hardware safety

- The cart stays in the Spectrum. Insert or remove it only with the Spectrum
  powered off.
- Do not connect the cart's USB-C while the Spectrum is powered.
- Hardware delivery is Wi-Fi pull: TNFS first, HTTP as a read-only fallback.
- FuseX and `spx` are host-side conveniences. They do not change the hardware
  safety rule.

## One entry point

Python 3.9 or newer and only its standard library are required by the tools.
The canonical entry point is:

```
tools/dev <command>
```

On Linux/macOS that executable selects `python3` and falls back to `python`.
On Windows use the same logical launcher with native separators,
`tools\dev <command>`; `dev.cmd` selects `py -3` and falls back to `python`.

| Command | Role |
| --- | --- |
| `doctor` | Detect OS, CPU, LAN IPv4, compiler, TNFS, SDK, FuseX and RAMFS. |
| `bootstrap-tnfs` | Download the official native `tnfsd` into ignored `tools/tnfsd/`. |
| `build` | Run host tests and build the proof TAP for this host's collector IP. |
| `deploy PATH` | Copy a build to `serve/app.tap` and to FuseX RAMFS when found. |
| `tnfs` | Serve `serve/` read-write over UDP 16384. |
| `probe` | Mount, list, write and delete against a running TNFS daemon. |
| `http` | Serve `serve/` read-only over TCP 8000. |
| `proof` | Run the hardware collector; `--peer HOST:PORT` selects the FuseX diagnostic verdict. |
| `fusex` | Launch FuseX with the cart and GDB server enabled. |

Run this first on every checkout:

```
tools/dev doctor
```

The command exits non-zero only when the build essentials (`make`, `gcc`, or
`zcc`) are missing. TNFS, `spx`, and FuseX are reported separately because
they are optional for different parts of the loop.

### Machine-local overrides

Discovery should normally be enough. These environment variables handle
non-standard installations without editing a script or document:

| Variable | Meaning |
| --- | --- |
| `SPXN_LAN_IP` | IPv4 advertised to the Spectrum and compiled into the proof. |
| `TNFSD` | Full path to a manually installed TNFS daemon. |
| `FUSEX_EXE` | Full path to the FuseX executable. |
| `FUSEX_RAMFS` | Host directory backing FuseX `xfs://ram/`. |

Every command also accepts the relevant `--ip`, `--exe`, or `--ramfs` option
for a one-off override.

## SDK and build prerequisites

Official SDK: https://github.com/spectranext/spectranext-sdk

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
optional unless using its FuseX file/GDB channel.

For SDK CMake projects, `spectranext_sdk_init()` must run before `project()`.
`spectranext_add_extra_outputs(name)` adds upload and autoboot targets.

## Build and deploy

Build host tests and the standalone TAP:

```
tools/dev build
```

`make test` (also reached by `tools/dev build --test-only`) runs both C host
binaries and every Python suite under `tools/tests/`.

The command detects the current LAN address and compiles it into the proof as
four numeric octets. If the collector will run on another machine:

```
tools/dev build --collector 192.168.1.50
```

Deploy any TAP under the stable served name `app.tap`:

```
tools/dev deploy driver/build/proof.tap
```

The deploy command verifies the copy, prints its SHA-256, regenerates the HTTP
mount's `index.txt` from the actual served files, and copies the TAP to an
existing FuseX RAMFS when one is detected. Generated `app.tap` and `index.txt`
are ignored; no versioned proof TAP can become stale. The Spectrum command
never changes:

```
%tapein "app.tap"
LOAD ""
```

If a network mount ever returns a cached file, deploy once with `--name` and
use that new name instead of adding cache logic to the server. `--name` accepts
one filename, not a relative or absolute path; deployment cannot escape the
served and RAMFS roots.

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

TNFS is the real-cart development transport. FuseX 1.8.0-fusex-0.7 on macOS
was also observed using a loopback TNFS mount successfully; treat that as an
emulator-version capability, not as a substitute for the hardware path.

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

## Optional power-on mount

A committed `boot.zx` can remount the current development host after startup.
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
snapshots to the TNFS-served `spxn-regdump.bin` before entering either
known-blocking inbound path, then stops without calling ROM `CLOSE` or
`ACCEPT`. This hardware run is the binding proof; host tests and FuseX are not
substitutes.

## FuseX

FuseX is optional. Current prebuilt releases cover Windows and macOS; on Linux,
install/build it separately and set `FUSEX_EXE`. Launch it without hard-coded
paths:

```
tools/dev fusex
tools/dev fusex --tap driver/build/proof.tap
```

The launcher selects a 48K host, enables the Spectranext/Spectranet peripheral,
and opens the GDB server on 1337. Set `FUSEX_RAMFS` if its `xfs://ram/` host
folder is not discovered automatically.

FuseX emulates sockets, DNS, TLS on 443, XFS, HTTP(S) mounts, stdout, and the
GDB link. Its Wi-Fi operations are stubs. FuseX 1.8.0-fusex-0.7 on macOS was
also observed mounting `tnfs://127.0.0.1/`, reading the TAP and writing the
proof files back to the native TNFS daemon.

For an attached-cart diagnostic on the same host, enter `48 BASIC` from the
Spectranext resource index, build for loopback, and keep the guest listener
off the collector's host port:

```
tools/dev build --collector 127.0.0.1 --listen-port 2002
tools/dev deploy driver/build/proof.tap
tools/dev tnfs
```

In a second terminal, before loading the TAP, run:

```
tools/dev proof --peer 127.0.0.1:2002
```

Then mount `tnfs://127.0.0.1/` in FuseX and load `app.tap`. Diagnostic mode
keeps TCP 2000 open for the TAP, counts FuseX's two complete outbound sessions
even when their payloads are empty, and only then connects to the final guest
listener. It exits zero only for a valid version-2 44-byte dump with positive
`POLLCON`, safe `ACCEPT` refusal, the all-checks bit and the expected register
transition. It does not require the report bytes that this FuseX build drops.

This remains diagnostic rather than binding evidence: the tested FuseX build
accepted `SEND` calls but closed both host connections without delivering their
report bytes, returns `FF` and opens a dialog for unsupported raw W5100
control-register reads, and reports no VFS mtime. The listener state did
transition from `SR=$14` to `$17` with `IR.CON`.

The Windows-only runner and UI injection helpers
(`fusex_run.ps1`, `fusex_key.ps1`, `fusex_click.ps1`, and
`fusex_shot.ps1`) remain diagnostic utilities, not part of the portable loop.
The runner succeeds only after the terminal phase-B line
`FUSEX PASS diagnostic complete` and with no `FAIL` line anywhere in stdout.

## `spx` and GDB

`spx` uses USB CDC on hardware and TCP against FuseX. Hardware USB is outside
this workspace policy; `spx` is useful here only with FuseX.

```
z88dk-gdb -h <host> -p 1337 -x program.map
```

Compile with `-debug` and `-m`. RAM at `$4000+` permits four software
breakpoints; ROM below `$4000` has one hardware breakpoint. On a trap the cart
maps its debugger stub at `$0000-$0FFF`; the Z80 executes that stub rather than
being electrically halted.

## BASIC command traps

- TAP: `%tapein "file.tap"`, then `LOAD ""`.
- Raw bytes: `%aload "file.bin" CODE address`.
- BASIC `.zx`: `%load "file.zx"`.
- Text stream: `%open #4,"file","r"`, not `%fopen`.
- File browser: select slot 0 before `%browser`; `/sys/bin` is on local XFS.
