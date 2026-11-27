# SpectraNext

Reusable network, storage, and installer platform for the **Spectranext
cartridge** on a classic 48K ZX Spectrum.

This repository is not about the ZX Spectrum Next. It does not expose a UART,
an ESP-AT modem, esxDOS, SD storage, NextRegs, or a raw W5100 interface. It
wraps the cartridge ROM jump table in a small z88dk C/ASM driver and supplies
the tooling needed to integrate, verify, and deliver consumer programs.

**Current contract:** driver API `0.15.0`. The latest physical-cartridge
firmware with hardware acceptance is `1.0` (direct HTTPS launch, 2026-10-06);
the minimum supported firmware is `0.9-6fc153a3`. Firmware 1.0 adds a version
call (`spxinfo_version()`) that products can use to require it. Outbound TCP, inbound TCP, and XFS VFS
are proven on physical hardware. Exact acceptance evidence and artifact hashes
live in [the status ledger](docs/status.md).

**Upstream review, 2026-11-25.** The binary reference is stable OTA
`1.5-540277fd`. Beta `1.6-5fa04408` changes XFS mount selection and adds
ZIP engine operations. See the [versioned evidence](docs/sources.md#ota-review-2026-11-25)
and the [implementation and FuseX results](docs/backend-implementation-plan.md).
[The 1.2 review](docs/firmware-1.2.md) covers controller strings (operation 21)
and matchmaking; [the 1.1 assessment](docs/firmware-1.1.md) covers Wi-Fi
metadata, SFTP, bulk SRAM reads, the second controller channel and changed XFS
overlay rules. Hardware acceptance of firmware 1.1 and later remains pending.

## What the platform provides

Build the [selective z88dk libraries](docs/driver.md#selective-linking-with-z88dk)
with `make -C driver library`. Linking with `-lspectranext` includes each
called operation and its dependencies. The compact XFS adapter has a separate
`xfs-library` target for the consumer's memory layout.

| Surface | Implementation | Purpose |
| --- | --- | --- |
| ROM bridge | `driver/spxn_rom.asm` | Jump-table dispatch, paging, register marshalling, carry/zero, and ROM error capture |
| TCP and DNS | `spxn.c`, `spxresolve.c` | Detect, status, resolve, connect, listen, accept, poll, send, receive, close (`SPXN_OMIT_STATUS`/`SPXN_OMIT_ACCEPT` drop status and accept; `spxn_status.c` builds status alone) |
| Wi-Fi management | `spxwifi.c` | Optional scan, SSID/BSSID/RSSI, join and disconnect with legacy firmware compatibility |
| Complete TCP writes | `spxn_stream.c` | Finish positive short sends with bounded retry on zero-byte sends |
| UDP and SNTP | `spxudp.c`, `spxtime.c` | Caller-owned datagrams and validated UTC/FAT timestamps |
| TLS 1.2 and SSH | `spxtls.c`, `spxssh.c` | Hostname-safe client connections through the cartridge's port-443 TLS offload; TLS on other ports and all of `spxssh` use the SSH/TLS offloads and backend selector and are not yet hardware-proven |
| Native VFS | `spxf.c`, `spxf_replace.asm` | XFS files, directories, seek, persistence, and atomic replacement |
| VFS compatibility | `adapters/xfs_compat.asm` | Compact, parameterized `esx_*` seam for existing consumers |
| Mount management | `spxmount.c`, `spxmount_rom.asm` | Optional XFS, HTTP(S), and TNFS slot bindings and slot URIs |
| SRAM loading | `spxload.c` | Optional operation-8 load of a local XFS file into reserved cartridge SRAM pages |
| Controller services | `spxinfo.c`, `spxengine.c` | Opaque controller text/messages, firmware version (1.0+), controller strings such as serial and matchmaking names (1.2+) and zero-copy engine calls such as JSONPath |
| Proofs and tests | `driver/tests/`, `driver/*_proof/` | Host logic, real Z80 ABI/artifact gates, emulator checks, and bounded hardware proofs |
| Port and delivery tools | `tools/dev.py`, `tools/port_pipeline.py` | Consumer gates, installer generation, deployment, TNFS, HTTP, and FuseX |

The driver is selectively linked: a consumer pays only for the modules it
uses. There is no vtable, framework, background worker, or per-application
copy of the platform.

## Architecture

Existing UART products normally place their backend below an ESP-AT layer.
Spectranext already exposes high-level socket calls, so its seam belongs at the
existing link API instead:

```text
application / UI / session / protocol / framing        unchanged
                         |
                  consumer link seam
                         |
        +----------------+----------------+
        |                                 |
  ESP-AT + UART                    Spectranext driver
  NET_BACKEND=esp_at               NET_BACKEND=spectranext
                                            |
                                    ROM jump table

assets / config / saves
          |
  esxDOS or XFS                    separate storage seam
```

The network backend owns cartridge detection, controller status, DNS, socket
state, polling, transfer, and cleanup. It does not own MQTT, application
protocols, reconnection policy, UI, game rules, timezone policy, `+IPD`, UART
recovery, or product buffering.

Network and storage remain separate APIs and handle namespaces, but a
Spectranext product target selects both. A network-only half-port cannot load
the assets and state that an existing application reads through esxDOS.

## Requirements and hard limits

- Classic 48K ZX Spectrum memory model; do not assume host 128K banking.
- Spectranext cartridge firmware `0.9-6fc153a3` or later. Stable 0.8 is an
  unsupported historical control because its public `RENAME` vector is broken
  and its `LSEEK` result differs from the supported contract.
- z88dk using the `sdcc_iy` ABI for target builds.
- Python 3.9+ standard library for repository tooling.
- `make`, a host C compiler, and `zcc` for the complete deterministic gate.
- Foreground, non-reentrant calls only: never invoke the driver from ISR or
  NMI context.
- Program data and all buffers must remain in Spectrum RAM, normally `$4000+`,
  for the complete call. Never pass storage in the cartridge window
  `$0000-$3FFF`.
- One TCP connection per driver instance. Listener and accepted connection
  descriptors are private and distinct.
- TCP byte counts are limited to `SPXN_MAX_IO_SIZE` (32767); UDP datagrams are
  limited by the ROM to 2047 bytes.
- Raw TCP destination ports 22 and 443 are rejected. TLS is client-only and
  explicitly provided by `spxtls_connect()` on port 443. TLS on other ports
  (`spxtls_connect_port()`) and SSH (`spxssh_connect()`) are not yet
  hardware-proven.
- The cartridge owns NMI. Magic is a hard pause; applications do not install
  their own NMI handler.

The complete device constraints are in [identity](docs/identity.md),
[memory and paging](docs/memory.md), and [cart services](docs/cart.md).

## Quick start

Load the [official Spectranext SDK](https://github.com/spectranext/spectranext-sdk)
environment, then inspect the checkout:

```sh
tools/dev doctor
```

On Windows PowerShell use the explicit command launcher:

```powershell
tools\dev.cmd doctor
```

The SDK supplies z88dk and the expected `zx` target environment. The repository
Makefile itself currently needs z88dk, not the whole SDK. Run the complete
offline driver gate from `driver/`:

```sh
make
```

`make` is an alias for `make check`. It runs host tests, the compact adapter
artifact gate, the real Z80 API/link gates, installer checks, and ROM dispatch
checks. It performs no network discovery. From the repository root,
`tools/dev build` runs those gates and also builds the normal proof TAP for the
selected collector address.

## Integrating a consumer

Consumer work starts in the **consumer checkout**, never in this repository:

```text
<absolute-path-to-SpectraNext>/tools/dev port request
```

On Windows PowerShell:

```powershell
<absolute-path-to-SpectraNext>\tools\dev.cmd port request
```

Copy [`docs/port-manifest.example.json`](docs/port-manifest.example.json) into
the consumer, describe its existing seams and commands, and follow the state
and next command emitted by the tool. The consumer owns its manifest, build
variables, installer inputs, reports, artifacts, and Git history. This checkout
remains a committed platform dependency.

The conventional internal build axes are:

```make
NET_BACKEND ?= esp_at
FS_BACKEND  ?= esxdos
SPXN_DIR    ?=
```

`SPXN_DIR` points to this repository's `driver/` directory and should be
normalized before a recipe changes directory. A valid Spectranext target uses:

```make
NET_BACKEND=spectranext FS_BACKEND=xfs SPXN_DIR=<path-to-SpectraNext>/driver
```

Reject `spectranext + esxdos` and `xfs` without `spectranext` at Make parse
time. Keep these axes internal and expose one product-facing target.

For the network selection, link:

- `spxn.c`, `spxresolve.c`, `spxn_stream.c`, and `spxn_rom.asm`;
- `spxudp.c` and `spxtime.c` only when the product needs SNTP or UDP;
- optional TLS, mount, info, or engine modules only when used.

Remove the ESP-AT source, UART assembly, AT preflight, and baud recovery from
that target. Keep the consumer's public link header unchanged and implement
its existing symbols with a thin adapter over `spxn_*`.

For storage, choose one seam:

- `spxf.c` for the native VFS API;
- `spxf_replace.asm` plus `spxn_rom.asm` for an atomic-replace-only native
  consumer;
- `adapters/xfs_compat.asm` for an existing compact `esx_*` ABI.

For remote assets without installation, follow the
[direct HTTP(S) launch recipe](docs/porting.md#direct-https-launch-without-installation):
retain resource descriptors for the session and keep writable state on local XFS.
`tools/dev direct packaging/spectranext/installer.json` stages that resource
(launcher, TAP with the installer loading screen, assets, listing) from the
installer manifest.

Do not keep native `spxf_*` and compact-adapter handles live together. Close a
native batch with `spxf_close_all()` before entering the adapter, and close its
active handle and release every retained ID before returning to native calls.

Only build variables, source lists, the storage backend, and seam `#ifdef`s
belong in a normal port. Application rules, UI, session, and protocol stay
unchanged. The binding workflow and exact manifest contract are in
[Porting](docs/porting.md).

## TCP API and state

The public contract is [`driver/spxn.h`](driver/spxn.h). It exposes API version
`0.15.0` as `SPXN_API_VERSION` (`0x000F00`) and the following operations:

| Function | Contract |
| --- | --- |
| `spxn_detect()` | `1` Spectranext, `0` classic Spectranet, `-1` no cartridge; only `1` is supported |
| `spxn_status(out)` | Controller state, Wi-Fi state, and cartridge host-order IPv4 |
| `spxn_resolve(name, ip4be)` | DNS to four big-endian bytes suitable for connect |
| `spxn_connect(ip4be, port)` | Open one outbound raw TCP stream |
| `spxn_listen(port)` | Create, bind, and retain one listener |
| `spxn_accept()` | Blocking accept, only after poll reported `SPXN_POLLCON`; retain the distinct returned connection fd |
| `spxn_poll()` | `0`, poll flag bits, or a negative driver error |
| `spxn_send(buf, len)` | Return `0..min(len, SPXN_SEND_MAX)` (1024); a positive short send is success |
| `spxn_recv(buf, max)` | Receive once only after the latest poll granted `POLLIN` |
| `spxn_close()` | Close all private socket fds; valid from every state |
| `spxn_rom_error()` | Read the transient raw ROM error byte left by the latest shared trampoline failure |

The state machine is intentionally small:

```text
CLOSED --connect------------------------> CONNECTED
CLOSED --listen-------------------------> LISTENING
LISTENING --accept----------------------> CONNECTED
any --close-----------------------------> CLOSED
```

Illegal calls return `SPXN_EBADSTATE` without changing state. `connect` and
`listen` are legal only in `CLOSED`; `accept` only in `LISTENING`; `send` and
`recv` only in `CONNECTED`; `poll` in `LISTENING` or `CONNECTED`.

Important stream rules:

1. `SEND` may make a positive short write. Use `spxn_send_all()` when the
   caller needs all-or-error behavior.
2. A zero-byte send is retried, not treated as disconnect; it is not
   backpressure on firmware `1.4-5217bab9`. The caller supplies the total
   retry budget and a cooperative `spxn_send_idle()` hook.
3. ROM `RECV` blocks. Call `spxn_poll()` and require `SPXN_POLLIN` first.
   Each poll replaces the prior receive grant; one `POLLIN` permits one recv.
4. For `POLLIN | POLLHUP`, drain the available data before handling hangup.
5. `POLLCON` reports a listener handshake but does not change driver state.
   Only successful `spxn_accept()` does.
6. If socket creation succeeds and bind, listen, or connect fails, the driver
   closes the fd before returning. `spxn_close()` also forgets an unusable fd
   even if the ROM close reports an error.

Poll flags are `SPXN_POLLCON=1`, `SPXN_POLLHUP=2`, `SPXN_POLLIN=4`, and
`SPXN_POLLNVAL=128`. Full jump-table registers, addresses, byte order, and
reference sequences are in [Socket ABI](docs/sockets.md).

## Driver errors

Fallible public C operations return `int16_t`. Negative values are errors:

| Symbol | Value | Meaning |
| --- | ---: | --- |
| `SPXN_EROM` | -1 | ROM returned carry |
| `SPXN_EBADSTATE` | -2 | Operation is illegal in the current TCP state |
| `SPXN_EPORT` | -3 | Forbidden raw destination port |
| `SPXN_ENOTSUP` | -4 | Unsupported hardware or operation |
| `SPXN_EPOLLIN` | -5 | Receive attempted without a current `POLLIN` grant |
| `SPXN_EINVAL` | -6 | Invalid pointer, size, or argument |
| `SPXN_EPROTO` | -7 | ROM returned a value outside its fixed contract |
| `SPXN_ESENDSTALL` | -8 | Bounded send-all exhausted its zero-progress budget |
| `SPXF_EMAXOPEN` | -10 | VFS four-handle limit reached locally |
| `SPXF_EBADF` | -11 | VFS handle is unknown or of the wrong kind |
| `SPXF_EOF` | -12 | Normal end of directory |
| `SPXTIME_EINVAL..EPACKET` | -20..-22 | Invalid clock request, timeout, or invalid SNTP packet |
| `SPXENGINE_*` | -30..-38 | Controller-engine errors, including ZIP archive/member errors and HTTP 429 |

`spxn_rom_error()` is diagnostic shared state across TCP, UDP, VFS, and clock
calls. Snapshot it immediately after `SPXN_EROM`; a later trampoline call may
replace it.

## UDP, time, and TLS

[`spxudp.h`](driver/spxudp.h) exposes caller-owned UDP state. Opening a UDP
socket adds no persistent state to the TCP backend. `sendto` and `recvfrom`
use the ROM's exact eight-byte endpoint: four big-endian IPv4 bytes followed by
host-order remote and local port words. Poll before receive; one `POLLIN`
permits one datagram.

[`spxtime.h`](driver/spxtime.h) builds a reusable SNTP service over UDP. The
caller provides the server hostname, at least 48 bytes of scratch, a timeout,
an output record, and `spxtime_idle()`. The service resolves the host, sends a
canonical VN4 request to UDP port 123, validates the VN3/VN4 server response
plus its echoed request timestamp, rejects broadcast responses to the unicast
query, converts the era-zero timestamp to UTC and FAT date/time, and closes on
every opened exit.
Its supported timestamp interval is 2018 through the 2036-02-07 rollover.
Timezone policy remains in the product. Run it before MQTT or another session
owns the long-lived TCP socket.

[`spxtls.h`](driver/spxtls.h) exposes `spxtls_connect(hostname)`. It performs
DNS immediately before connecting to destination port 443 so the controller's
TLS 1.2 offload receives the hostname needed for SNI and certificate
validation. After success, use ordinary `spxn_poll/send/recv/close`; bytes at
the Z80 boundary are plaintext. Do not replace the hostname with a raw IP or
separate resolution from the connect.

`spxtls_connect_port(hostname, port)` does the same on any destination port,
and [`spxssh.h`](driver/spxssh.h) exposes `spxssh_connect("user@host", port)`,
whose stream starts with a text control phase (`TRUST?`, `PASSWORD?`, then
`CONNECTED` or `ERROR ...`). Both use the backend selector off ports 443 and
22 and are not yet hardware-proven.

## XFS storage

The native API is [`driver/spxf.h`](driver/spxf.h). Files, directories, and
sockets all use 8-bit handles in register `A`, but they are different
namespaces:

| Resource | Close operation |
| --- | --- |
| Socket | `CLOSE` / `spxn_close()` |
| File | `VCLOSE` / `spxf_close()` |
| Directory | `CLOSEDIR` / `spxf_closedir()` |

Crossing namespaces is a bug the ROM cannot detect. The physical limit is four
combined file/directory handles; the native wrapper refuses a fifth locally.
Returning to BASIC does not close handles, so clean exits call
`spxf_close_all()` and `spxn_close()`.

The API provides slot selection; open/read/write; signed 32-bit seek with a
separate unsigned result; close; unlink; mkdir/rmdir; rename; commit; atomic
replace; and directory iteration. `READDIR` returns one NUL-terminated filename,
not an esxDOS dirent, and requires a 256-byte destination.

Storage rules that consumers must preserve:

Persistence recipes below retain the recorded older-firmware acceptance.
Firmware 1.1 documents RAM/USB replacements over committed names; confirm
the destination layer and power-cycle durability before applying the old
skip-recommit rule. [Version boundary and required cases](docs/firmware-1.1.md#storage-requires-renewed-acceptance).

- Select the intended slot before every controlled path lookup. Slot 0 is
  normally local XFS; slot 2 is installer resource media; slot 3 is ordinary
  development HTTP(S)/TNFS media.
- Remote HTTP(S) mounts are read-only. Configuration and saves belong in local
  XFS, not in the currently selected remote slot.
- A newly created RAM-layer file or directory needs one `spxf_commit()` to
  survive power-off. A flash-backed existing path is overwritten in place and
  must not receive a second commit.
- `spxf_replace_atomic(target, temp, buf, len)` writes and closes a distinct
  caller-owned temp, commits it, verifies its contents and renames it over the
  target. Success requires exact readback through the visible destination.
  If an older XFS entry hides the replacement, the helper confirms the temp
  is absent, removes the visible entry once and verifies the destination again.
  A failed rename leaves the committed temp for retry. Power cuts inside a
  firmware mutation are outside the tested guarantee.
- `STAT` is disabled by default because the ROM call has no destination
  capacity and its variable-output bound is not proven. `SPXF_ENABLE_STAT` is
  reserved for the bounded canary documented in the storage canon.
- Native and compatibility APIs enforce pointer, count, handle, scratch, and
  memory-map boundaries before unsafe ROM use.

The compact `xfs_compat.asm` adapter owns one live handle. Successful ROM fds
are published to legacy code as `fd+1`, because zero means failure; ROM fd
`$FF` is closed and rejected instead of wrapping. Its state and 256-byte
directory scratch are consumer-linked symbols. The assembler rejects missing,
wrapped, or overlapping ranges, including any declared live subrange backup.

Exact VFS flags, modes, ROM calls, slot rules, persistence behavior, adapter
bindings, and proof procedures are in [Storage](docs/storage.md).

## ROM bridge and C ABI

The ROM jump table, not a BSD-shaped wrapper, binds the assembly ABI. Socket
and file descriptors are bytes in `A`, never descriptors in `HL`.

`HLCALL` at `$3FFA` and `IXCALL` at `$3FFD` page the cartridge in, invoke the
selected ROM entry, and page it out. `spxn_rom.asm` is the only normal driver
file that touches that boundary. Calls requiring a data pointer in `HL` use
`IXCALL`; the others use `HLCALL`. Optional `MOUNT` needs its descriptor in IX,
so its separately linked bridge performs explicit page-in/call/page-out.

The target ABI is z88dk `sdcc_iy`:

| C shape | ABI |
| --- | --- |
| No arguments | Standard C; `int16_t` result in HL |
| One word argument | `__z88dk_fastcall`; value or pointer in HL |
| Two or more arguments | `__z88dk_callee`; callee pops arguments |
| IX | Preserved; SDCC frame pointer and temporary `IXCALL` register |
| IY | Preserved; reserved by z88dk for Spectrum ROM/IM1 convention |
| Interrupt state | Restored to the caller's prior state |

Every default public call returns with the cartridge paged out. A consumer
that already owns a safe mapped-page burst may compile `spxn_rom.asm` with
`SPXN_ROM_HELD`, disable interrupts for the complete mapping lifetime, set
`spxn_rom_held`, use the same bridge calls, then clear it, page out, and restore
the saved interrupt state. `SPXN_ROM_HELD_EXTERNAL` lets the consumer provide
the flag without driver BSS. The application still never pages the cartridge
around individual API calls.

See [Memory and paging](docs/memory.md) and [the complete driver
contract](docs/driver.md) before modifying the bridge.

## Optional controller services

[`spxwifi`](docs/wifi.md) provides stateless scan, AP metadata, connect and
disconnect. Results are caller-owned; legacy SSID-only firmware leaves zero
BSSID/RSSI. Fixed-width credential structs cover the ROM's complete reads.
Join success means request acceptance; the consumer checks Wi-Fi/IP completion.
`make wifi-proof` builds a scan-only TAP; joining uses a separate opt-in target.

- `spxmount_mount()` binds an exact caller-owned mount descriptor to slot 0-3;
  empty optional strings are `""`, not NULL. It does not select the slot.
  Close a slot's files and directories before `spxmount_unmount()`. An
  occupied slot returns `SPXMOUNT_EBUSY`. `spxmount_info(slot, uri128)` reads
  the URI of a slot mounted by the XFS module.
- `spxload_pages()` loads a local XFS file into caller-reserved cartridge SRAM
  pages `$C0`–`$DF` through operation 8, with interrupts disabled; it is not
  yet hardware-proven.
- `spxinfo_read()` returns operation 7's result byte and opaque 128-byte text
  with guaranteed termination. Firmware 1.1 uses a message queue; empty text
  is valid and reading may consume a message. Use `spxinfo_version()` for
  firmware identity; do not parse the text as capabilities.
- `spxinfo_string(id, out, capacity)` reads operation 21 (firmware 1.2): the
  serial, version and matchmaking name, and, while a matchmaking stream is
  established, the peer serial/name and the initiator serial both ends share.
  Every failure, including older firmware, returns `SPXN_EROM` with an empty
  string.
- `spxengine_call(input, output, operation)` validates the controller mailbox
  limits and forwards an operation such as `jsonpath $.answer`. Input uses an
  explicit `N:path` mount prefix or none for the current slot (required by
  `rm`); output is a path in RAM XFS without a mount prefix and remains
  temporary until explicitly committed.

The optional asynchronous engine module runs on channel 1. Submit with
`spxengine_async()` and poll with `spxengine_result()` from the foreground.
Link it with the default channel-0 matchmaking configuration. [Engine contract](docs/cart.md#asynchronous-engine-calls).

These modules add no code when they are not linked.

## Artifacts and distribution

The reusable driver is consumed as source from a committed checkout; this
repository does not publish a standalone binary driver archive. Deterministic
build products are written below `driver/build/` and are not committed.

`proof.tap` is the normal cartridge network proof. The other `*_proof.tap`
files are bounded diagnostics for a named contract. In particular, the
completed `ACCEPT` discriminator and accepted-fd validation artifacts remain
rebuildable for audit but must not be run again: their questions are already
closed by physical evidence. These proof TAPs are not product releases.

A consumer release is built, hashed, installed, and recorded by that
consumer's own port manifest and pipeline. The generic SPXI builder emits its
installer, package, loading screen, `boot.zx`, `package.json`, `index.txt`,
`index.html`, and `.nojekyll` into the consumer-selected output directory.

## Verification and hardware delivery

Validation authority, in order:

1. Host tests verify state, register contracts, bounds, errors, and rollback.
2. Z80 gates verify `sdcc_iy` ABI, linked layout, symbol isolation, and ROM
   dispatch in actual target artifacts.
3. FuseX verifies supported emulator integration.
4. A physical Spectranext cartridge is binding for firmware, Wi-Fi, TNFS, and
   XFS behavior.

Do not repeat closed hardware proofs merely to obtain the same fact. The
accepted evidence already covers detect; DNS/connect/send/close; failure
rollback; listen, `POLLCON`, and `ACCEPT`; distinct listener/connection fds;
accepted-fd `POLLIN -> RECV -> SEND`; mount/info/TLS/engine services; VFS
directory operations, seek, rename, atomic replacement, and persistence; and
the generic installer. Consult [status.md](docs/status.md) before designing a
new proof.

Firmware 1.1 changes XFS overwrite behavior. The three-boot Q15 proof uses
isolated files and immutable phase markers. Run `make persistence-proof` in
`driver/` to build the TAP and test its verdicts. The physical cartridge
reported `PASS XFS Q15 3/3` with observations `0 / 0 / 0 / 3`. Automatic
layer selection still requires a verified way to identify the storage layer.
[Procedure](docs/persistence.md) · [Hardware record](docs/status.md#q15-persistence-on-cartridge-2026-11-27).

For ordinary hardware delivery, use Wi-Fi pull:

```sh
tools/dev bootstrap-tnfs
tools/dev tnfs
tools/dev probe
tools/dev deploy driver/build/proof.tap
```

On Windows PowerShell replace `tools/dev` with `tools\dev.cmd`. TNFS serves
`serve/` read-write over UDP 16384. HTTP is the read-only fallback:

```sh
tools/dev http
```

Never remove or insert the cartridge while the Spectrum is powered. Never
connect the cartridge USB-C while the Spectrum is powered. Do not use the NMI
menu's ROM-module removal as cleanup: it can erase an entire flash sector and
adjacent modules. Full setup, firewall, FuseX, GDB, deployment, and proof
instructions are in [Toolchain and development loop](docs/toolchain.md).

## Troubleshooting

| Symptom | Decisive check |
| --- | --- |
| Receive blocks | The latest poll must contain `POLLIN` |
| Final bytes disappear | Drain `POLLIN | POLLHUP` before closing |
| Inbound connection has no data | Use the fd returned by `ACCEPT`, not the listener fd |
| Send truncates | Complete positive short sends; budget zero-progress retries |
| A save appears on TNFS/HTTP | Select local slot 0 before writing |
| A new file disappears after power-off | Commit the new RAM-layer path once |
| A second commit fails | Older accepted firmware overwrites flash in place; 1.1 requires renewed layer/persistence checks |
| Creating a child under a flash parent fails | Use the generic adapter transaction; do not copy it into the consumer |
| Open reports ROM error `$23` | The slot was selected but is not mounted |
| Live state corrupts after file UI/save | Check the linked XFS scratch and preservation ranges |
| FuseX starts with stale state | Launch it through `tools/dev fusex` |
| FuseX passes but hardware fails | Reduce the case to the missing physical ROM/firmware behavior |

## Repository map and documentation

```text
SpectraNext/
  driver/                     reusable C/ASM backend
    adapters/                 compact consumer compatibility seam
    installer/                generic SPXI installer runtime
    proof/ and *_proof/       bounded cartridge proof programs
    tests/                    host and linked-artifact gates
    Makefile                  check and explicit proof targets
  tools/
    dev.py                    cross-platform development entry point
    port_pipeline.py          fail-closed consumer orchestration
    build_installer.py        deterministic installer/resource builder
    package_resource.py       HTTPS resource staging
  docs/                       binding canon and hardware evidence
  serve/                      ignored local deployment root
```

| Document | Authority |
| --- | --- |
| [Backend corpus](docs/corpus.md) | Compact end-to-end model across all surfaces |
| [Driver contract](docs/driver.md) | Backend composition, state, API, ABI, and integration |
| [Identity](docs/identity.md) | What the cartridge is and is not |
| [Memory](docs/memory.md) | Window, paging, trampolines, and banking constraints |
| [Sockets](docs/sockets.md) | Binding ROM network ABI and byte order |
| [Storage](docs/storage.md) | Binding VFS ABI, XFS behavior, handles, and proofs |
| [Cart services](docs/cart.md) | Detection, controller calls, ports, XFS, and stdout |
| [Porting](docs/porting.md) | Consumer manifest, permitted seams, gates, installer, and handoff |
| [Toolchain](docs/toolchain.md) | SDK, build, emulator, deploy, TNFS, and hardware loop |
| [Sources](docs/sources.md) | Provenance and precedence of device facts |
| [Status](docs/status.md) | Physical acceptance history, traces, and hashes |

`docs/` is binding. If external documentation conflicts with this repository's
canon, use [the source policy](docs/sources.md) and the cartridge ROM jump table
for the target firmware. In particular, reject BSD-shaped assembly register
assignments for the socket API.
