# Porting requirements

What an existing ZX program must satisfy to gain a Spectranext build,
and what it must give up. Device facts stay in the other `docs/` files;
this file is the checklist that sits between them and a product tree.

A Spectranext build is a **backend selection**, not a rewrite: the tree
keeps its rules, UI, session, and protocol code and swaps its network
and storage backends by build variable (`driver.md`). This file lists
what that swap cannot hide.

The target is **Classic 48K on the cart**: `ORG $4000+`, z88dk newlib
`zx`, jump-table comms (`sockets.md`), VFS storage (`storage.md`).
Nothing else is a target.

## What does not survive

| Existing dependency | On this cart | Cost |
| --- | --- | --- |
| esxDOS / divMMC `RST 8` file I/O | Gone. The cart owns the edge connector | Rewrite to VFS (`storage.md`) |
| SD card as the data disk | XFS: RAM, flash, HTTP mount (`cart.md`) | Read-only data can be mounted; writes need XFS + commit |
| UART byte pipe + ESP-AT modem | Gone. No `AT+…`, no `+IPD`, no `CIPMODE` | Delete; the ROM does connect / send / recv |
| RX ring fed by polling a UART port | `POLLFD` then `RECV` | Ring can stay as the parser's buffer, fed by `RECV` |
| "one send writes the whole buffer" | `SEND` returns `0…len` | Caller loops on the tail |
| Blocking-free reads | `RECV` blocks; ROM `ACCEPT` hard-locks on tested Spectranext firmware | Poll before `RECV`; inbound TCP is unavailable in v0 |
| SNTP over the modem (`AT+CIPSNTP*`) | No time syscall. Read `Date:` from an HTTP response over the socket instead | ~40 bytes of parsing replaces the AT dialogue |
| esxDOS / NextZXOS RTC via `RST 8` | Same. No RTC is exposed to the Z80 | Same |
| Own NMI handler | Forbidden. Magic is their NMI | Treat NMI as a hard pause |
| 128K RAM banks | Assume unavailable (`memory.md`) | 48K budget only |
| Next hardware: NextRegs, Layer 2, sprites, Next UART, `.nex` | Not this machine (`identity.md`) | Not a port. A different product |
| Spectrum ROM calls while the cart is paged in | ROM is gone below `$4000` | `CALLBAS`, or keep the cart out |
| TLS on any port but 443, SSH | 443 client TLS only; 22 is SSH offload | No MQTT 8883, no IRC 6697 |

## What survives untouched

UI, rendering, input, fonts, game rules, line parsers, framing, and the
**wire protocol**. A port keeps talking to the same desktop clients and
the same brokers, so cross-play with existing builds is preserved. The
work is under the transport and storage seams, not in the product.

## Rules the backend adapter must keep

The driver (`driver.md`) owns one TCP connection and nothing else. The
family adapter absorbs items 1–4 and 9 so no session code changes; the
rest are properties the tree must already satisfy.

1. `poll` before `recv`. No `POLLIN`, no `recv`.
2. `POLLIN|POLLHUP` → drain first, then treat hangup. Do not `close`
   with data flagged.
3. Do not expose inbound TCP. `POLLCON` is observable, but `accept` returns
   `SPXN_ENOTSUP` without entering the ROM on the tested firmware.
4. Short `send` is success. Loop until the tail is gone or the caller
   gives up.
5. Every buffer — hostname, IPv4, payloads, file buffers — in Spectrum
   RAM `$4000+`, valid for the whole call, never in `$0000–$3FFF`.
6. Foreground only. No jump-table call from an ISR or from NMI. Not
   reentrant.
7. `IY` is preserved by the driver; the application keeps its own
   `IY` contract (SDCC `-iy` builds and the ROM IM1 ISR both care).
8. Sockets and files are not closed for you when the program returns
   to BASIC. Close them.
9. One outbound connection at a time. `listen` exists only for the standalone
   firmware diagnostic and is not mapped into a product adapter.
10. Destination 22 is rejected; 443 is rejected until TLS is an
    explicit entry.

## Storage migration recipe

1. Split the file layer into read-only assets and writable state.
2. Read-only assets (overlay atlas, font, help, data blobs): ship them
   on XFS slot 0, or mount them over HTTP during development
   (`toolchain.md`). No code change beyond the ROM calls.
3. Writable state (config, saved games): XFS RAM layer, then commit.
   Never on an HTTP mount.
4. Replace `RST 8` wrappers one for one with `OPEN` / `READ` /
   `WRITE` / `VCLOSE`. Keep the parameter-passing-through-globals
   style if the port already uses it; it survives paging fine.
5. Directory browsing is `OPENDIR` / `READDIR` / `CLOSEDIR`, not an
   esxDOS 8.3 directory entry. Any file-picker UI that parses esxDOS
   entries needs a new row formatter.
6. Budget four open handles, total, files and directories together.
7. **Pin the slot.** Every open resolves against whatever slot is
   current, which the user or a boot program can change. Select the
   application's slot explicitly (`SETMOUNTPOINT`, `$3EE7`) instead of
   trusting the current one. This is the same trap that sends a `%save`
   to a TNFS server instead of the cart, seen from inside a program.

### Multi-file applications (TAP + OVL + DAT)

Both families ship a loader plus an overlay atlas and a data file
(Samplechat: 35 KB + 15.7 KB + 14.8 KB; sampleboard: 34 KB + 20 KB +
1.7 KB). Delivery of all three is already solved — they sit in the served
folder and the mount makes them visible. What differs is where they live
at run time:

| Model | Where OVL/DAT live | Cost |
| --- | --- | --- |
| Development | On the network mount, slot 3 | Change an asset on the host and the next load has it. Every overlay open crosses the network, and these apps open overlays constantly |
| Standalone | Committed to XFS flash, slot 0 | Local opens, no host, no network. What the SD card does today |

Installing to flash without USB: paths carry no slot prefix and `%cp` is
not documented across slots, so stage through memory, one file at a time:

```
%fs 3
%aload "APP_CHAT.OVL" CODE 24576
%fs 0
%asave "APP_CHAT.OVL" CODE 24576,15704
%chmod "APP_CHAT.OVL", 32768
```

Or let the ported application copy its own files on first run, once the
storage backend exists — a slot-to-slot copy is a short loop over `READ`
and `WRITE`, and it removes the manual step entirely.

## Delivery

Same as `toolchain.md`: on hardware, pull from the development host over TNFS
(read-write, preferred) or HTTP (read-only fallback). A `.tap` is
`%tapein` then `LOAD ""`. `spx` is the FuseX path in this workspace;
hardware USB is out of policy. XFS files survive power-off only after an
XFS commit. No BridgeZX, no SD copy.

## Readiness checklist

A tree is ready for a Spectranext build when all of these are true:

- [ ] Classic 48K build exists and fits without 128K banks
- [ ] Resident image and all buffers live at `$4000+`
- [ ] Network calls go through one seam (a header, not scattered calls)
      so a backend can replace it whole
- [ ] The protocol tolerates short sends and byte-at-a-time arrival
- [ ] File I/O is behind one seam and the read-only / writable split
      is known
- [ ] No absolute-time requirement, or a fallback exists
- [ ] No own NMI handler, no ISR-time network or file calls
- [ ] Plaintext port on the peer side (or 443 TLS, once supported)

## Sibling consumer trees

Assessed 2026-08-17. Two adapter families, because two symbol sets.

| Tree | Verdict | Seam it already has | What the backend must supply |
| --- | --- | --- | --- |
| `Sampleport` / `sampleboard` (Classic) | **Blocked for current firmware** | `transport/link.h`, ~20 `spectrum_net_*` symbols; `UART_BACKEND` variable; storage already has `esxdos` and `next` loader variants | The family requires listen + accept. Outbound MQTT and storage fit, but no adapter is honest while inbound TCP hard-locks in the ROM. Reconsider only after a firmware fix or an already-compatible role inversion above the backend |
| `Samplechat` (IRC, Classic) | **Backend fits; build a seam first** | No `link.h`. Eight symbols in C: `uart_send_string`, `uart_send_line`, `uart_send_crlf`, `uart_drain_to_buffer`, `uart_drain_limit`, `esp_init`, `esp_at_cmd`, `esp_hard_cmd`. `asm/divmmc_uart.asm` is hardcoded in `ASM_SOURCES`, no backend variable | Second adapter over those eight. `_send_line` becomes `SEND` + CRLF in a loop; `_drain_to_buffer` becomes `POLLFD` + `RECV` into the existing 2 KB ring; `esp_init` becomes detect + status; `esp_at_cmd` / `esp_hard_cmd` become no-ops or `$3EF0`. Add `NET_BACKEND` to the Makefile as part of the work |
| `sampleboard` / `Sampleport` **Next** artifacts | **No build** | — | `.nex`, banked RAM, sprites, Next UART. Different machine |
| `App_chat-Next` | **No build** | — | Next-native by design: internal ESP over Next UART, banked history, one `.nex` |
| `Sampleip` | **Skip** | — | Its product *is* AT-command Wi-Fi management. The cart has its own Wi-Fi UI and `$3EF0` ops 1–4. Nothing to back |
| `BridgeZXadv` | **Not applicable** | — | Pushes files to an SD over Wi-Fi. This cart's disk is XFS and the documented path is pull |

Integration order, and the limits on what may be edited inside a
consumer tree, are in `driver.md`. The backend source stays in this
tree; no tree gets its own copy of `spxn_*`.

## Closed binding measurements

The 2026-08-18 Windows-hosted register proof answered the inbound register
question. During one real handshake, the listener's bank changed from
`MR=21 IR=00 SR=14` to `MR=21 IR=01 SR=17`; the fd map remained
`14 20 15 80 80`. The transition is not missing and there is no invisible
child socket in that run. ROM `ACCEPT` remains unsupported because the earlier
hard lock is now narrowed to that path and has no safe production timeout.

The same hardware session closed the `OPEN` encoding question: Spectranext
accepts the complete 16-bit flag word in `DE`, so `O_CREAT`, `O_TRUNC` and
`O_EXCL` reach the ROM. The public wrapper ignores its retained `mode`
parameter because the working encoding has no separate mode byte.

## Open questions

Close these before a port depends on them. Each one is a hardware
measurement or an SDK read, not a guess.

| # | Question | Blocks |
| --- | --- | --- |
| 1 | `LSEEK`, `READDIR` entry layout, `SETMOUNTPOINT`, `RENAME`, `VPOLL` registers | File pickers, random access, save slots |
| 2 | Does `STAT` report a real `STAT_MTIME` on a file the cart just created? (probe: create on XFS RAM, `stat`, compare) | Whether wall-clock time is readable without a socket. **Answered so far:** no syscall, no `%` command, no port, no jump-table entry reports time; the fallback is `Date:` from an HTTP response. TLS CA checking implies the controller itself has a clock |
| 3 | `SEND` / `RECV` throughput, latency, and max bytes per call | Game loop budget, scroll rate, chunk sizes |
| 4 | Does host `$7FFD` banking work after cart init? (`memory.md`) | Whether a port may exceed 48K |
| 5 | What Magic / NMI restores on return (registers, screen, paging) | Whether a paused app resumes correctly |
| 6 | Exact concurrent socket count | Listener + connection, or MQTT + direct |
| 7 | `spectranext_enginecall()` op code and registers (`cart.md`) | Whether JSON work can move off the Z80 |
