# Cart services

Spectranet already has sockets and VFS. These are the Spectranext
additions a comms layer actually uses.

## Detect

Not a `$3EF0` operation. Probe `CTRLREG` `$033B` bit 7, then restore
the original byte:

1. Read `$033B`, save it.
2. Write bit 7 = 0. On Spectranext, a following read has bit 7 = 1.
3. Write bit 7 = 1. On Spectranext, a following read has bit 7 = 0.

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
| 2 | Scanned SSID | `C` = index, `DE` = buffer ≥ 64 | NUL name at `(DE)` |
| 3 | Connect AP | `HL` = SSID, `DE` = password | — |
| 4 | Disconnect | — | — |
| 5 | DNS | `HL` = hostname, `DE` → 4 bytes | IPv4 **host** order at `(DE)` |

C wrappers are in `spectranext.h`, linked from `libspectranet` /
`libspectranet_np`. They are `__z88dk_callee` except detect.

`spectranext.h` also declares `spectranext_enginecall()` (JSONPath
processing on the controller). Its operation code and registers are not
in these sources. Do not use it until they are (`porting.md`,
question 7).

Op 5 IPv4 is host order. `CONNECT` wants big-endian. Prefer
`GETHOSTBYNAME` (`$3E27`) when the next call is `CONNECT`.

## Destination ports that are not raw TCP

| Port | What `CONNECT` actually starts |
| --- | --- |
| **443** | TLS 1.2 client. Handshake, SNI, CA check, encrypt/decrypt on the cart. The Z80 sees plaintext application bytes. Failure is a failed `CONNECT` / socket error. No extra syscall. |
| **22** | SSH client offload, with a `\r\n` control phase before the shell. Not a raw byte stream. |

TLS is **only** destination port 443, client side. Port 8883 is not
TLS. Port 1883 is plaintext TCP.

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
