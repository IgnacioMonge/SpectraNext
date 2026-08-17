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

## Delivery

The cart stays in the Spectrum edge connector. USB-C on the cart is
a **second** plug, for the PC. You do not pull the cart out to use
`spx`. For GDB / a parked cable, leave USB-C connected.

There is no BridgeZX here. BridgeZX writes an **SD** over Wi-Fi.
This cart’s disk is **XFS**. Two official ways to get a TAP onto
the machine:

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

`spx` writes XFS over USB CDC on hardware, TCP on FuseX.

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

## GDB

```
z88dk-gdb -d <COM-port> -x program.map
z88dk-gdb -h <host> -p <port> -x program.map
```

Compile with `-debug` and `-m`. RAM (`≥ $4000`): four software
breakpoints (`RST $08`). ROM (`< $4000`): one hardware breakpoint.

On a trap the cart maps debugger code at `$0000–$0FFF`. The Z80 is
not halted; it runs a stub.
