# Toolchain

## SDK

https://github.com/spectranext/spectranext-sdk

Windows:

```
git clone https://github.com/spectranext/spectranext-sdk
cd spectranext-sdk
.\install.bat
```

Load `source.ps1` in the shell or IDE that builds.

In CMake, `spectranext_sdk_init()` must run **before** `project()`.

`spectranext_add_extra_outputs(name)` adds `name_upload_bin`,
`name_upload_tap`, and optional autoboot targets.

After `source.ps1`: `SPECTRANEXT_SDK_PATH`, `ZCCTARGET=zx`, `z88dk`
and `spx` on `PATH`.

## Development loop

Policy for this workspace, not a vendor limitation:

- **The cart is never removed.** Insertion wear and powered-insertion
  accidents damage both the cart and the edge connector.
- **No USB-C to the cart while the Spectrum is powered.** Tying a
  Spectrum's ground to a PC's through a USB cable invites shorts and
  supply overload.

So the hardware path is **Wi-Fi pull only**, and most iterations never
reach hardware at all. Three tiers, cheapest first:

| Tier | Where | How | Cost per iteration |
| --- | --- | --- | --- |
| A | FuseX on the PC | Drop the `.tap` in the RAMFS folder, or open it directly. `spx` over TCP and GDB also work here, no cable involved. Sockets, DNS, TLS, XFS and HTTP mounts are real; Wi-Fi management is stubbed (see below) | seconds, zero risk |
| B | Real hardware | PC serves `serve\` over TNFS (read-write) or HTTP (read-only); the Spectrum pulls with `%tapein` + `LOAD ""` | two typed commands |
| C | Real hardware (later) | Wi-Fi **push**: a resident receiver on the Spectrum listens on TCP and writes XFS | one PC command, nothing typed on the Spectrum |

Tier C is the BridgeZX equivalent. It cannot exist before the driver and
the XFS shim do (`driver.md`, `storage.md`), which makes it the first
useful program built on them rather than a prerequisite.

### Mount protocols

| Protocol | Access | On hardware | In FuseX |
| --- | --- | --- | --- |
| `xfs://ram/` | read-write | yes, slot 0 at boot | yes, backed by a host folder |
| `tnfs://host/` | **read-write** | yes | **no** — the emulator accepts only `xfs`, `http`, `https` |
| `http://host:port/` | read-only | yes | yes, real requests |
| `https://host/` | read-only | yes | yes |

TNFS is the only network protocol the Spectrum can **write** to, which
makes it the better hardware transport: builds go one way, and saved
games, config, and dumps come back to the PC with no cable.

### Tier B, in practice

PC, once per boot — TNFS (preferred, read-write):

```
.\tools\tnfs.ps1
```

or HTTP (read-only, enough for delivery alone):

```
.\tools\serve.ps1
```

Both serve `serve\`, resolve the LAN address themselves, and refuse to be
quiet about a missing firewall rule. One-time each, in an **elevated**
shell:

```
New-NetFirewallRule -DisplayName 'Spectranext TNFS 16384' -Direction Inbound `
  -Action Allow -Protocol UDP -LocalPort 16384 -RemoteAddress 192.168.0.0/24 -Profile Any
New-NetFirewallRule -DisplayName 'Spectranext HTTP 8000' -Direction Inbound `
  -Action Allow -Protocol TCP -LocalPort 8000 -RemoteAddress 192.168.0.0/24 -Profile Any
```

Requests from the PC itself never touch those rules, so "it works in my
browser" proves nothing about the Spectrum. What does prove the PC side:

```
python tools\tnfs_probe.py
```

It mounts, lists, writes a file, checks the bytes landed in `serve\`, then
deletes it. Verified 2026-08-17 against `tnfsd` v24.0522.1, protocol 1.2.
If that passes and the Spectrum still fails, the fault is the firewall or
the Spectrum side, not the server.

`tnfsd` binds every interface on its own, so TNFS has no equivalent of
the `--bind 0.0.0.0` trap. Its port is **UDP** 16384.

Spectrum, once per session (after a reset):

```
%mount 3, "tnfs://192.168.0.211/"
%fs 3
```

or, against the HTTP server:

```
%mount 3, "http://192.168.0.211:8000/"
%fs 3
```

### Two-line mount after boot

**`%save` and `%chmod` write to the *current slot*.** The loader ends on
`%fs 3`, so a `%save "boot.zx"` right after running it lands on the TNFS
server, not on the cart — confirmed by the file appearing in `serve\`.
The `%chmod` commit then went over TNFS too and returned `Operation
timeout`, because the XFS commit flag means nothing to a TNFS server.
Always `%fs 0` before saving or committing anything meant for the cart.
The same trap applies to anything an application saves.

**`%save "name" LINE n` is accepted**, and the autostart line is really
stored: the recovered `boot.zx` header carries line 20 as its start line.

Confirmed on hardware 2026-08-18:

- **`%load "file"` loads without running it.** `RUN` executes it. Proven
  by the missing `PAUSE`: with `%load` there was no wait at all, and
  after `RUN` the program paused, flashed the border blue (cart network
  activity) and loaded the TAP.
- Wi-Fi is already connected when the launcher appears, so mount failures
  here were never a timing problem.
- The `FS not mounted` right after `%load` fits the `.zx` carrying the
  state it was saved with: slot 3 was current at save time, and slot 3 is
  not mounted after a reboot. Save from `%fs 0`.

Other facts from the same session:

- A saved mount applied at boot can leave the slot half-mounted, so a
  later manual `%mount` reports `FS already in use` or I/O. Keep saved
  network mounts **off**.
- **Autoboot cannot run your `boot.zx`.** ROMFS shadows flash
  (`cart.md`), and the launcher already occupies that name, so a flash
  `boot.zx` is invisible at boot. The Filesystem Mounts autoboot toggle
  is the *launcher's*: turning it off leaves the machine booting to BASIC
  with nothing.

So the loop costs two lines after boot — `%load "boot.zx"` then `RUN` —
with this program on XFS slot 0:

```
 10 %umount 3
 20 %mount 3, "tnfs://192.168.0.211/"
 30 %fs 3
 40 %cat
 50 %tapein "app.tap"
 60 LOAD ""
```

```
%fs 0
%save "boot.zx"
%chmod "boot.zx", 32768
```

`%umount 3` first clears a half-mounted slot; on an empty slot it says
"Filesystem not mounted", which is harmless. The `%cat` at line 40 is the
proof: files listed means mounted. If not, `RUN` again — no reboot, no
power cycle. `%chmod` with 32768 is the XFS commit flag, so the file
survives power-off (`cart.md`).

Save the program from `%fs 0`, so the `.zx` does not carry slot 3 as its
current filesystem.

```
.\tools\deploy.ps1 ..\MirrorShift\build\MIRSHIFT.tap
```

Spectrum, per build:

```
%tapein "app.tap"
LOAD ""
```

The served name is constant and the mount fetches on open, so nothing
above changes between builds. If the cart ever serves a stale image,
deploy under a different name rather than fighting caches.

An agent's whole job in this loop is: build, `deploy.ps1`, tell the
human to press the two keys. Nothing on the Spectrum can be automated
from the PC until tier C exists.

## Delivery

The cart stays in the Spectrum edge connector. USB-C on the cart is
a **second** plug, for the PC. It is not used on hardware in this
workspace (see the policy above); `spx` over TCP against FuseX is.

There is no BridgeZX here. BridgeZX writes an **SD** over Wi-Fi.
This cart’s disk is **XFS**.

The vendor's own upload methods
(https://docs.spectranext.net/development/syncing-with-computer) are both
USB, so both are out of policy here:

| Method | Transport | Note |
| --- | --- | --- |
| Browser file manager at https://device.spectranext.net | Web Serial over **USB CDC** | Drag and drop, plus "Commit To Flash". The simplest method that exists, and the one the cable rules out |
| `spx put` / `get` / `commit` / `reboot` / `autoboot` | **USB CDC** on hardware, TCP on FuseX | Same story; against FuseX it is fine |

Nothing there pushes over Wi-Fi. The wireless paths are the mounts below.

Two official ways to get a TAP onto the machine:

### Wi-Fi, no USB (daily hardware)

The Spectrum **pulls** the file. Serve the build folder on the PC
(HTTP for the LAN, or TNFS). Slot 3 is the usual app mount.

On Windows, `python -m http.server 8000` may listen on IPv6 only
(`::`). The Spectrum is IPv4. Bind explicitly:

```
python -m http.server 8000 --bind 0.0.0.0
```

A Spectrum `%mount` I/O error with a working browser on this PC is
usually that bind (or the firewall). This Ethernet profile is
**Public**; inbound TCP 8000 is often blocked. Allow port 8000
inbound (elevated) or set the LAN profile to Private.

```
%umount 3
%mount 3, "http://192.168.1.20:8000/"
%fs 3
%aload "app.tap"
```

HTTP(s) fetches on open. Rebuild on the PC, `%aload` again. No
remount unless the URL changes. Plain HTTP is the documented local
test form; HTTPS is for public trees.

`%mount "http://…"` without a slot is Spectranext-only (picks a free
slot and switches `%fs`). Prefer the explicit slot if you also keep
XFS on 0.

This is the comfortable analogue of BridgeZX: cart stays in, no
cable dance. It is pull (BASIC load), not push (PC client).

Checked on hardware (2026-08-17, +2/+3, `192.168.0.211:8000`):

```
%mount 3, "http://<pc-ip>:8000/"
%fs 3
%cat
%tapein "ok.tap"
LOAD ""
```

`%cat` listed the HTTP directory. `%tapein` + `LOAD ""` ran the TAP.
`%umount 3` on an empty slot reports “Filesystem not mounted” — ignore.

Do **not** use `%aload "file"` alone. `%aload` is only
`%aload "file" CODE address` (raw bytes). A `.tap` is
`%tapein` then Sinclair `LOAD ""`. A `.zx` / `boot.zx` is `%load`.
Open a text stream with `%open #4,"file","r"` (not `%fopen`).

`%fs n` only **selects** slot n. It does not mount.

On this firmware, **Filesystem Mounts** is an item of the **boot
launcher**, not of the Magic/NMI menu. `%fsconfig` was not present.

Observed on hardware: boot prints `Mount 3:http://192.168.0.211:8000`
but afterwards `%fs 3` + `%cat` is **not mounted**. The same URL
works with a later `%mount 3, "http://192.168.0.211:8000/"`. Treat
HTTP automount at boot as unreliable (Wi-Fi or the PC HTTP server
often not ready yet). After BASIC, mount slot 3 again by hand. XFS
on slot 0 does come up at boot.

`%browser` uses the **current** slot. After `%fs 3` it looks on
slot 3. The browser TAP is on XFS slot 0 (`/sys/bin`). From BASIC:

```
%fs 0
%browser
```

or File Browser **from the launcher** (after a reset; mounts come
back if they were saved in Filesystem Mounts).

```
%fs 0
%tapein "/sys/bin/browser.tap"
LOAD ""
```

The launcher is a boot program. Magic is a different (NMI) menu.
There is no documented “return to launcher” other than reset. Reset
is acceptable once Filesystem Mounts has the HTTP URL saved.

### USB `spx` (FuseX, GDB, persist)

`spx` writes XFS over USB CDC on hardware, TCP on FuseX. **Hardware USB
is out of policy here**; treat this subsection as the FuseX path plus
the reference for what USB would do.

```
spx put build/app.tap /app.tap
spx reboot
```

Then `%aload "app.tap"` from slot 0 (`xfs://ram/`). `spx commit`
keeps the file across power-off. `spx autoboot` boots slot 0.

GUI: https://device.spectranext.net (Chrome / Edge, hardware USB).
CMake `*_upload_tap` is the same `spx`.

A Wi-Fi **push** (PC app → cart, like BridgeZX) does not exist. It
would be a later program on our driver that writes XFS. The official
Wi-Fi path is the mount above.

## FuseX

https://github.com/speccytools/fusex/releases/latest

Enable the Spectranext cartridge and the GDB server. The SDK and
`spx` use the same path as hardware (TCP instead of USB).

This is FuseX with Spectranext, not stock Fuse.

### Setup

Two switches and one folder. Either use the launcher, which sets both:

```
.\tools\fusex.ps1
.\tools\fusex.ps1 -Tap ..\MirrorShift\build\MIRSHIFT.tap
```

or click them once in the GUI (they persist in `%USERPROFILE%\fuse.cfg`):

| What | Where | Note |
| --- | --- | --- |
| Cartridge on | `Options` → `Peripherals` → `General…` → checkbox **Spectranet** | The label still says Spectranet; the emulation is Spectranext, and `detect` reports Spectranext |
| Debug server on | `Machine` → `Advanced (gdbserver) Debugger…` | Port 1337. Needed for `spx` over TCP and for `z88dk-gdb` |
| Machine | `Machine` → `Select…` | `48` matches what the cart leaves the host in. `plus2a` / `plus3` match the hardware sessions |

Command-line equivalents: `--spectranet`, `--gdbserver-enable`,
`--gdbserver-port 1337`, `--machine 48`. Leave `Spectranet disable`
unchecked; that switch simulates the cart's disable jumper.

Paths on Windows (`compat/win32/paths.c` returns `%USERPROFILE%` as the
config path):

| Path | Role |
| --- | --- |
| `%USERPROFILE%\xfs` | The cart's `xfs://ram/`. Created on first run; `tools\deploy.ps1` copies builds here |
| `%USERPROFILE%\fuse.cfg` | Saved settings |
| `%USERPROFILE%\roms` | Extra ROMs. `spectranet.rom` ships with the install and needs no setup |

### What it emulates

Read from the fork's sources 2026-08-17
(`peripherals/nic/spectranext_controller.c`, `peripherals/fs/xfs.c`,
`peripherals/security/`, `peripherals/spectranet.c`).

| Surface | In FuseX |
| --- | --- |
| Detect (`$033B` bit 7) | Reads back inverted, so `detect == 1`: it presents as Spectranext, not classic Spectranet |
| Sockets, W5100 | Real host sockets |
| `GETHOSTBYNAME`, `$3EF0` op 5 | Real DNS (`getaddrinfo`) |
| TLS on destination 443 | Real, mbedTLS on the host |
| SSH on 22 | Implemented, with a host identity file |
| XFS, `xfs://ram/` | Real, backed by a host folder |
| HTTP / HTTPS mounts | Real requests (HEAD then GET) |
| Host stdout (`$043B`) | Implemented |
| GDB server | Port 1337, with `spx`-style file operations over the same link |

Stubbed — the emulator has no radio:

| `$3EF0` op | Stub behaviour |
| --- | --- |
| 0 controller status | Always operational, always "IP obtained", IPv4 = the host's |
| 1 Wi-Fi scan | Always exactly one AP, named `spectranext` |
| 2 scanned SSID | That one fake name |
| 3 connect AP | Always succeeds; SSID and password ignored |
| 4 disconnect | Flips the state variable only |

So a Wi-Fi setup screen, a weak signal, a wrong password, a dropout, and
real throughput cannot be exercised here. Everything else — including
the exact HTTP mount used for hardware delivery — can.

### RAMFS folder

`File` → `Open Extra Folders` → `Spectranext RAMFS` opens the host
folder that backs `xfs://ram/` (`<config path>/xfs`; the config path is
created on first run). Dropping a build there is the emulator's whole
delivery step: no HTTP server, nothing typed on the Spectrum.

## GDB

```
z88dk-gdb -d <COM-port> -x program.map
z88dk-gdb -h <host> -p <port> -x program.map
```

Compile with `-debug` and `-m`. RAM (`≥ $4000`): four software
breakpoints (`RST $08`). ROM (`< $4000`): one hardware breakpoint.

On a trap the cart maps debugger code at `$0000–$0FFF`. The Z80 is
not halted; it runs a stub.
