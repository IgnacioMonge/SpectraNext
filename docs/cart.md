# Cart services

Spectranet already has sockets and VFS. These are the Spectranext
additions a comms layer actually uses.

## Detect

Not a `$3EF0` operation. Probe `CTRLREG` `$033B` bit 7 using the fixed SDK
sequence:

1. Read `$033B`, save bits 3–7, and retain only bit 3 in the first probe write.
2. Write bit 7 = 0. On Spectranext, a following read has bit 7 = 1.
3. Write bit 7 = 1. On Spectranext, a following read has bit 7 = 0.
4. If that inverted pair matched, leave the final write in place. The SDK's
   `spectranext_detect` fix deliberately does not restore the original byte on
   this path; doing so can page the cartridge in. On other hardware, restore
   the saved control bits. Bits 0–2 report the border on readback.

Write `$80` on that final Spectranext path, not `(saved & $08) | $80`: bit 3
is the programmable-trap enable and must end up **clear** (`memory.md`, "The
programmable trap"). Detect gates every driver entry point, so this is what
disarms the trap before the first paged call.

C: `spectranext_detect()` in `spectranext.h` (`__FASTCALL__`).

| Return | Meaning |
| --- | --- |
| `1` | Spectranext |
| `0` | Classic Spectranet |
| `-1` | No cartridge |

## `$3EF0` `SPECTRANEXT`

One jump-table slot. Operation in `A`. Carry set is error.

```asm
    ld   a, 0
    ld   de, ipv4_buf
    ld   ix, $3EF0
    call IXCALL          ; $3FFD
    jr   c, error
```

| A | Operation | In | Out (carry clear) |
| --- | --- | --- | --- |
| 0 | Controller status | `DE` → 4-byte IPv4 | `B` = controller status, `C` = Wi-Fi state, IPv4 **host** order at `(DE)` |
| 1 | Wi-Fi scan | — | `A` = count |
| 2 | Scanned AP | `C` = index, `DE` = buffer ≥ 71 on current firmware | SSID[64], BSSID[6], signed RSSI at offset 70 |
| 3 | Connect AP | `HL` = SSID, `DE` = password, `BC` = six-byte BSSID or 0 on current firmware | — |
| 4 | Disconnect | — | — |
| 5 | DNS | `HL` = hostname, `DE` → 4 bytes | IPv4 **host** order at `(DE)`, except `1.4-5217bab9` (below) |
| 6 | Legacy engine call, deprecated by the manufacturer since 2.0 but still available | `HL` = input path with mount prefix (`N:path`), or without one for the current slot (`1.4-5217bab9`), `DE` = output path on RAM XFS, `BC` = argv operation string, space-separated; all NUL-terminated | — |
| 7 | Controller text/message | `HL` = buffer ≥ 128 | 128-byte NUL text at `(HL)`; 1.1 returns pending flag in `A` |
| 8 | XFS range to cartridge RAM | `HL` = packed 139-byte request | actual count in `DEHL` |
| 9 | Settings read | `HL` = buffer, `BC` = capacity | 16-byte payload; length in `BC` |
| 10 | Settings write | `HL` = payload, `BC` = length | protected settings update; not a normal backend operation |
| 11 | Diagnostics | `HL` = 10-byte output | bootloader version, policy, lock reason, safety support |
| 12 | Upgrade | — | may initiate an upgrade; not a capability probe |
| 15 | Firmware version (1.0+) | `HL` = buffer ≥ 32 | NUL build version, e.g. `1.1-88b77c01`. OTA `1.4-5217bab9` returns `1.4-82a28c20`, the controller-page tag, not the OTA tag; OTA `1.4-32d4e8c5` returns its own tag |
| 22 | Extended engine call (2.0+) | Same registers as operation 6; input path up to 511 bytes plus NUL | — |

The former `cp 0` … `cp 7` description was specific to the old 0.8 image.
SDK 0.1.3 exposes operations 8–12 and 15 too. The native input API uses
operation 14 for gamepad status and 23 for the I/O expander. Vault uses
the signed module via `MODULECALL`. [SDK 2.1 contracts](firmware-2.1.md).
No clock operation is declared by the reviewed SDK; SNTP remains the backend
time source. Unsupported operations return carry; do not probe mutating IDs.

C wrappers are in `spectranext.h`, linked from `libspectranet` /
`libspectranet_np`. They are `__z88dk_callee` except detect.

### Op 6, `spectranext_enginecall()`

Bound 2026-08-19 from two independent sources that agree: the stock ROM
dispatcher at `$0ED9`, and `docs.spectranext.net/api/libraries/spectranext`.

`int8_t spectranext_enginecall(const char *input, const char *output,
const char *operation)` runs a named engine call on the controller with
argv-style arguments. Input and output are **file paths, not memory
buffers**: the Z80 writes the JSON to XFS, names an output path on the
RAM layer, and reads the result back through the VFS (`storage.md`).

Errors come back as carry set with a negative `int8_t` in `A`: `-1`
unknown engine, `-2` I/O, `-3` JSON parse, `-4` JSONPath, `-5`
non-scalar match, `-6` bad argv. For the `cp`, `rm` and `lz4` engines of
`1.4-5217bab9`, `-3` means bad arguments, not a JSON parse error.

The legacy operation copies at most 128 bytes from `HL`, 128 from `DE` and
256 from `BC`, including terminators. Operation 22, from firmware 2.0, extends
the input field at `HL` to 512 bytes, which leaves room for long signed
download URLs. `spxengine_call()` selects operation 22 on reviewed 2.0 and 2.1
builds and operation 6 on earlier firmware.
[Manufacturer's compatibility note](https://docs.spectranext.net/api/enginecall#firmware-and-command-compatibility).

`driver/spxengine.c` exposes this as the optional zero-copy
`spxengine_call(input, output, operation)` API. It accepts a mount-prefixed
input path or one without a prefix, which uses the current slot (`rm` accepts
only that form), and validates all three mailbox bounds before entering the
ROM. The raw controller errors remain available through `spxn_rom_error()`;
the public return value translates them into the disjoint `SPXENGINE_*` range
`-30..-38`. A `-3` from `cp`, `rm` or `lz4` becomes `SPXENGINE_EARGV`.
The `zip` engine in beta `1.6-5fa04408` uses `-3` for an invalid archive
or a missing or ambiguous member. The wrapper maps that to `SPXENGINE_EARCHIVE`
and maps `-8` (HTTP 429) to `SPXENGINE_ERATELIMIT`. A build without the ZIP
engine returns the ordinary unknown-engine error. [ZIP operations](https://docs.spectranext.net/api/enginecall#zip-engine).
Use `"jsonpath $.field"` for JSONPath; the generic operation string avoids a
resident 256-byte concatenation buffer and permits other controller engines.

Firmware from the `1.6-5fa04408` beta onward accepts `image 256 192 scr resize=bilinear`
(`SPXENGINE_IMAGE_SCR`) on PNG/JPEG input. The controller's self-test expects
a 6,912-byte SCR. Raw `-3` from `image` maps to `SPXENGINE_EARGV` in both
the blocking call and the asynchronous result. Use `SPXENGINE_EENGINE` to
select a preconverted asset on firmware without that engine.

### Asynchronous engine calls

Link `spxengine.c`, `spxengine_async.c`, `spxengine_async_rom.asm` and the
regular ROM bridge. `spxengine_async(input, output, operation)` copies the
bounded strings into channel 1 and returns `SPXN_OK` when the request has been
submitted. Call `spxengine_result()` once per foreground iteration. It returns
`SPXENGINE_PENDING` (0), `SPXENGINE_DONE` (1), or a negative driver error.
An accepted request retains ownership until the result has been collected.
Subsequent polls return that result until another request is accepted.

The module reserves channel 1. It can be linked with default channel-0
matchmaking. Linking with `SPXMATCH_CHANNEL1` is rejected. Use the same
ROM-held assembler settings as the bridge in both units. Ordinary
`spxengine_call()` direct-source users link the synchronous module and
the ROM bridge. The selective library shares the firmware classifier.
[Author's API](https://docs.spectranext.net/api/libraries/spectranext#spectranext_enginecall_async--spectranext_enginecall_result).

The Z80 module checks the operation-6 vector, argument copier and command
submission code in controller page `$48` on first use. The reviewed 1.4, 1.5
and 1.6 images have CRC16 `$E466` across those 67 bytes. Beta 2.0 uses
operation 22 and CRC16 `$FEC8` over its vector, copier and submission helper.
Stable 2.0 and all three reviewed 2.1 images match this signature.
An unrecognized layout returns
`SPXN_ENOTSUP` before any mailbox write. The stable 1.5 RP2350 task sets up
channel 1 at `0x10047398` and channel 0 at `0x10047F12`. The shared engine
path stores its signed error at payload offset `$200` (`0x100476DE`).

The `spxengine_async_on(channel, ...)` and `spxengine_result_on(channel)`
entry points retain one pending/completed result per channel. Reserve channel
0 exclusively when using it. On the reviewed 2.0 and 2.1 builds both channels
accept 511 input bytes and store the signed result at payload offset `$380`.
[Firmware layout](firmware-2.0.md) · [SDK 2.1 contract](firmware-2.1.md#engines-and-sdk-tools).

In the original API 0.15 `sdcc_iy` test composition, adding async to a synchronous caller cost
409 linked bytes including 7 bytes of state. With emulated paging helpers,
a cached pending poll took 1,134 Z80 T-states (0.32 ms at 3.5 MHz). The
first short submission including detection took 33,282 T-states (9.51 ms).
These timings cover the assembly entry point and its test paging helpers.
Caller-side validation and controller processing are outside the measurement.

The 0.17 async module uses 12 bytes of state across both channels. On the 2.0
layout with ordinary paging and IFF enabled, the same CPU harness measured
49,022 T-states for the first short submission, 2,306 for a subsequent
submission and 1,190 for a pending poll.

The Classic 48K FuseX proof requested a JSON file from a loopback HTTP server
that delayed its response by one second. The foreground loop ran 51 times
while the request was pending. Its longest interval between polls was one
50 Hz frame (20 ms). Poll 52 collected the result and the proof read back
`42`. [Reproduction commands](backend-implementation-plan.md#repetir-las-pruebas-de-una-sesión).

### Ops 7 and 15: messages and firmware identity

Older controller builds supplied the banner the Launcher printed as `FuseX: OK`.
Firmware 1.1 uses operation 7 for queued messages; reading may consume one and
an empty string is valid. `driver/spxinfo.c` preserves the raw diagnostic API:
the byte in A plus opaque, NUL-terminated 128-byte text. Use
`spxinfo_version()` (operation 15), not this text, for firmware identity.

Checked in the shipped 1.1 controller binary: operation 7 still takes **HL**,
saves it, and copies 128 bytes to that destination before returning the pending
byte in A. The vendor syscall summary says DE and is inconsistent with the
binary. Operation 15 takes HL and copies the NUL-terminated build version.
Exact provenance and offsets: [firmware 1.1 review](firmware-1.1.md). In OTA
`1.4-5217bab9` that string is the controller page's own tag, `1.4-82a28c20`
(page `$48` `$2059`–`$2066`), not the OTA tag. In OTA `1.4-32d4e8c5` the two
tags match. Do not identify an OTA build from this string.

### Op 21: controller strings

Firmware 1.2 adds operation 21: C = string ID, B = capacity with NUL, HL =
destination outside Page B. IDs: 0 serial, 1 version, 2 matchmaking name,
3 peer serial, 4 peer name, 5 initiator serial; 3–5 exist only during an
established match. A mailbox failure and older firmware both return carry
with A = 1.
`spxinfo_string()` wraps it. Offsets and failure modes:
[firmware 1.2 review](firmware-1.2.md).

Wi-Fi results now require 71 bytes; a legacy 64-byte SSID destination is too
small for the current ROM. `BC=0` explicitly requests a join without BSSID.
`spxwifi` now exposes these management operations as an optional module.
It clears the full result so legacy SSID-only ROMs leave zero BSSID/RSSI,
and uses caller-owned fixed-width credentials to cover both 64-byte text reads.
Legacy joins ignore the BSSID hint. [API and proofs](wifi.md).

### The controller mailbox

Firmware 1.1 maps controller page `$48` into Page B at `$2000`. Its first
`$800` bytes hold Z80 code. Channel 0 uses payload `$2800..$2BFB`, command
`$2FFE` and status `$2FFF`; raw channel 1 uses payload `$2C00..$2FFB`, command
`$2FFC` and status `$2FFD`. Each payload is 1020 bytes. Submit status `$FF`
before command, keep a busy channel untouched, and consume the response before
reuse. The second channel is not a second socket or permission to call from ISR.

Use `$3EF0` for existing backend calls. The old `$2000/$2001` mailbox layout
does not describe 1.1. The optional engine module reserves channel 1, bounds
each poll and restores the caller's paging. Applications set their own deadline. [Versioned layout source](https://github.com/speccytools/fusex/blob/30a3af3a6dd158bad04a5339e6f43d0e71d5e133/peripherals/nic/spectranext_controller_layout.h).

`spxmatch` already posts asynchronous commands on channel 0, whose submit
helper has no busy check (page `$48` `$21AD`, `1.4-5217bab9`). While its
command is pending, issue no other controller operation, `GETHOSTBYNAME` or
XFS read ([driver](driver.md)). Its optional `SPXMATCH_CHANNEL1` build uses
channel 1 instead; FuseX support for that is not established.

Op 5 IPv4 is host order, except in `1.4-5217bab9`: there op 5 and
`GETHOSTBYNAME` run the same code (`$0F39`, `ld a,5 / jp $0F29`) and copy the
four reply bytes verbatim. `CONNECT` wants big-endian. Prefer
`GETHOSTBYNAME` (`$3E27`) when the next call is `CONNECT`.

## Destination ports that are not raw TCP

| Port | What `CONNECT` actually starts |
| --- | --- |
| **443** | TLS 1.2 client. Handshake, SNI, CA check, encrypt/decrypt on the cart. The Z80 sees plaintext application bytes. Failure is a failed `CONNECT` / socket error. No extra syscall. |
| **22** | SSH client offload, with a `\r\n` control phase before the shell: `TRUST?` (accept the host key), `PASSWORD?`, then `CONNECTED` or `ERROR ...`. One session at a time. Not a raw byte stream. |

Without a selector, TLS is only destination port 443 and SSH only 22, client
side. Port 8883 is not TLS by itself. Port 1883 is plaintext TCP.

In `1.4-5217bab9`, `SOCKET` with `C` = 1 and `D` = `$FF` stores `E` as the
socket's protocol byte (`$05DC`–`$05E5`). The RP2350 then starts TLS for
`E` = `$F0` and SSH for `E` = `$F1` on any destination port, as the vendor's
`tls-custom-port` and `ssh-custom-port` self-tests do.
`spxtls_connect_port()` (443 plain, other ports `DE` = `$FFF0`) and
`spxssh_connect()` (22 plain, other ports `DE` = `$FFF1`) use that selector.
Neither is hardware-proven yet.

SNI and certificate hostname validation depend on the controller's reverse
DNS cache. Resolve the hostname with `GETHOSTBYNAME` immediately before
`CONNECT` to the resulting address. `spxtls_connect()`,
`spxtls_connect_port()` and `spxssh_connect()` own that ordering and do not
expose a connect-by-IP shortcut.

A comms layer that opens “a TCP socket” must not treat 443 or 22 as
an ordinary stream unless the caller asked for those offloads.

## XFS (load and store)

Four VFS mount slots (0–3). Switch slot with `SETMOUNTPOINT` / `%fs`.
Paths are not prefixed with `0:`.

Slot 0 is `xfs://ram/` at boot. That mount includes:

| Layer | Role |
| --- | --- |
| ROMFS | Firmware, read-only (`/sys/bin`, …) |
| Flash | 4 MB. Survives power loss after commit. |
| RAM | 4 MB PSRAM. Uploads and scratch. Cleared on power-off. |
| USB (1.1, revision C) | Removable persistent storage when available; no flash commit required. |

Current 1.1 documentation specifies lookup **USB > RAM > flash > ROMFS**.
New files/replacements go to USB when present, otherwise RAM. Commit a visible
RAM-backed path with `spx commit`, `fscommit()` or `CHMOD` flag `$8000`
(`32768` in BASIC `%chmod`). USB files already persist and do not get copied
to onboard flash by commit. These rules differ from earlier accepted overwrite
recipes: [renewed persistence acceptance](firmware-1.1.md#storage-requires-renewed-acceptance)
is required before extending our hardware guarantees.

At most four files or directories open at once. VFS handles are not
socket fds. ROM-level file calls are `storage.md`.

HTTP(S) mounts cannot store files. Firmware 2.1 can send
[GET and POST requests](firmware-2.1.md#http-requests-through-files) through
them. They are not required to open a TCP socket.

Firmware 1.1 also provides SFTP mounts and optional DivMMC `esxdos://` mounts.
The generic `spxmount_mount()` forwards protocol/credentials already; no new
network client belongs in the driver. SFTP write access depends on the server
account. Neither remote files nor USB files use the onboard RAM-to-flash commit
transaction. Physical SFTP/USB acceptance is pending.

## Stdout

`ld bc,$043B` / `out (c),a` writes one character to the host console
(via XFS `/stdout` when USB is connected). C: `libterm` and `printf`.
