# Cart services

Spectranet already has sockets and VFS. These are the Spectranext
additions a comms layer actually uses.

## Detect

Not a `$3EF0` operation. Probe `CTRLREG` `$033B` bit 7 using the fixed SDK
sequence:

1. Read `$033B`, save it, and retain only bit 3 in the first probe write.
2. Write bit 7 = 0. On Spectranext, a following read has bit 7 = 1.
3. Write bit 7 = 1. On Spectranext, a following read has bit 7 = 0.
4. If that inverted pair matched, leave the final write in place. The SDK's
   `spectranext_detect` fix deliberately does not restore the original byte on
   this path; doing so can page the cartridge in. On other hardware, restore
   the saved byte before continuing with the classic detection path.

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
| 2 | Scanned AP | `C` = index, `DE` = buffer ≥ 71 | SSID bytes 0–63, BSSID bytes 64–69, signed RSSI in dBm at byte 70 |
| 3 | Connect AP | `HL` = SSID, `DE` = password, `BC` = six-byte BSSID pointer or 0 | — |
| 4 | Disconnect | — | — |
| 5 | DNS | `HL` = hostname, `DE` → 4 bytes | IPv4 **host** order at `(DE)` |
| 6 | Engine call (JSONPath) | `HL` = input path with mount prefix (`N:path`), `DE` = output path on RAM XFS, `BC` = argv operation string, space-separated; all NUL-terminated | — |
| 7 | Controller info | `HL` = buffer ≥ 128 | 128-byte NUL string at `(HL)`, status byte in `A` |

Operation `8` and above return carry immediately: the dispatcher is a
`cp 0` … `cp 7` chain. There is **no** operation that reports time
(`porting.md`, question 2).

C wrappers are in `spectranext.h`, linked from `libspectranet` /
`libspectranet_np`. They are `__z88dk_callee` except detect.

### Extended Wi-Fi results

Verified 2026-09-30 against the vendor's
[library API](https://docs.spectranext.net/api/libraries/spectranext#spectranext_wifi_get_access_point).
That page documents the 71-byte result and optional BSSID argument for connect.
The public SDK header at `0a7b10e` and the syscall overview still describe the
older name-only result and two-argument connect wrapper; do not derive buffer
sizes or the current register contract from those older declarations.

Allocate all 71 bytes even when only the name is wanted. Zero the seven metadata
bytes before each scan-result call so a firmware that writes only the original
64-byte name cannot leave stale data. RSSI 0 and an all-zero BSSID mean metadata
is unavailable. Pass `BC=0` for manual SSIDs or an unknown BSSID; a scanned BSSID
can select the intended AP among duplicate names. This extension has no security
or authentication-mode field: do not infer an open network from missing metadata.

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
non-scalar match, `-6` bad argv.

The ROM copies the three arguments into the controller mailbox before
issuing the command, which caps them: 128 bytes from `HL`, 128 from
`DE`, 256 from `BC`.

`driver/spxengine.c` exposes this as the optional zero-copy
`spxengine_call(input, output, operation)` API. It validates the mount-prefixed
input path and all three mailbox bounds before entering the ROM. The raw
controller errors remain available through `spxn_rom_error()`; the public
return value translates them into the disjoint `SPXENGINE_*` range `-30..-36`.
Use `"jsonpath $.field"` for JSONPath; the generic operation string avoids a
resident 256-byte concatenation buffer and permits other controller engines.

Op 7 is not vendor-documented; its shape is disassembly only. The
Launcher uses it for the banner it prints as `FuseX: OK`.
`driver/spxinfo.c` exposes it as an optional raw diagnostic surface: a status
byte plus an opaque 128-byte NUL-terminated identity string. The driver does
not parse or version-gate on the text.

### The controller mailbox

Both undocumented ops use the same transport, which is worth knowing
when reading a disassembly: page `$48` is mapped into window `$2000`,
`$2000` is the command byte, `$2001` the status (the ROM writes `$FF`
and spins until the controller replaces it), and `$2002` onward the
payload. Do not drive it directly; use `$3EF0`.

Op 5 IPv4 is host order. `CONNECT` wants big-endian. Prefer
`GETHOSTBYNAME` (`$3E27`) when the next call is `CONNECT`.

## Destination ports that are not raw TCP

| Port | What `CONNECT` actually starts |
| --- | --- |
| **443** | TLS 1.2 client. Handshake, SNI, CA check, encrypt/decrypt on the cart. The Z80 sees plaintext application bytes. Failure is a failed `CONNECT` / socket error. No extra syscall. |
| **22** | SSH client offload, with a `\r\n` control phase before the shell. Not a raw byte stream. |

TLS is **only** destination port 443, client side. Port 8883 is not
TLS. Port 1883 is plaintext TCP.

SNI and certificate hostname validation depend on the controller's reverse
DNS cache. Resolve the hostname with `GETHOSTBYNAME` immediately before
`CONNECT` to the resulting address. `spxtls_connect()` owns that ordering and
does not expose a TLS-by-IP shortcut.

A comms layer that opens “a TCP socket” must not treat 443 or 22 as
an ordinary stream unless the caller asked for those offloads.

## XFS (load and store)

Four VFS mount slots (0–3). Switch slot with `SETMOUNTPOINT` / `%fs`.
Paths are not prefixed with `0:`.

Slot 0 is `xfs://ram/` at boot. That one mount shows three layers:

| Layer | Role |
| --- | --- |
| ROMFS | Firmware, read-only (`/sys/bin`, …) |
| Flash | 4 MB. Survives power loss after commit. |
| RAM | 4 MB PSRAM. Uploads and scratch. Cleared on power-off. |

Lookup: ROMFS, then flash, then RAM. New files go to RAM. Commit with
`spx commit`, or `fscommit()` / `chmod` with the XFS commit flag
(`32768` in BASIC `%chmod`).

At most four files or directories open at once. VFS handles are not
socket fds. ROM-level file calls are `storage.md`.

HTTP(s) mounts are read-only. They are not required to open a TCP
socket.

## Stdout

`ld bc,$043B` / `out (c),a` writes one character to the host console
(via XFS `/stdout` when USB is connected). C: `libterm` and `printf`.
