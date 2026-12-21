# Driver integration

The Spectranext driver exposes TCP and XFS as separate APIs. A 48K
application can use the native library, the compact XFS adapter, or the
direct C/ASM sources. The first example builds a minimal TAP.
[Build your first TAP](#build-your-first-tap) · [C API and error codes](api.md).

The platform minimum is **firmware `0.9-6fc153a3`**. See
[hardware evidence](status.md) for the tested builds and
[XFS compatibility](firmware-1.1.md#storage-requires-renewed-acceptance)
for changes to the write and commit model.

[Selective libraries](#selective-linking-with-z88dk) ·
[Z80 TCP option](#optional-z80-tcp-routines) ·
[Direct-source builds](#direct-source-composition) ·
[Calling convention](#c--asm-abi) · [Integration checklist](#integration-per-tree)

## Build your first TAP

This example builds a 48K program that detects a Spectranext cartridge. From
the repository root, use z88dk with the `+zx` target and `sdcc_iy` ABI, GNU
Make, a host C compiler and Python 3.9 or newer. In Windows PowerShell, use
`tools\dev.cmd` wherever these examples use `tools/dev`.
[Toolchain setup](toolchain.md#sdk-and-build-prerequisites).

```sh
tools/dev doctor
make -C driver library
```

The archive is written to `driver/build/lib/spectranext.lib`. Save the
following as `detect.c` in the checkout root. The same program is
[`examples/detect/detect.c`](../examples/detect/detect.c), and
`make -C examples` builds it alongside the other [examples](../examples/README.md).

```c
#include <stdio.h>
#include "spxn.h"

int main(void)
{
    if (spxn_detect() == 1) {
        puts("Spectranext detected");
        return 0;
    }
    puts("Spectranext cartridge required");
    return 1;
}
```

Link the program to produce `detect.tap`.

```sh
zcc +zx -clib=sdcc_iy -Idriver detect.c -Ldriver/build/lib -lspectranext -o detect -create-app
```

Run `make -C driver check` for the full driver tests, including the host
suites, Z80 ABI and link checks, the installer harness and the examples. In your own
program, call the driver from foreground code and keep its buffers in Spectrum
RAM at `$4000` or above. [Memory and paging](memory.md).

### Load the example on hardware

Power off the Spectrum before inserting or removing the cartridge or
connecting its USB-C cable. With the cartridge connected to Wi-Fi, run
these commands on the host.

```sh
tools/dev bootstrap-tnfs
tools/dev deploy detect.tap --name detect.tap
tools/dev tnfs
```

In Spectrum BASIC, replace `<host-ip>` with the address printed by
`tools/dev tnfs`.

```basic
%mount 3,"tnfs://<host-ip>/"
%fs 3
%tapein "detect.tap"
LOAD ""
```

The program prints `Spectranext detected` on a supported cartridge.
[TNFS setup and server checks](toolchain.md#tnfs-normal-hardware-transport).

## Where the seam goes

Keep application protocols, sessions and UI above the driver. In an existing
UART-based program, put the cartridge adapter at the transport interface.
ROM `SEND` and `RECV` operate on buffers, and a fresh `POLLIN` grant must
precede each receive.

```text
application
  ├── transport   →  TCP driver  →  Spectranext socket ROM
  └── file I/O    →  XFS driver  →  Spectranext VFS
```

## Separate seams, one target composition

An application can link either API independently. When porting a program that
already uses both the network and disk, migrate both seams in the same target.
A typical Makefile selects `NET_BACKEND=spectranext` and `FS_BACKEND=xfs` for
that target. Keep existing UART and disk backends available through the
application's other targets.

## Build variables and defines

```make
NET_BACKEND ?= esp_at
FS_BACKEND  ?= esxdos
SPXN_DIR    ?=
```

`SPXN_DIR` names this repository's `driver/` directory. Normalize it with
`$(abspath ...)` before a recipe changes into the build directory.

Backend-selection defines use the consumer's own prefix and are passed to both
`zcc` and the standalone assembler. SpectraNext does not prescribe or inherit
product-specific macro names.

### Selective linking with z88dk

Build the native library from the platform checkout and add it after the
consumer's sources at the final link. Keep the existing public headers.

```sh
make -C driver library
zcc +zx -clib=sdcc_iy -Idriver main.c -Ldriver/build/lib -lspectranext -o app
```

z80asm extracts each referenced operation and its dependencies. For example,
`spxf_select_slot()` uses HLCALL and the shared register/error storage.
`spxtime_parse_sntp()` needs neither an idle hook nor a socket. A caller of
`spxtime_sntp()` supplies `spxtime_idle()` as usual. A consumer linking
`spxn_send_all()` supplies `spxn_send_idle()`. ROM detection works on its own.

An existing compact `esx_*` seam can use a second archive. Pass the product's
own layout definitions (the same ones passed to the direct assembler) and link
`-lspectranext_xfs -lspectranext`. The native library needs no XFS layout.

```sh
# XFS_LAYOUT contains the consumer's space-separated NAME=value definitions.
make -C "$SPXN_DIR" library xfs-library XFS_DEFINES="$XFS_LAYOUT"
```

For a custom profile, pass the same space-separated `SPX_DEFINES` when
building the two archives. For example, `SPX_DEFINES=SPXN_ROM_HELD` enables
the held bridge for matchmaking. Pass matching public defines when compiling
the consumer. Use distinct `LIBDIR` values for concurrently built profiles.
Feature flags and XFS layout are compiled into these archives.

`make -C driver library-check` links each public entry in isolation and
checks the resulting maps. It also checks the default BSS costs and the
link-time rejection of conflicting channel-1 owners. The `backend-proof`
TAP exercises both libraries together.

Compile and link resident state once. When migrating TCP or native VFS,
replace its aggregate and its stateful calls together so they share the
same connection or handle table. Separately linked overlays must import
their resident functions and shared state through the product's existing
symbol bindings. Compiling the original aggregate sources for an established
resident/overlay split is still supported. When staging these sources outside
the driver tree, preserve their relative paths to the included `lib/` files
and headers. Supplying a whole driver source or object on the final link line
explicitly includes that entire unit.

### Optional Z80 TCP routines

The default implementation is C. For a smaller resident, compile the TCP
sources with z88dk SDCC and these flags.

```text
-clib=sdcc_iy -compiler=sdcc -Cs--no-reg-params -DSPXN_Z80_IO
```

Apply the flags to `spxn.c` and, if used, `spxn_stream.c`. A translation unit
that includes selected `lib/spxn/*.c` members can use the same flags and
filenames. Rebuild the selected TCP objects together when changing profiles.
The native archive accepts `make -C driver library SPX_DEFINES=SPXN_Z80_IO`.
`SPXN_HOST` always selects C.

The option covers connect, poll, send, receive, send-all, close and their
socket and descriptor helpers. In a split build, keep
`spxn_internal_stream_fd.c` with the resident operations. Its Z80 entry
also returns carry on a bad state and the descriptor in A on success.
Send and receive share one register setup and count check when compiled
together. Separate archive members each keep a local copy so either can
link alone. Measure the saving in the final consumer map.

The C ABI, private state and ROM bridge stay the same. The option needs
no assembler define on `spxn_rom.asm` and works with normal and held
dispatch. `make -C driver spxn-io-check` runs both implementations under
`z88dk-ticks` with the production bridge and a scripted jump table. It
compares results, state, errors and ordered register traces, and checks
SP, IX, IY and interrupt state. It also exercises C callers of the socket,
connect and poll helpers. This check is part of `make check`.
Validate the application with the option enabled on the physical cartridge
before relying on it in a release.

### Direct source composition

| Selection | Adds | Drops |
| --- | --- | --- |
| `NET_BACKEND=spectranext` | `$(SPXN_DIR)/spxn.c`, `spxresolve.c`, `spxn_stream.c`, `spxn_rom.asm`; the TIME overlay links `spxudp.c` and `spxtime.c` against the resident resolver | `transport/esp_at.c`, UART ASM, AT preflight and baud recovery |
| `FS_BACKEND=xfs` | `$(SPXN_DIR)/adapters/xfs_compat.asm` for an existing `esx_*` seam | esxDOS file, file-UI and save/load ASM |

`spxf.c` is the product-neutral native VFS API for new consumers. The compact
compatibility adapter calls the same ROM bridge directly to preserve an
established consumer's globals, overlay ABI and size. `spxf_replace.asm` is the
standalone native atomic-replace unit: an atomic-only consumer links it with
`spxn_rom.asm` without pulling `spxf.c`. An executable `z88dk-ticks` harness
drives the real ROM bridge through argument, short-write and failure cases; a
dedicated `sdcc_iy` map gate rejects every unrelated `spxf_*` symbol and new
compiler-runtime pull. Its measured incremental cost is 806 bytes CODE and 0
bytes BSS over the empty bridge baseline. The helper reserves a 64-byte read
buffer on the stack. It verifies the committed temp against the caller's bytes,
renames it and verifies the visible destination. A confirmed mismatch with
an absent temp permits one unlink and a final verification. After validating
both paths, it runs `OPENDIR` on the temp path, plus `CLOSEDIR`
if that opened, so that the `UNLINK` after it acts on the right mount
([storage](storage.md#limits-and-rules)). That initial `UNLINK` is best effort: any carry
counts as absent, because a failed `UNLINK` returns the caller's page-A number
in `A`, not an errno; the following `OPEN` reports the real error, and
`spxn_rom_error()` is cleared after it. After a failure the cleanup keeps the
failing step's byte (2 stack bytes for the copy). Firmware
`0.9-6fc153a3` returned `$03` there for a missing `/`-absolute path.
The compact `esx_freplace` remains non-atomic, but slash-free paths now use
`GETCWD` so the parent scan and relative `OPEN` address the same directory.

`spxmount.c` is an optional native VFS extension for consumers that need to
create XFS, HTTP(S) or TNFS mount bindings themselves. It is deliberately not
part of the compact compatibility seam and adds no code to consumers that do
not select it.

`spxtls.c` is an optional client extension for the cartridge's transparent
TLS 1.2 offload. Its hostname-only `spxtls_connect()` performs DNS immediately
before the reserved port-443 connect so SNI and certificate validation use the
same name. `spxtls_connect_port(hostname, port)` does the same on any
destination port: 443 stays the plain port-443 socket, and other ports open
the socket with the TLS selector (`DE` = `$FFF0`,
[cart](cart.md#destination-ports-that-are-not-raw-tcp)). The handshake may
still be running when it returns; a `SPXN_POLLHUP` before data means the
handshake or certificate check failed. `spxssh.c` is the matching optional SSH
client: `spxssh_connect("user@host", port)` resolves immediately before
connecting, uses port 22 plainly and `DE` = `$FFF1` on any other port, and
leaves a text control phase on the stream (`TRUST?`, `PASSWORD?`, then
`CONNECTED` before shell bytes, or `ERROR ...`). The controller runs one SSH
session at a time. Neither the non-443 TLS path nor `spxssh` is
hardware-proven yet. Successful connections reuse
`spxn_poll/send/recv/close`; raw `spxn_connect()` continues to reject 443 and
22.

`spxengine.c` is an optional controller-compute extension. Its zero-copy
`spxengine_call()` validates the fixed ROM mailbox bounds and forwards input
path, output path and argv-shaped operation through `$3EF0` operation 22
on reviewed 2.0/2.1 builds or operation 6 on legacy firmware.
JSONPath therefore costs no parser, result tree or 256-byte command buffer on
the Z80; applications pay only for the wrapper when they select it.

`spxmatch.c` is an optional matchmaking extension for either side of a
lobby, including guest selection without the firmware menu. From the CLOSED
state `spxmatch_open()` resolves `<service>@match.spx`, opens a stream socket
itself without `CONNECT` (DE = 0) and returns the socket's hardware index. The
private `spxn_internal_adopt_stream()` then makes it the driver's connected
stream, so `spxn_poll/send/recv/close` act on it once the controller pairs it;
only that hook lives in `spxn.c`, which consumers keep resident, while the
socket setup stays in the module. `spxmatch_send()` writes one mailbox request
(`MATCH` with `SPXMATCH_POLL`, `SPXMATCH_CANCEL` or `SPXMATCH_LEAVE`;
`SET_NAME`) and `spxmatch_status()` polls it without blocking. Both map the
controller page into page A with `SETPAGEA` and restore the saved page (read
from `$3F06`, see [Memory](memory.md)) on every path. The module keeps no
state. `spxmatch_socket_index()` obtains the hardware index of the driver's
current stream, including one opened by the guest's ROM `CONNECT`, without
another ROM call or a state change. It rejects CLOSED/LISTENING and invalid
socket-table entries; the caller still identifies whether its stream is MATCH.
The descriptor accessor alone is resident; table conversion stays in `spxmatch`.
Guest interfaces use `spxmatch_select(socket, command, index, revision, code)`
with `SPXMATCH_CMD_GET_PEER` or `SPXMATCH_CMD_CONNECT`. The revision must be
the one that produced the displayed list; `code` is the joining code CONNECT
sends for a peer whose `requires_code` is set (NULL or empty for public
peers). `spxmatch_read(&snapshot)` reads completed MATCH/GET_PEER/CONNECT
replies into a compact view: stage, sparse count, revision, device identity,
name, requires-code flag and the caller's own generated joining code (empty
while public). It returns BUSY or an error without changing the output,
bounds count to nine, and terminates every string. It must not read a
SET_NAME reply. A host asks the controller for a code with
`spxmatch_send(socket, SPXMATCH_CMD_CODE, SPXMATCH_CODE_ON, NULL)` after
MATCH has started; the controller generates it for that registration only
and the next poll reports it. Keep selection by device identity and require
new user input after a stale CONNECT response.
A consumer schedules the one-at-a-time commands, cancels or leaves
through `MATCH` and then closes with `spxn_close()`. Because it reads
`$1800..$1FFF` and `$3F00..$3FFF` directly, it works only while the caller
holds the cartridge mapped (`SPXN_ROM_HELD`, see [Execution](#execution)).
`spxmatch.c` therefore links only against a `SPXN_ROM_HELD` build of
`spxn_rom.asm`, and while `spxn_rom_held` is 0 its reads return `SPXN_EROM`
(`spxmatch_socket_index()`: `SPXN_EBADSTATE`) without touching memory.
Layouts: [firmware 1.2 review](firmware-1.2.md#matchmaking-host-without-the-menu).

Mailbox exclusion: `spxmatch` requests return without waiting, and the
channel-0 submit helper has no busy check (page `$48` `$21AD`,
`1.4-5217bab9`). While `spxmatch_status()` reports `SPXMATCH_BUSY`, issue no
other controller call: no `$3EF0` operation (`spxn_status`, `spxinfo`,
`spxwifi`, `spxengine`, `spxload`), no `spxn_resolve()` (`GETHOSTBYNAME` is
controller op 5 there) and no XFS file read (op 8). From that build's listing,
such a call returns when the match command completes and takes its reply as
its own, and the controller then overwrites that reply; this is inferred, not
observed. The optional `SPXMATCH_CHANNEL1` build moves the requests to
mailbox channel 1 (workspace `$1C00`, command/status `$1FFC`/`$1FFD`), which
the 1.4 controller serves; FuseX support for it is not established.

The compatibility adapter has one active file-or-directory binding. By default,
opening another closes its owned predecessor. The optional
[retained-resource API](storage.md#retained-read-only-resources) can instead
borrow a caller-owned read-only descriptor; replacing or closing that binding
only detaches it. See the [direct launch recipe](porting.md#direct-https-launch-without-installation).
Absolute seek uses the
native ROM `LSEEK` ABI (`A=fd`, `C=SEEK_SET`, `DEHL=offset`) and therefore
preserves the live descriptor and open mode in one jump-table call. It does
not close, reopen or read through the skipped prefix. Because compatibility
handle zero means failure, ROM fd `$FF` is closed and rejected instead of
wrapping through the `fd+1` encoding. The consumer binds adapter state,
directory scratch and any protected scratch subrange to its own documented
memory map; assembly rejects missing or overlapping bindings.

Under `FS_BACKEND=xfs`, `_esx_handle` is an output-only compatibility status:
zero means failure and a successful ROM fd is published as `fd+1`. The adapter
uses its private `active_fd` for I/O; legacy writes to `_esx_handle` do not
select a file. This is intentionally different from the esxDOS seam.

The compact seam also exposes `esx_fopen_update()`, a write-only open of an
existing file (`DE=$0002`, no CREATE, no TRUNC), and `esx_fseek_end()`, which
positions the active handle at EOF and returns the size through the bridge
registers. Their append, exact-size and predecessor-invalidation behavior is
bound by the 2026-09-19 physical proof and by `make adapter-check`; there is
still no `O_RDWR` mode.

`make adapter-check` assembles and links `spxn_rom.asm` with
`adapters/xfs_compat.asm` as an isolated artifact, then checks the linked
seek/open/close paths and its fixed memory symbols. `make z80-check` compiles
and links the complete target surface and a separate DNS+UDP+SNTP composition
with the real z88dk ABI; the latter rejects accidental TCP linkage. Plain
`make` is deterministic and runs `test`, `adapter-check`, and `z80-check`.
`make proof`, `accept-proof`, and `accept-data-proof` are explicit networked
artifact builds; only they discover or consume a collector IP.
`spxn_rom_dump()` and `spxn_rom_probe()` are compiled only into proof
artifacts; target and product builds do not pay their code or BSS cost.
ROM `STAT` is also absent from the default target surface because the jump-table
call has no capacity argument and its variable-output bound is not yet proven.
`SPXF_ENABLE_STAT` exists only for the bounded target canary in `storage.md`.

The tree keeps `transport/link.h` verbatim. It is the contract, not a
file to edit.

### Single-client listeners

`spxn_accept_single()` is an opt-in alternative to `spxn_accept()`: it checks
fresh POLLCON readiness and transfers the listener descriptor to the connected
stream. It does not call ROM ACCEPT or allocate a replacement listener. Existing
users of `spxn_accept()` keep their two-descriptor behavior. Both paths still
require a fresh poll before each receive; close releases only owned descriptors.
Poll suppresses POLLCON on every connected stream, including outbound and
MATCH streams: POLLFD does not clear a stale connection notification.
Idle polls therefore return zero and do not prevent consumers from yielding.
Listener polls and the other flags are unchanged.

On 2026-09-30 an isolated cartridge diagnostic completed eight Q/R/FIN/CLOSE
cycles on the original listener without ACCEPT. This establishes the underlying
ROM data path, not physical validation of this new C entry point or any consumer
integration. Separate ACCEPT and pending-retry phases also completed eight cycles
each, so the isolated diagnostic did not reproduce the consumer's orphan socket.

## Compatibility surface

The driver exports product-neutral `spxn_*`. A consumer adapts its existing
link seam to that API; application and session code above the seam stay
untouched. Product-specific buffering, overlay placement and build defines
remain in the consumer. The reusable implementations and compact storage
compatibility adapter remain in this repository.

| Existing symbol | Spectranext backend |
| --- | --- |
| `spectrum_net_start_uart` | detect (`== 1`) + controller status; no baud, no AT |
| `spectrum_net_preflight_run` | `$3EF0` op 0: controller + Wi-Fi state + IPv4. Returns the existing `PREFLIGHT_*` codes |
| `spectrum_net_last_ip` | IPv4 from op 0, **host** order, rendered into the same low-RAM text buffer |
| `spectrum_net_connect_host` | `GETHOSTBYNAME` → `CONNECT` |
| `spectrum_net_listen` | `SOCKET` → `BIND` → `LISTEN`; retain the listener fd |
| `spectrum_net_wait_pc_connect` | `ACCEPT(listener_fd)`; retain the distinct returned connection fd |
| `spectrum_net_read_payload` | `POLLFD` → `RECV` into the tree's existing ring, then the tree's own line/payload parser |
| `spectrum_net_send_text` | `spxn_send_all()` finishes positive short sends and retries zero-byte sends within a bound |
| `spectrum_net_send_ping` | same loop, protocol unchanged |
| `spectrum_net_background_drain` | `POLLFD`, then `RECV` only on `POLLIN` |
| `spectrum_net_payload_scratch`, `_payload_flags`, `_link_activity` | unchanged semantics, backed by the adapter's own state |
| `spectrum_net_sync_time` | Product adapter invokes `spxtime_sntp()` before the session opens its socket, then applies the returned clock and FAT stamp. Failure remains non-fatal |
| `mqtt_abort_stream_mode` | closes the active socket and clears product buffering; there is no `CIPMODE` command to send |
| `spectrum_net_mqtt_*` | unchanged. MQTT is bytes over the socket, port 1883 plaintext |

`spxudp.c` is the reusable datagram surface. Its socket state is caller-owned,
so linking UDP into a temporary overlay adds no resident TCP state or RAM. It
binds `SOCKET(SOCK_DGRAM)`, `SENDTO`, `POLLFD`, `RECVFROM`, and `CLOSE` behind
the same product-neutral C ABI and enforces poll-before-receive.

`spxtime.c` is a reusable service above that UDP surface, not session logic and
not an application-specific parser. The caller supplies the SNTP host,
scratch buffer and timeout. The service resolves the host,
sends a canonical 48-byte VN4 client request to UDP port 123, validates the
VN3/VN4 server response and its echoed originate timestamp, rejects broadcast
mode for this unicast transaction, converts the unsigned era-zero timestamp (NTP epoch 1900,
supported from 2018 through the February 2036 rollover) into UTC clock plus
UTC FAT date/time, and closes on every opened exit. Civil timezone policy is
not part of the communications driver. It must run before MQTT or DIRECT
owns its long-lived socket. Host tests cover the UDP register contract and
SNTP calendar; receive is capped to the ROM's 2047-byte limit even when the
caller supplies larger scratch. Live UDP remains a consumer-product validation.

`spxn_stream.c` is the optional reusable TCP completion helper. Raw
`spxn_send()` deliberately preserves the ROM result `0…len`; products that
need all-or-error semantics link `spxn_stream.c`, provide one cooperative
`spxn_send_idle()` hook, and call `spxn_send_all()`. Positive short sends
advance the pointer immediately. A zero-byte send is not a disconnect: the
helper idles and retries until its caller-supplied total zero-send budget is
exhausted. It is not backpressure on `1.4-5217bab9` either: that controller
always reports `$0800` bytes of TX space free and copies the data
asynchronously (RP2350 `0x20004328`–`0x2000434C`). A negative driver result
is returned unchanged; budget exhaustion returns `SPXN_ESENDSTALL`.

## What the backend absorbs

These are the reasons the seam is at `link.h` and not lower. The reusable
driver plus the consumer's seam absorb them so no session code changes:

1. **Short send.** `SEND` returns `0…len`. The adapter uses
   `spxn_send_all()` or an equivalent loop; zero is retried within a budget.
2. **Poll before recv.** `RECV` blocks; the adapter never calls it
   without `POLLIN`.
3. **Drain before hangup.** `POLLIN|POLLHUP` drains first, then reports
   the close.
4. **Two inbound fds.** LISTEN retains `listen_fd`; successful ACCEPT stores
   its returned `conn_fd`. POLL/RECV/SEND use `conn_fd`; close releases both.
5. **Blocking accept.** `ACCEPT` waits for a peer. Enter it only at the
   product's existing wait-for-client seam, and only after `spxn_poll()`
   reported `SPXN_POLLCON`, when it returns at once. ROM `ACCEPT` spins with
   interrupts disabled, no timeout and no exit on disconnect (`$0695`–`$069E`
   in `1.4-5217bab9`).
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
| No time syscall (`porting.md` q2) | Wall-clock time comes from `spxtime_sntp()` over UDP/123 or nowhere; relative clocks fine |
| TLS off port 443 and SSH off port 22 only through the selector (`spxtls_connect_port()`, `spxssh_connect()`), not yet hardware-proven | MQTT 8883 or IRC 6697 depends on that proof |
| Storage is XFS; HTTP mounts cannot store files | Config and saves need the RAM layer plus commit |
| NMI belongs to the cart | No own NMI handler; Magic is a hard pause |
| Foreground only | No jump-table call from an ISR |
| `ACCEPT` blocks until a peer arrives, with interrupts disabled and no timeout | The existing wait-for-client UI must surround the call; call it only after `SPXN_POLLCON`, never from a frame loop or ISR |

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
CLOSED ──listen─────────────────────────► LISTENING
LISTENING ──accept──────────────────────► CONNECTED
any ──close─────────────────────────────► CLOSED
```

Illegal calls return `SPXN_EBADSTATE` and change nothing:

| Call | Legal in |
| --- | --- |
| `listen`, `connect` | `CLOSED` |
| `accept` | `LISTENING` |
| `send`, `recv` | `CONNECTED` |
| `poll` | `LISTENING` (diagnostic flags) or `CONNECTED` |
| `close`, `detect`, `status`, `resolve` | any |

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
| `SPXN_EINVAL` | `-6` | Invalid pointer, size, or argument |
| `SPXN_EPROTO` | `-7` | ROM returned a count outside the requested range |
| `SPXN_ESENDSTALL` | `-8` | Bounded send-all made no progress |

VFS uses `SPXF_EMAXOPEN=-10`, `SPXF_EBADF=-11`, and `SPXF_EOF=-12` for
normal directory exhaustion. Portable time uses `-20..-22`.
UDP invalid arguments alias `SPXN_EINVAL`; no two distinct errors
share a number. `spxn_rom_error()` is updated by the common ASM trampoline, so
the last carry byte is available after TCP, UDP, VFS, or clock calls. It is
transient shared state: snapshot it before making another call through either
ROM trampoline.

If `SOCKET` succeeds and a later `BIND`, `LISTEN`, or `CONNECT` fails,
the driver `CLOSE`s that fd before returning. No leaked handle.

`close` is valid from every state, including `CLOSED`. It closes
whichever of listen-fd and conn-fd are open, the listener first, then enters
`CLOSED`. That order avoids a spurious re-listen: in `1.4-5217bab9` the next
`CLOSE` of any socket re-opens a deferred listener (`$06E0`–`$06F3`). A
failed `CLOSE` from the ROM still forgets the fd: the handle is unusable
and must not be reused.

## Stream

`send` may return `0 … len`. A positive short send is success, not an error,
and zero is retried, although it is not backpressure on `1.4-5217bab9`. Raw
callers must finish the remainder. `spxn_send()` passes at most
`SPXN_SEND_MAX` (1024) bytes to each ROM `SEND` and returns a short send for
a longer request: `1.4-5217bab9` reports TX free `$0800` and copies
asynchronously from a queue with no fullness check, so back-to-back 2047-byte
sends could overwrite bytes not yet sent. The cap mitigates that; it does not
remove it.
The reference adapter path is `spxn_send_all(buf, len, zero_budget)` from
`spxn_stream.h`: it returns `SPXN_OK`, preserves a negative `spxn_send()`
error, or returns `SPXN_ESENDSTALL` after the bounded number of zero-byte
sends. The product supplies `spxn_send_idle()`; it must yield cooperatively
without entering another network overlay or calling `spxn_send_all()` again.

The signed public count result makes `SPXN_MAX_IO_SIZE` (32767) a precondition
for TCP `send`/`recv` and `spxn_send_all`. The fixed ROM contract guarantees
the returned count is no greater than the request; the TCP wrappers reject an
out-of-contract count with `SPXN_EPROTO`, and `spxn_send_all` relies on that
checked bound when advancing its pointer.

`recv` is called only when `poll` has `POLLIN`. Otherwise the driver
returns `SPXN_EPOLLIN` and does **not** call `RECV` (which blocks). A `max` of
0 returns 0 without the ROM and keeps the grant: ROM `RECV` has no zero-length
check and would copy 64 KiB ([sockets](sockets.md#calls)).

If `poll` returns `POLLIN|POLLHUP`, drain with `recv` first, then treat
hangup. Do not `close` while unread data is flagged.

`spxn_accept` passes the private listener fd in A to ROM `ACCEPT`, stores the
returned fd as `conn_fd`, and enters `CONNECTED`. A clean hardware proof used
listener `$16` and returned `$17`; `POLLFD`, `RECV`, and `SEND` all succeeded
on `$17`. `POLLCON` reports the handshake but does not itself change driver
state; successful `ACCEPT` does.

## Ports

`connect` is raw TCP. On the supported Spectranext target it rejects
destinations **22** and **443** (`SPXN_EPORT`). Unsupported hardware returns
`SPXN_ENOTSUP` before port policy is applied.

TLS on 443 is exposed explicitly by `spxtls_connect(hostname)`, and on any
other port by `spxtls_connect_port(hostname, port)` (`SOCKET` `DE` = `$FFF0`).
SSH is `spxssh_connect("user@host", port)`: port 22 plainly, any other port
with `DE` = `$FFF1`. The non-443 TLS path and SSH are not yet
hardware-proven.

`listen` binds a local port. Offload is a **destination** feature;
`listen` does not reject 22 or 443.

## Execution

Foreground only. Not from an ISR. Not from NMI. Not reentrant.

`HLCALL` / `IXCALL` page the cart in and `PAGEOUT` on return. The driver
does **not** `PAGEIN` around each public call. In the default build, after
every public function the cart is out.

Consumers that already own a mapped-page window may assemble
`spxn_rom.asm` with `SPXN_ROM_HELD`, save IFF and disable interrupts, call
`PAGEIN`, set the exported
`spxn_rom_held` byte non-zero, and use the existing `spxn_rom_hlcall` /
`spxn_rom_ixcall` APIs for a burst. The bridges then push their own return
address and jump directly to the selected ROM entry; they do not call
`HLCALL`, `IXCALL`, or `PAGEOUT`. Clear the byte, call `PAGEOUT`, then restore
the saved IFF after the burst. The caller owns this outer DI and paging
lifetime; interrupts must remain disabled while the cart is mapped. Each held
bridge preserves that disabled state plus the same register block, IX/IY,
carry/zero reporting, error byte and stack depth as the default path. Define
`SPXN_ROM_HELD_EXTERNAL` as well when the consumer provides the byte, avoiding
any driver BSS cost.

Hostname, IPv4 buffer, and send/recv buffers must:

- live in Spectrum RAM, normally `$4000+`
- remain valid for the whole call
- not sit in the cart window `$0000–$3FFF`

Required object and byte-buffer pointers are non-NULL. TCP byte counts are at
most `SPXN_MAX_IO_SIZE`. These are C API preconditions, not target-side checks.

The application never pages the cart.

## C / ASM ABI

Toolchain: z88dk `sdcc_iy`: SDCC uses **IX** as its frame pointer and z88dk
reserves **IY** for the Spectrum ROM/IM1 convention. Public symbols are the
usual SDCC `_name`.

| Rule | Contract |
| --- | --- |
| 0 arguments | Standard C (HL = `int16_t` result) |
| 1 word argument | `__z88dk_fastcall` (value or pointer in HL) |
| 2+ arguments | `__z88dk_callee` (callee pops) |
| Result | `int16_t` in HL |
| IX | Preserved by every public function; also consumed temporarily by `IXCALL` |
| IY | Preserved by every public function |
| Alternate set | Not used by the driver |
| Interrupts | Unchanged on return. The trampolines, MOUNT bridge, `detect`, proof-only probe and register dump mask them while cart state is exposed. All restore the caller's prior state with z88dk's NMOS-safe helper pair |

ASM next to the jump table may use carry / `A` as the ROM does. Both TCP
implementations expose the same C calling convention.

```c
int16_t spxn_detect(void);
int16_t spxn_status(struct spxn_status *out); /* fastcall */
int16_t spxn_resolve(const char *name, uint8_t ip4be[4]); /* callee */
int16_t spxn_connect(const uint8_t ip4be[4], uint16_t port); /* callee */
int16_t spxn_listen(uint16_t port); /* fastcall */
int16_t spxn_accept(void);
int16_t spxn_accept_single(void); /* consumes listener; no replacement */
int16_t spxn_poll(void);
int16_t spxn_send(const void *buf, uint16_t len); /* callee */
int16_t spxn_recv(void *buf, uint16_t max); /* callee */
void    spxn_close(void);
```

Caller-owned UDP is a separate, reusable surface in `spxudp.h`:

```c
int16_t spxudp_open(struct spxudp_socket *socket); /* fastcall */
int16_t spxudp_sendto(struct spxudp_socket *socket, const void *buf,
                      uint16_t len, const struct spxudp_endpoint *to); /* callee */
int16_t spxudp_poll(struct spxudp_socket *socket); /* fastcall */
int16_t spxudp_recvfrom(struct spxudp_socket *socket, void *buf,
                        uint16_t max, struct spxudp_endpoint *from); /* callee */
void    spxudp_close(struct spxudp_socket *socket); /* fastcall */
```

Portable clock consumers include `spxtime.c`, `spxudp.c`, `spxresolve.c`, and
the shared `spxn_rom.asm` seam; provide `spxtime_idle()` and call
`spxtime_sntp()` with their own server, buffer and timeout. They receive UTC
and do not parse NTP or touch ROM registers.

`detect` returns `1` / `0` / `-1` as in `cart.md`, not the `SPXN_*`
table.

`status` invokes `$3EF0` operation 0. It returns controller state, Wi-Fi
state, and four IPv4 bytes in the cartridge's **host order**. It is the
backend primitive used by family adapters for cold-start and warm preflight;
it performs no UART, AT dialogue, or radio reconfiguration. `spxn.h` names
the controller byte `SPXN_CONTROLLER_NOT_READY` (0), `SPXN_CONTROLLER_UPDATING`
(1) and `SPXN_CONTROLLER_READY` (2); require READY before Wi-Fi or engine
calls.

`resolve` writes four **big-endian** IPv4 bytes (`GETHOSTBYNAME`). Do
not use `$3EF0` op 5 here. Names longer than `SPXN_HOST_MAX` (63) return
`SPXN_EINVAL` before the ROM: controller op 5 copies exactly 64 bytes from
`HL` (page `$48` `$214C`, `1.4-5217bab9`), so a longer name would arrive
without its terminator.

`poll` returns `0` if idle, or the wiki flag bits (`POLLCON=1`,
`POLLHUP=2`, `POLLIN=4`, `POLLNVAL=128`), or a negative `SPXN_*`.
`POLLCON` is exposed only while listening; connected streams suppress it.
It polls the listener in `LISTENING` for diagnostics and the connection fd in
`CONNECTED`. Only connected `POLLIN` from the latest `poll` grants one `recv`;
idle, error, or flags without `POLLIN` revoke an earlier unused grant. Listener
flags never grant one.

`send` / `recv` return the byte count (`0…len`, with `len <= 32767`) or a
negative `SPXN_*`.

Do not link `libsocket` in v0. The body is an ASM jump-table shim.

## API compatibility and implementation

`spxn.h` publishes `SPXN_API_VERSION_MAJOR`, `_MINOR`, `_PATCH`, and the packed
`SPXN_API_VERSION` (`0xMMmmpp`). Major changes may break declarations or
intended semantics; minor changes only add backward-compatible surface; patches
preserve declarations and may correct behavior that violated the documented
semantics. The
current contract is **0.20.0**, for firmware `0.9-6fc153a3` or later; its
`1.4-5217bab9`-derived surfaces (`spxtls_connect_port()`, `spxssh_connect()`,
`spxmount_info()`, `spxload_pages()`) have not been checked on earlier builds. Source files remain selectively linkable: DNS
is `spxresolve.c`, not part of the TCP state machine.

```
driver/
  spxn.h          comms API and error codes
  spxn_rom.h      ROM entry points and the register block
  spxn_rom.asm    shared ROM call, paging and register bridge
  spxn.c          state machine, gating, rollback, port rules
  spxn_status.c   spxn_status(), included by spxn.c unless SPXN_OMIT_STATUS
  spxresolve.c    DNS without TCP state or code
  spxn_stream.c   bounded TCP send completion
  spxudp.c        caller-owned UDP transport
  spxicmp.c       optional ICMP Echo on reviewed 2.0 and 2.1 builds, uses spxinfo and caller clock hooks
  spxtime.c       reusable SNTP-to-UTC service
  spxf.h spxf.c   general storage backend (docs/storage.md)
  spxf_space.c spxf_space_rom.asm  optional guarded capacity query
  spxf_replace.asm  standalone native atomic replace
  spxf_mount_profile.asm  optional XFS mount-selection detection
  spxmount.c      optional mount/unmount/mount-info API
  spxmount_rom.asm  IX-argument MOUNT bridge, linked only with spxmount
  spxvault.c, spxvault_rom.asm  optional signed Vault calls (firmware 2.1)
  spxinfo.c       optional raw controller message/version/string API
  spxwifi.c       optional stateless Wi-Fi scan/AP/connect/disconnect API
  spxtls.c        optional hostname-safe TLS 1.2 client API, any port
  spxssh.c        optional SSH client API, any port
  spxengine.c     optional controller engine-call API
  spxengine_async.c, spxengine_async_rom.asm  optional nonblocking engine on channels 0/1
  spxinput.c, spxinput_kempston.asm  USB status, expander control and raw joystick input
  spxcfg.c, spxcfg_rom.asm  configuration transactions and bounded string reads
  spxload.c       optional operation-8 loader into reserved SRAM pages
  spxmatch.c      optional stateless matchmaking-host mailbox API
  adapters/       compact compatibility seams owned by this driver
  console.asm     $043B console for the proof TAP
  proof/rom_diag.asm .h  proof-only CTRLREG and W5100 diagnostics
  tests/          host tests with a scripted ROM
  installer/      generic table-driven SPXI resource installer runtime
  *_proof/        bounded feature and firmware target proofs
  proof/main.c    the proof TAP
  Makefile        make/check (deterministic gates), make proof (network TAP)
```

The network and ordinary VFS surfaces share the two trampolines. Which one a ROM call
uses is decided by whether it wants a pointer in HL: `HLCALL` needs HL for the
entry point, so every call that carries a pointer or the low offset word in HL
(`OPEN`, `OPENDIR`, `MKDIR`, `RMDIR`, `RENAME`, `WRITE`, `LSEEK`, `STAT`,
`CHMOD`, `UNLINK`, `SENDTO`, `RECVFROM`, `GETHOSTBYNAME`) goes through
`IXCALL`, and the rest through `HLCALL`. With the
`SPXN_ROM_HELD` opt-in, the same two functions select direct `JP (HL)` or
`JP (IX)` dispatch when `spxn_rom_held` is non-zero; no consumer call sites
change.
`MOUNT` alone wants its descriptor in IX, so optional `spxmount_rom.asm` pages
the cart explicitly, calls the raw entry and pages out while preserving IX,
IY, carry and zero, and returns the raw ROM F like the shared bridges.
`tests/check_mount_artifact.py` binds that sequence in the linked target
artifact.

`con.asm` would be a better name for the console, but `CON` is a reserved
device on Windows and git cannot open such a path.

Registers reach the ROM through one struct rather than the C calling
convention, because the ROM wants A, BC, DE and HL in combinations no C
prototype expresses. `spxn_rom_hlcall` and `spxn_rom_ixcall` load that
block, call the trampoline, and write back what came out, returning the raw
ROM F. Callers only mask it with `ROM_CARRY` (`0x01`) and `ROM_ZERO` (`0x40`,
Z80 F bit 6). IX and IY are pushed around every call: IX is SDCC's frame
pointer under `sdcc_iy`, IY is reserved by z88dk, and the ROM promises neither.
The shared bridges and MOUNT save IX/IY above the saved IFF word and restore
both before `asm_z80_pop_ei` can enable interrupts. The ROM-dispatch harness
checks the index registers at that enable boundary, with both caller IFF
states and normal/held dispatch; checking only the final return would miss
an IM1 window with the ROM's temporary IY. This is an ABI regression test with
a simulated ROM, not evidence that a particular physical firmware clobbers IY.

The C reference runs on the host against a scripted ROM.
`make test` checks state gating, rollback after a
failed BIND or CONNECT, the poll-before-recv rule, one-poll-one-recv,
short sends, closing twice, listen after close, the refusal of ports 22 and
443, and the real SNTP→UDP→ROM composition including the 2047-byte receive
cap.

`spxinfo_read()` is deliberately diagnostic rather than policy. It requests
SPECTRANEXT operation 7, returns its result byte and opaque 128-byte text, and
guarantees a terminating NUL. Older controller builds supplied a banner;
firmware 1.1 reads a queued message and returns a pending flag. Empty text is
valid and reading may consume a message. Consumers must not infer capabilities
from this text; `spxinfo_version()` uses operation 15 for firmware identity.
`spxinfo_string()` uses operation 21 (firmware 1.2) for the serial, the
matchmaking name and, during an established match, the peer and initiator
([firmware 1.2 review](firmware-1.2.md)).
The module has no state and does not pull in the TCP state machine.
Compile `spxinfo.c` with `-DSPXINFO_STRING_ONLY` to omit `spxinfo_read()`
and `spxinfo_version()` when only operation 21 is needed. The default build
still includes all three functions; the public declarations and calling
conventions are unchanged.

`spxwifi` is a separate optional management surface. It uses operations 1–4,
71-byte caller-owned AP results and 134-byte fixed-width credentials, forwards
optional BSSID hints and clears absent legacy metadata. It needs neither TCP
nor a version probe. Join acceptance is distinct from association/DHCP success;
consumer policy and radio acceptance are detailed in [wifi.md](wifi.md).

The [firmware 1.1 assessment](firmware-1.1.md) records the unchanged binary HL
argument, the conflicting vendor summary, and the renewed storage acceptance
needed before extending the existing hardware guarantees to 1.1/USB.

Extra beyond the contract: `uint8_t spxn_rom_error(void)` returns the byte the
ROM left in A on the last carry from any shared trampoline user
(`include/errno.inc`, e.g. `ECONNREFUSED` `$FA`). `proof/rom_diag.asm` owns
the proof-only diagnostics. `spxn_rom_dump` copies MR/CR/IR/SR for the four emulated
hardware socket banks plus the five-byte fd map. It preserves IFF2, IX and IY
and leaves the cart paged out.

The build map is the binding footprint record; do not preserve handwritten
byte counts after the proof-only diagnostics change.

### Running the proof

The TAP has no console on hardware, so it reports over the network, which
makes the report channel a test of the driver too. One connection at a
time, because the driver serves one:

| Phase | What happens |
| --- | --- |
| A | The Spectrum connects to the collector host, sends its local results and the port it will listen on, closes |
| B | The Spectrum records `PRE`, waits for one real inbound connection, records `LIVE` immediately without screen output, and writes both snapshots to `spxn-regdump.bin` through TNFS. It then stops without calling inbound `CLOSE` or `ACCEPT`; this safe proof observes registers only |

Interpret the `LIVE` snapshot by following the active fd-map byte (`$14` to
`$17`) to its socket bank:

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

### Completed one-shot `ACCEPT` discriminator

The separate unsafe `build/accept-proof.tap` answered whether real ROM
`ACCEPT` returns when entered immediately after the exact listener bank is
observed at `SR=$17` with `IR.CON` while a Windows peer remains connected. It
is not linked into a product; its completed artifact still isolates its sole
assembly ACCEPT call under `SPXN_ACCEPT_PROOF`.

The TAP calls production `spxn_listen()` and obtains its exact private fd
through a symbol compiled only under `SPXN_ACCEPT_PROOF`; the symbol is absent
from the public header and normal TAP. A PRE snapshot must contain exactly one
hardware bank at `SR=$14`. That bank is retained as the listener identity. The
five bytes at `$3F14` are recorded passively but never select or reject a bank.

Before the host connects, the TAP writes a 16-byte PRE trace containing the fd,
bank, raw PRE state, and passive map value. The proof-only assembly helper then
reads the chosen bank in short paged bursts. Once `SR=$17` plus `IR.CON` is
present it records LIVE in RAM, restores paging and caller IFF2, paints the
border yellow, and invokes `ACCEPT` through `HLCALL`. There is no screen text,
TNFS write, `POLLFD`, other ROM call, or delay between that observation and the
call. If `ACCEPT` returns, the helper records carry/A, paints green, and the C
harness replaces the PRE trace with the returned trace.

The completed run recorded public listener fd `$16`, hardware bank `$15`, and
PRE `IR=$00 SR=$14`. After connect-back the border changed blue to green, so
the only HLCALL `ACCEPT` returned from LIVE `IR.CON/SR=$17`. It then changed
red because the harness could not replace the existing PRE file; consequently
carry and returned A were not persisted. The peer remained alive for the full
60-second window.

Do not repeat this discriminator: it resolved the return/non-return question.
The bounded data validation below resolved the remaining fd question.

### Bounded accepted-fd validation

`build/accept-data-proof.tap` was the single bounded hardware check. It saves
the ACCEPT result to `spxn-accept-return.bin`, then requires `POLLIN`, receives
one byte `Q`, sends one byte `R`, and saves `spxn-accept-data.bin`. Distinct
filenames remove the overwrite failure from the completed discriminator.

The static gate requires the proof-only listener/connection accessors to be
absent from the normal TAP and verifies that both normal and validation builds
load `ROM_ACCEPT=$3E09` and call `spxn_rom_hlcall`. The host fake ROM independently
requires listener fd `$16` to produce accepted fd `$23`, then requires all
POLL/RECV/SEND calls to use `$23`.

Hardware acceptance passed: after removing two stale diagnostic peers and
power-cycling the cart, the collector connected on its first attempt, sent
`Q`, received `R`, and validated both traces. They record listener `$16` →
accepted `$17`, result zero, `POLLIN=$04`, RECV count 1/`Q`, and SEND count 1.
The border sequence was blue→yellow→green. Do not repeat this closed proof.

```
tools/dev proof                          # on the collector host, first
```

Build and deploy it as `app.tap`, then load it on the Spectrum as described in
`toolchain.md`. The collector watches the served directory, decodes the two
21-byte snapshots, and exits non-zero if an early `FAIL` arrived, the dump is
missing, or the listener does not change from `SR=$14` to `$17` with `IR.CON`
set.

Open inbound TCP **2000-2001**. 2000 is the collector; 2001 is the port
the refusal check aims at, and it has to reach a closed socket so the host OS
answers with a reset — a firewall that drops the SYN instead would stall
the Spectrum inside the ROM's blocking CONNECT.

## Closed proof set

The standalone and one-shot TAPs have completed their purpose. Hardware
evidence now covers detect, resolve/connect/send/close, rollback after refused
connect, listen plus `POLLCON`, the raw LISTEN→ESTABLISHED transition, ROM
`ACCEPT`, distinct listener/connection fds, and accepted-fd
`POLLIN`→`RECV`→`SEND`. Host tests cover state gating, short sends,
poll-before-recv, drain-before-hangup, repeated close/relisten, error rollback,
and the `$3EF0` controller-status ABI. `status.md` records the exact traces.

The current normal `proof.tap` intentionally stops after persisting the PRE
and LIVE register snapshots; it does not call `ACCEPT` or exercise VFS. The
ACCEPT artifacts remain rebuildable for static/host audit but must not be run
again. VFS has separate historical hardware evidence and current host tests.
Removing dead, unreachable phases from the normal TAP does not invalidate
either record.

Use the application's own integration test to verify its transport and state
on the physical cartridge.

## Integration, per tree

After verifying the platform on your hardware, check these points in your application.

1. Add one public product target that selects the valid Spectranext network and
   XFS composition. Internal backend variables may remain for compatibility.
2. Use the [selective libraries](#selective-linking-with-z88dk) for a new
   integration. A direct-source build links `spxn.c`, `spxresolve.c`,
   `spxn_stream.c`, and `spxn_rom.asm` from `SPXN_DIR`; drop
   `esp_at.c` and UART ASM for that target. A resident that never calls
   `spxn_accept()` may build `spxn.c` with `-DSPXN_OMIT_ACCEPT`; one that
   reads `spxn_status()` only on a cold path may build it with
   `-DSPXN_OMIT_STATUS` and compile `spxn_status.c` where it is called.
   Without the defines `spxn.c` keeps both, with the same API.
3. Link `spxudp.c` and `spxtime.c` where the product needs the portable SNTP
   service. They use the resident `spxresolve.c`; a standalone time-only
   consumer instead links all three without the TCP state machine.
4. Use `spxf.c` for the general native VFS seam,
   `spxf_replace.asm` plus `spxn_rom.asm` for an atomic-only native seam, or the
   driver-owned `adapters/xfs_compat.asm` for an established compact `esx_*`
   ABI. Link `spxf.c` and `spxf_replace.asm` when the general seam also calls
   `spxf_replace_atomic()`.
5. Reject both invalid network/storage half-selections at parse time.
6. Preserve the application's transport interface and return codes.
7. Run the application's own session and storage tests on hardware.

Edits inside an application tree are limited to build variables, source
lists, storage backend files, and `#ifdef` guards at the seam. Rules,
UI, sessions and protocols stay above those interfaces.
