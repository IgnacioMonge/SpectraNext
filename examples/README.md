# Spectranext examples

Short, complete C programs for a Classic 48K ZX Spectrum with the
Spectranext cartridge. Each one is a single file that uses only the public
headers in [`driver/`](../driver) and links the driver archive, as your own
program would. Copy one as the starting point for a new project.

| Example | What it shows | Needs |
| --- | --- | --- |
| [`detect`](detect/detect.c) | Detect the cartridge; the [quick start](../docs/driver.md#build-your-first-tap) program | Any firmware |
| [`status`](status/status.c) | Firmware build, controller readiness, Wi-Fi state and IPv4 address | Firmware 1.0 or later for the build string |
| [`https_get`](https_get/https_get.c) | HTTPS request through the cartridge's TLS offload; the poll, receive and close loop for any TCP stream | Wi-Fi and Internet access |
| [`counter`](counter/counter.c) | A run counter saved in local XFS flash with an atomic replacement, so it survives power-off | Local XFS in slot 0 |
| [`clock`](clock/clock.c) | UTC date and time from an SNTP server | Wi-Fi and Internet access |
| [`vault`](vault/vault.c) | Import a disposable value, verify an approved read after restart, or delete the test entry | Firmware 2.1, a phone on the LAN for import |

## Build

Install z88dk, GNU Make and Python 3.9 or newer
([toolchain](../docs/toolchain.md#sdk-and-build-prerequisites)). From the
repository root:

```sh
make -C examples
```

This builds the driver archive if needed and writes one TAP per example to
`examples/build/`. `make -C driver check` builds the examples too, so they
always compile against the current API. To build one program by hand:

```sh
make -C driver library
zcc +zx -clib=sdcc_iy -Idriver examples/clock/clock.c -Ldriver/build/lib -lspectranext -o clock -create-app
```

## Run

Serve a TAP to the cartridge over Wi-Fi and load it from BASIC, as in
[Load the example on hardware](../docs/driver.md#load-the-example-on-hardware):

```sh
tools/dev deploy examples/build/clock.tap --name clock.tap
tools/dev tnfs
```

In PowerShell on Windows, use `tools\dev.cmd` instead of `tools/dev`.
Every example prints its result on the Spectrum screen and returns to BASIC.

## Rules the examples follow

These rules come from the [C API guide](../docs/api.md). Keep them when you
change an example.

- Check `spxn_detect() == 1` before any other driver call.
- Call `spxn_poll()` before every receive. One `SPXN_POLLIN` allows one
  `spxn_recv()`, and data arrives before a hangup is handled.
- `spxn_send()` can send fewer bytes than requested. `spxn_send_all()` sends
  the rest and calls your `spxn_send_idle()` while it waits.
- Close what you open before returning to BASIC: `spxn_close()` for sockets,
  `spxf_close()` or `spxf_close_all()` for files. The cartridge does not close
  them for you.
- Keep saves on local XFS and replace them with `spxf_replace_atomic()`, which
  commits the new data to flash before the old file disappears.
- Decide a file result by its return value. `spxn_rom_error()` adds the ROM's
  reason, such as `SPXN_ROM_ENOENT`, only for calls that report one.
- The z88dk Spectrum startup disables interrupts. A program that waits for
  the next frame with `HALT` adds `#pragma output CRT_ENABLE_EIDI = 0x03`;
  without it, `HALT` never returns.

## Test status

`make -C driver check` builds every example. In FuseX `1.10.1-fusex-0.3` with
stable firmware `1.5-540277fd`, `status`, `counter` and `clock` printed the
expected results. `https_get` waits inside `spxtls_connect()` there: the
FuseX TLS emulation omits the hostname the server needs
([TLS evidence](../docs/status.md#tls-12-client-binding-2026-08-20)).
No example has run on a physical cartridge yet. The
[hardware evidence](../docs/status.md) lists the driver operations that have.
