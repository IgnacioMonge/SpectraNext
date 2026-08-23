# Comms backend (ours)

Not vendor documentation. Device facts stay in the other `docs/` files.
This is the contract for the Spectranext comms layer.

Status: outbound TCP and VFS are **hardware-proven**. Inbound TCP is blocked by
the tested Spectranext firmware: `POLLCON` is reported but ROM `ACCEPT` never
returns. A Windows-hosted register proof measured the listener changing from
`Sn_SR=$14` to `$17` with `Sn_IR.CON` set, so the external state transition is
not missing; see "Running the proof".

## What this is

A third network backend beside the two UART ones, selected by build
variables and compiled into an existing tree. Same dependency position
as `asm/uart/divmmc_uart.asm` and `asm/uart/next_uart.asm`.

Not a per-application rewrite. Not a fork. Not a vtable.

## Where the seam goes

The two UART backends differ at a **byte pipe** (`platform/uart.h`:
`spectrum_uart_read`, `_ready`, `_send_bytes`). Everything above them,
including the whole ESP-AT layer, is shared.

That seam does not extend to this cart. There is no character port to
poll: `SEND` and `RECV` are jump-table calls with a length, `RECV`
**blocks**, and arrival is reported by `POLLFD`. A
`spectrum_uart_read()` emulated over `RECV` would be a lie that costs a
buffer and a state machine to maintain.

So the Spectranext seam sits one layer up, at the existing
`transport/link.h` surface:

```
application / session / protocol / framing      unchanged
        |
link.h   spectrum_net_*                          <-- backend seam
        |
   +----+--------------------------+
   |                              |
esp_at.c + uart.h                spxn (jump table)
+ asm/uart/<divmmc|next>          + adapter
NET_BACKEND=esp_at               NET_BACKEND=spectranext
        |                              |
UART byte pipe                   ROM jump table
```

The backend owns detect, DNS, connect, poll, send, recv, close, and the
defensive refusal of unsupported inbound TCP. It does not own MQTT, game wire,
chat, reconnection policy, `+IPD`, UART, NextRegs, or an RX ring.

It does not own **files** either. VFS is a separate surface with its own
handles (`storage.md`).

## Two seams, not one

A comms backend alone does not boot an application on this cart. The
existing trees load their overlay atlas, data file, config, and saved
games through esxDOS `RST 8`, and esxDOS goes away with the edge
connector (`identity.md`). Storage is a second, independent selection.

| Seam | Variable | Values |
| --- | --- | --- |
| Network | `NET_BACKEND` | `esp_at` (default), `spectranext` |
| UART flavour | `UART_BACKEND` | `divmmc` (default), `next` — only meaningful when `NET_BACKEND=esp_at` |
| Storage | `FS_BACKEND` | `esxdos` (default), `xfs` |

`NET_BACKEND=spectranext` with `FS_BACKEND=esxdos` builds, links, and
then fails on the first overlay load. The tree's Makefile rejects that
pair.

## Build variables and defines

```make
NET_BACKEND ?= esp_at
FS_BACKEND  ?= esxdos
SPXN_DIR    ?= ../SpectraNext/driver
```

Defines follow the existing prefix, passed to both `zcc` and the
standalone assembler as `SAMPLEPORT_NEXT` already is:

| Define | Set when |
| --- | --- |
| `SAMPLEPORT_SPECTRANEXT` | `NET_BACKEND=spectranext` |
| `SAMPLEPORT_FS_XFS` | `FS_BACKEND=xfs` |
| `SAMPLEPORT_SDCC_IY` | unchanged, always |
| `SAMPLEPORT_NEXT` | unchanged, and **never** together with `SAMPLEPORT_SPECTRANEXT` — `#error` on both |

Sources, by selection:

| Selection | Adds | Drops |
| --- | --- | --- |
| `NET_BACKEND=spectranext` | `$(SPXN_DIR)/spxn.c`, `$(SPXN_DIR)/spxn_rom.asm`, `$(SPXN_DIR)/adapters/<family>_link.c` | `transport/esp_at.c`, `platform/uart.h` users, `asm/uart/*_uart.asm`, AT preflight, baud recovery |
| `FS_BACKEND=xfs` | `$(SPXN_DIR)/spxf.c` + the tree's own loader variant; also `spxn_rom.asm` if the network selection did not already add it | `asm/esxdos/*` |

The family adapters are planned integration files; none exists before the
standalone hardware proof and authorization for the first consumer tree.

The tree keeps `transport/link.h` verbatim. It is the contract, not a
file to edit.

## Compatibility surface

The driver exports product-neutral `spxn_*`. One adapter per tree
family implements the existing `spectrum_net_*` names on top, so
application and session code is untouched. Both chess-runtime trees
share one adapter because they share the symbol set.

| Existing symbol | Spectranext backend |
| --- | --- |
| `spectrum_net_start_uart` | detect (`== 1`) + controller status; no baud, no AT |
| `spectrum_net_preflight_run` | `$3EF0` op 0: controller + Wi-Fi state + IPv4. Returns the existing `PREFLIGHT_*` codes |
| `spectrum_net_last_ip` | IPv4 from op 0, **host** order, rendered into the same low-RAM text buffer |
| `spectrum_net_connect_host` | `GETHOSTBYNAME` → `CONNECT` |
| `spectrum_net_listen` | **unsupported in deliverable adapters** on the tested firmware; return the tree's existing failure code |
| `spectrum_net_wait_pc_connect` | **unsupported**; ROM `ACCEPT` hard-locks after a real inbound handshake |
| `spectrum_net_read_payload` | `POLLFD` → `RECV` into the tree's existing ring, then the tree's own line/payload parser |
| `spectrum_net_send_text` | `SEND` in a loop until the tail is gone |
| `spectrum_net_send_ping` | same loop, protocol unchanged |
| `spectrum_net_background_drain` | `POLLFD`, then `RECV` only on `POLLIN` |
| `spectrum_net_payload_scratch`, `_payload_flags`, `_link_activity` | unchanged semantics, backed by the adapter's own state |
| `spectrum_net_sync_time` | **unsupported**. Returns failure; callers already treat that as "no clock". A tree that needs the clock gets it above the backend: HTTP `GET` on the same socket API and parse `Date:`. Not the backend's job — it needs a connection the session owns |
| `mqtt_abort_stream_mode` | no-op. There is no `CIPMODE` to leave |
| `spectrum_net_mqtt_*` | unchanged. MQTT is bytes over the socket, port 1883 plaintext |

## What the backend absorbs

These are the reasons the seam is at `link.h` and not lower. Each one is
hidden inside the adapter so no session code changes:

1. **Short send.** `SEND` returns `0…len`. `send_text` loops.
2. **Poll before recv.** `RECV` blocks; the adapter never calls it
   without `POLLIN`.
3. **Drain before hangup.** `POLLIN|POLLHUP` drains first, then reports
   the close.
4. **Unsafe accept refusal.** Current Spectranext hardware reports `POLLCON`,
   but ROM `ACCEPT` remains blocked whether or not `POLLFD` ran first. v0
   returns `SPXN_ENOTSUP` without entering the ROM.
5. **Diagnostic listener only.** `spxn_listen` and listener polling remain so
   the standalone TAP can inspect firmware state. Product adapters expose no
   inbound TCP until the register proof and a firmware correction exist.
6. **Paging.** `HLCALL` / `IXCALL` page in and out per call. No public
   function leaves the cart in.
7. **No AT dialogue.** Preflight, prompts, guard waits, and baud
   recovery collapse into two jump-table calls.

## What leaks upward

A build flag cannot hide these. They are product decisions, and the
tree must answer them before its first Spectranext build:

| Leak | Consequence |
| --- | --- |
| 48K only; assume no host banking (`memory.md`) | A tree that needs 128K has no Spectranext build |
| No time syscall (`porting.md` q2) | Wall-clock time comes off the wire (`Date:` header) or nowhere; relative clocks fine |
| TLS only on destination 443 | No MQTT 8883, no IRC 6697 |
| Storage is XFS; HTTP mounts read-only | Config and saves need the RAM layer plus commit |
| NMI belongs to the cart | No own NMI handler; Magic is a hard pause |
| Foreground only | No jump-table call from an ISR |
| Inbound TCP unavailable on tested firmware | A product that must accept a peer is blocked; invert the role above the backend only if its existing protocol already permits it |

Refuse at compile time (`#error`) or return the existing failure code.
Do not emulate.

## Target

v0 supports **Spectranext only** (`detect == 1`).

| `detect` | Meaning |
| --- | --- |
| `1` | Spectranext. Supported. |
| `0` | Classic Spectranet seen. Not a supported target. `connect` / `listen` return `SPXN_ENOTSUP`. |
| `-1` | No cartridge. Same: no TCP. |

Do not advertise classic Spectranet compatibility until a TAP has been
run on that hardware.

## State

One connection. Fds are private. The application never sees them.

```
CLOSED ──connect────────────────────────► CONNECTED
CLOSED ──listen (diagnostic only)───────► LISTENING
LISTENING ──accept──────────────────────► SPXN_ENOTSUP, state unchanged
any ──close─────────────────────────────► CLOSED
```

Illegal calls return `SPXN_EBADSTATE` and change nothing:

| Call | Legal in |
| --- | --- |
| `listen`, `connect` | `CLOSED` |
| `accept` | `LISTENING`; returns `SPXN_ENOTSUP` without ROM I/O |
| `send`, `recv` | `CONNECTED` |
| `poll` | `LISTENING` (diagnostic flags) or `CONNECTED` |
| `close`, `detect`, `resolve` | any |

## Errors and rollback

C uses `int16_t`. `0` is success except `detect`, `poll`, `send`, and
`recv` (see each call). Negative is an error.

| Code | Value | Meaning |
| --- | --- | --- |
| `SPXN_OK` | `0` | Success |
| `SPXN_EROM` | `-1` | Jump table returned carry |
| `SPXN_EBADSTATE` | `-2` | Wrong state |
| `SPXN_EPORT` | `-3` | Forbidden destination port |
| `SPXN_ENOTSUP` | `-4` | Not Spectranext, or API not in v0 |
| `SPXN_EPOLLIN` | `-5` | `recv` without `POLLIN` |
| `SPXN_ECOUNT` | `-6` | Requested byte count exceeds 32767 and cannot be returned as a non-negative `int16_t` |

If `SOCKET` succeeds and a later `BIND`, `LISTEN`, or `CONNECT` fails,
the driver `CLOSE`s that fd before returning. No leaked handle.

`close` is valid from every state, including `CLOSED`. It closes
whichever of listen-fd and conn-fd are open, then enters `CLOSED`. A
failed `CLOSE` from the ROM still forgets the fd: the handle is unusable
and must not be reused.

## Stream

`send` may return `0 … len` for `len <= 32767`. A short send is success, not an error. The
adapter finishes the remainder.

`recv` is called only when `poll` has `POLLIN`. Otherwise the driver
returns `SPXN_EPOLLIN` and does **not** call `RECV` (which blocks).
The permission describes the latest poll only: an idle result, a ROM poll
error, or flags without `POLLIN` revoke an earlier permission.

If `poll` returns `POLLIN|POLLHUP`, drain with `recv` first, then treat
hangup. Do not `close` while unread data is flagged.

`spxn_accept` never invokes ROM `ACCEPT` on v0. Hardware runs on 2026-08-18
showed a completed host TCP handshake and `POLLCON`, while `ACCEPT` did not
return either after `POLLFD` or when entered before the peer connected. The
original `F_pollfd` only reads `Sn_IR`/`Sn_SR`; it cannot consume `POLLCON`.

Listener polling remains available only to observe the diagnostic state.
`POLLCON` is not permission to call `ACCEPT` and does not create a connected
driver state.

## Ports

`connect` is raw TCP. It rejects destination **22** and **443**
unconditionally, before the Spectranext detection gate (`SPXN_EPORT`).

TLS on 443 is a later, explicit entry. SSH (22) is out.

`listen` binds a local port. Offload is a **destination** feature;
`listen` does not reject 22 or 443.

## Execution

Foreground only. Not from an ISR. Not from NMI. Not reentrant.

`HLCALL` / `IXCALL` page the cart in and `PAGEOUT` on return. The driver
does **not** `PAGEIN` around each public call. After every public
function the cart is out.

Hostname, IPv4 buffer, and send/recv buffers must:

- live in Spectrum RAM, normally `$4000+`
- remain valid for the whole call
- not sit in the cart window `$0000–$3FFF`

The application never pages the cart.

## C / ASM ABI

Toolchain: z88dk SDCC, **IY** frame pointer (same as the existing
titles). Public symbols are the usual SDCC `_name`.

| Rule | Contract |
| --- | --- |
| 0 arguments | Standard C (HL = `int16_t` result) |
| 1 word argument | `__z88dk_fastcall` (value or pointer in HL) |
| 2+ arguments | `__z88dk_callee` (callee pops) |
| Result | `int16_t` in HL |
| IY | Preserved by every public function |
| IX | Saved around every `IXCALL` |
| Alternate set | Not used by the driver |
| Interrupts | CTRLREG probes and the proof-only dump disable interrupts around the unsafe window and restore the caller's exact state. They use z88dk's NMOS-safe `asm_z80_push_di` / `asm_z80_pop_ei` pair, which implements Zilog's stack-sentinel workaround for an interrupt accepted during `LD A,I` |

ASM next to the jump table may use carry / `A` as the ROM does. The C
wrapper is the only public convention.

```c
int16_t spxn_detect(void);
int16_t spxn_resolve(const char *name, uint8_t ip4be[4]); /* callee */
int16_t spxn_connect(const uint8_t ip4be[4], uint16_t port); /* callee */
int16_t spxn_listen(uint16_t port); /* fastcall */
int16_t spxn_accept(void);
int16_t spxn_poll(void);
int16_t spxn_send(const void *buf, uint16_t len); /* callee */
int16_t spxn_recv(void *buf, uint16_t max); /* callee */
void    spxn_close(void);
```

`detect` returns `1` / `0` / `-1` as in `cart.md`, not the `SPXN_*`
table.

`resolve` writes four **big-endian** IPv4 bytes (`GETHOSTBYNAME`). Do
not use `$3EF0` op 5 here.

`poll` returns `0` if idle, or the wiki flag bits (`POLLCON=1`,
`POLLHUP=2`, `POLLIN=4`, `POLLNVAL=128`), or a negative `SPXN_*`.
It polls the listener in `LISTENING` for diagnostics and the connection fd in
`CONNECTED`. Only connected `POLLIN` grants one `recv`; listener flags never
do.

`send` / `recv` return the byte count (`0…len`) or a negative `SPXN_*`.
Counts above 32767 are rejected with `SPXN_ECOUNT` before ROM I/O so success
can never alias the negative error range.

Do not link `libsocket` in v0. The body is an ASM jump-table shim.

## Layout and source of truth

```
SpectraNext/
  driver/
    spxn.c spxn.h       network state machine and public API
    spxn_error.c        ROM error byte shared by sockets and VFS
    spxn_rom.asm        shared jump-table bridge
    spxn_rom.h          ROM entry points and register block
    spxf.c spxf.h       VFS backend (storage.md)
    console.asm         proof console on port $043B
    tests/              host tests with a scripted ROM
    proof/main.c        standalone hardware proof
```

This tree is the single source. Consuming trees reference it with
`SPXN_DIR`. The future `adapters/<family>_link.c` files also live here.
No copy, no vendoring, no submodule, no second definition of `spxn_*`
anywhere.

## Implementation (v0, 2026-08-18)

```
driver/
  spxn.h          comms API and error codes
  spxn_rom.h      ROM entry points and the register block
  spxn_rom.asm    the only file that touches the jump table
  spxn.c          state machine, gating, rollback, port rules
  spxn_error.c    shared last-carry error byte
  spxf.h spxf.c   storage backend (docs/storage.md)
  console.asm     $043B console for the proof TAP
  tests/          host tests with a scripted ROM
  proof/main.c    the proof TAP
  Makefile        make test (host), make (TAP)
```

Both backends share the two trampolines. Which one a ROM call uses is
decided by whether it wants a pointer in HL: `HLCALL` needs HL for the
entry point, so `OPEN`, `WRITE`, `STAT`, `CHMOD`, `UNLINK` and
`GETHOSTBYNAME` go through `IXCALL`, and the rest through `HLCALL`.

`con.asm` would be a better name for the console, but `CON` is a reserved
device on Windows and git cannot open such a path.

Registers reach the ROM through one struct rather than the C calling
convention, because the ROM wants A, BC, DE and HL in combinations no C
prototype expresses. `spxn_rom_hlcall` and `spxn_rom_ixcall` load that
block, call the trampoline, and write back what came out, reporting carry
and zero as bits. IX and IY are pushed around every call: IY is the SDCC
frame pointer and the ROM does not promise to keep it.

That split leaves everything else as ordinary C, which runs on the host
against a scripted ROM: `make test` checks state gating, rollback after a
failed BIND or CONNECT, the poll-before-recv rule, revocation after a later
idle/HUP/error poll, short sends, closing twice, listen after close, VFS
register marshalling and the refusal of ports 22 and 443. The same target also
runs the Python tool and dump-classifier suites through standard unittest
discovery.

Extra beyond the contract: `uint8_t spxn_rom_error(void)` returns the byte the
ROM left in A on the last socket **or VFS** carry (`include/errno.inc`, e.g.
`ECONNREFUSED` `$FA`). This includes cleanup `CLOSE` / `VCLOSE` failures even
though cleanup still discards the unusable local handle. The proof-only
`spxn_rom_dump` copies MR/CR/IR/SR for the four emulated
hardware socket banks plus the five-byte fd map. It preserves IFF2, IX and IY
and leaves the cart paged out.

The build map is the binding footprint record; do not preserve handwritten
byte counts after the proof-only diagnostics change.

### Running the proof

The TAP has no console on hardware, so it reports over the network, which
makes the report channel a test of the driver too. One connection at a
time, because the driver serves one:

| Stage | What happens |
| --- | --- |
| A | The Spectrum connects to the collector host, sends its local results and a completion marker, then closes |
| C | It proves failed-connect rollback, re-listen and VFS write/close/stat, reconnects outbound, sends the complete accumulated report, the phase-B port announcement and a distinct completion marker, then closes. Delaying the announcement prevents the peer from hitting a transient re-listen socket |
| B (last) | It records `PRE`, waits for one real inbound connection, records `LIVE` immediately without screen output, and writes a 44-byte versioned dump through TNFS: the original two 21-byte snapshots plus version and outcome flags for positive `POLLCON`, safe `ACCEPT` refusal and all preceding checks passing. It then prints the terminal FuseX verdict and stops without calling the inbound `CLOSE` or ROM `ACCEPT` paths |

Interpret the `LIVE` snapshot by using the fd-map page byte (`$14`–`$17`
identify register-window banks S0–S3), then inspect that bank's `Sn_SR`. The
state value itself is expected to change from `$14` (LISTEN) to `$17`
(ESTABLISHED):

| `LIVE` result | Meaning |
| --- | --- |
| Listener bank `SR=14` | Missing LISTEN→ESTABLISHED transition in the emulation |
| Listener bank `SR=16` | Transition stuck in SYN_RECV |
| Listener bank `SR=17` | Register is correct outside `F_accept`; investigate a stale closed-loop read |
| Listener bank `SR=14`, another bank `SR=17` | Firmware created a child socket the original ROM fd map cannot see |

The 2026-08-18 Windows hardware run produced the third result: socket bank 1
changed from `MR=21 IR=00 SR=14` to `MR=21 IR=01 SR=17`, while the fd map stayed
`14 20 15 80 80`. The register state is correct outside `F_accept`. This
refutes the missing-transition hypothesis and narrows the remaining defect to
the ROM accept path or its closed-loop register observation. The proof does
not call ROM `ACCEPT`, so it does not by itself establish whether peer-host
behaviour contributed to the earlier Mac-hosted hard lock.

```
tools/dev proof                          # on the collector host, first
```

Build and deploy it as `app.tap`, then load it on the Spectrum as described in
`toolchain.md`. The collector exits zero only after two distinct complete
outbound report sessions with no `FAIL`, the exact successful network verdict
`DONE all checks passed` in the complete C session, a version-2
44-byte dump carrying all three outcome flags (`07`), and a listener transition
from `SR=$14` to `SR=$17` with `IR.CON`. Stale 42-byte and version-1 dumps are
rejected.

Open inbound TCP **2000-2001**. 2000 is the collector; 2001 is the port
the refusal check aims at, and it has to reach a closed socket so the host OS
answers with a reset — a firewall that drops the SYN instead would stall
the Spectrum inside the ROM's blocking CONNECT.

### Emulator notes

FuseX boots the attached cart into the Spectranext resource index. Select
`48 BASIC`; if the NMI menu remains open, `[G] Exit` returns to BASIC without
disabling the cart. `--spectranet-disable` is not a driver test because the ROM
is no longer paged, and snapshots still have no attached cart.

FuseX 1.8.0-fusex-0.7 on macOS mounted TNFS over loopback and ran the complete
screen/VFS/register path. Use a guest listener such as 2002 because the guest
and collector share the Mac's port namespace. Its raw W5100 model is partial:
control-register reads return `FF` with alert dialogs, outbound `SEND` payloads
did not reach the collector, and STAT returned `mtime=0`. The 44-byte dump was
nevertheless written through TNFS and passed the listener-transition and
phase-B flag classifier. For current runs, start
`tools/dev proof --peer 127.0.0.1:2002` before loading the TAP; this diagnostic
mode arms its peer after FuseX's two empty outbound sessions and judges the
version-2 dump without pretending that missing report bytes passed. The
Windows runner requires the terminal `FUSEX PASS diagnostic complete` line and
the absence of any `FAIL`. Hardware remains the binding ROM proof.

## First proof

Before any tree is touched, the proof package exercises both deterministic
host rules and the real guest/host path.

The host suites cover:

- state gating and rollback after failed `BIND` / `CONNECT`
- short-send handling
- one-poll-one-recv plus `POLLIN` revocation on idle, HUP-only and poll error
- `POLLIN|POLLHUP` drain permission
- close twice, listen-close-listen and the VFS handle budget/register ABI

The hardware TAP covers:

- `detect == 1`
- `resolve` + `connect`
- `listen` + real inbound handshake + `POLLCON`, with raw MR/CR/IR/SR and fd-map snapshots before and during the live peer
- `accept` safely refused without entering the ROM
- failed outbound `connect` leaves `CLOSED`
- `close` twice from `CLOSED`
- `listen` → `close` → `listen` again
- VFS `OPEN` with 16-bit flags, `WRITE`, `VCLOSE` and `STAT`
- two complete outbound reports plus the versioned phase-B verdict
- size and symbols from the `.map`

Run the deterministic host tests first. FuseX can exercise the attached-cart
path with the limitations above, but cannot produce the collector's complete
network verdict. The binding run is on hardware, loaded over TNFS with
`%tapein "app.tap"` and `LOAD ""` as in `status.md`. `spx` remains a FuseX
delivery option; loading a TAP there does not prove the driver.

No game, no MQTT, no `link.h` in that TAP.

## Integration, per tree

Only after the proof TAP passes on hardware, and only with explicit
authorization for that tree:

1. Add the three variables and the two defines to its Makefile;
   `#error` on `NEXT` + `SPECTRANEXT` together.
2. Add the family adapter, `spxn.c`, and `spxn_rom.asm` to the source lists
   under `NET_BACKEND=spectranext`; drop `esp_at.c` and `asm/uart/*`.
3. Add `spxf.c` and the tree's `xfs` loader variant beside the existing
   `esxdos` one; make
   the Makefile reject `spectranext` + `esxdos`.
4. Keep `transport/link.h` unchanged. If a symbol cannot be honoured,
   it returns the existing failure code — the header does not grow a
   Spectranext branch.
5. Prove it with that tree's own two-instance session test, on
   hardware, before the second tree starts.

Edits inside an application tree are limited to build variables, source
lists, storage backend files, and `#ifdef` guards at the seam. Rules,
UI, session, and protocol code do not change. If a port seems to need
more than that, the seam is in the wrong place — fix the seam, not the
tree.
