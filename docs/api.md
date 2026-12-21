# C API guide

Use the driver from foreground code on a Classic 48K ZX Spectrum. The public headers define the callable interface. The ABI references describe the registers, addresses and storage layout for assembly callers.

[Build and link](driver.md#build-your-first-tap) · [Examples](../examples/README.md) · [Function reference](#function-reference) · [Driver integration](driver.md) · [ROM socket ABI](sockets.md) · [XFS and VFS](storage.md)

The [examples](../examples/README.md) are complete programs for the common
tasks: cartridge status, an HTTPS request, a saved file and network time.
`make -C driver check` builds them against the current API.

## TCP API and state

The public contract is [`spxn.h`](../driver/spxn.h). It exposes API version
`0.20.0` as `SPXN_API_VERSION` (`0x001400`).

| Function | Contract |
| --- | --- |
| `spxn_detect()` | `1` Spectranext, `0` classic Spectranet, `-1` no cartridge; only `1` is supported |
| `spxn_status(out)` | Controller state, Wi-Fi state, and cartridge host-order IPv4 |
| `spxn_resolve(name, ip4be)` | DNS to four big-endian bytes suitable for connect |
| `spxn_connect(ip4be, port)` | Open one outbound raw TCP stream |
| `spxn_listen(port)` | Create, bind, and retain one listener |
| `spxn_accept()` | Blocking accept, only after poll reported `SPXN_POLLCON`; retain the distinct returned connection fd |
| `spxn_accept_single()` | One-client alternative after a fresh `SPXN_POLLCON`: the listener becomes the connected stream, without ROM `ACCEPT` |
| `spxn_poll()` | `0`, poll flag bits, or a negative driver error |
| `spxn_send(buf, len)` | Return `0..min(len, SPXN_SEND_MAX)` (1024); a positive short send is success |
| `spxn_recv(buf, max)` | Receive once only after the latest poll granted `POLLIN` |
| `spxn_close()` | Close all private socket fds; valid from every state |
| `spxn_rom_error()` | Read the transient raw ROM error byte left by the latest shared trampoline failure |
| `spxn_rom_error_clear()` | Clear that byte before one call whose own error must be attributed |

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
reference sequences are in [Socket ABI](sockets.md).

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
| `SPXICMP_ETIMEOUT` | -23 | No matching Echo Reply before the caller's deadline |
| `SPXCFG_ENOITEM` | -24 | The selected configuration section has no such string |
| `SPXENGINE_*` | -30..-38 | Controller-engine errors, including ZIP archive/member errors and HTTP 429 |

`spxn_rom_error()` is diagnostic shared state across TCP, UDP, VFS, and clock
calls. Snapshot it immediately after `SPXN_EROM`; a later trampoline call may
replace it.

`spxn.h` names the documented ROM bytes: `SPXN_ROM_ENOENT` (`$02`),
`SPXN_ROM_EIO` (`$03`), `SPXN_ROM_EEXIST` (`$0B`), `SPXN_ROM_ENAMETOOLONG`
(`$15`) and `SPXN_ROM_ECONNREFUSED` (`$FA`). For example, `spxf_open()`
returning `SPXN_EROM` with `SPXN_ROM_ENOENT` means the file does not exist.
`UNLINK`, `MKDIR`, `RMDIR` and `RENAME` leave no errno, so decide those by
their return value alone ([storage](storage.md#calls)).

## UDP, time, and TLS

[`spxudp.h`](../driver/spxudp.h) exposes caller-owned UDP state. Opening a UDP
socket adds no persistent state to the TCP backend. `sendto` and `recvfrom`
use the ROM's exact eight-byte endpoint: four big-endian IPv4 bytes followed by
host-order remote and local port words. Poll before receive; one `POLLIN`
permits one datagram.

[`spxtime.h`](../driver/spxtime.h) builds a reusable SNTP service over UDP. The
caller provides the server hostname, at least 48 bytes of scratch, a timeout,
an output record, and `spxtime_idle()`. The service resolves the host, sends a
canonical VN4 request to UDP port 123, validates the VN3/VN4 server response
plus its echoed request timestamp, rejects broadcast responses to the unicast
query, converts the era-zero timestamp to UTC and FAT date/time, and closes on
every opened exit.
Its supported timestamp interval is 2018 through the 2036-02-07 rollover.
The caller owns timezone conversion and schedules the query around its network session.

[`spxtls.h`](../driver/spxtls.h) exposes `spxtls_connect(hostname)`. It performs
DNS immediately before connecting to destination port 443 so the controller's
TLS 1.2 offload receives the hostname needed for SNI and certificate
validation. After success, use ordinary `spxn_poll/send/recv/close`; bytes at
the Z80 boundary are plaintext. Supply the hostname so the controller can use it during the TLS handshake.

`spxtls_connect_port(hostname, port)` does the same on any destination port,
and [`spxssh.h`](../driver/spxssh.h) exposes `spxssh_connect("user@host", port)`,
whose stream starts with a text control phase (`TRUST?`, `PASSWORD?`, then
`CONNECTED` or `ERROR ...`). Both use the backend selector off ports 443 and
22 and are not yet hardware-proven.

## XFS storage

The native API is [`driver/spxf.h`](../driver/spxf.h). Files, directories, and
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

On XFS from firmware 1.5, `spxf_telldir(dir, &pos)` saves a four-byte
`struct spxf_dirpos`. Use `spxf_seekdir(dir, &pos)` on the same open,
unchanged directory to resume at the next entry. Other providers must
implement the directory cursor ABI.

`spxf_space(slot, SPXF_SPACE_TOTAL, &kib)` and `SPXF_SPACE_FREE` read a
32-bit KiB count on the reviewed 1.6, 2.0 and 2.1 builds. Zero free is a successful result.
On stable 1.5 the driver returns `SPXN_ENOTSUP`; an unmounted slot or a
provider error on the supported builds returns `SPXN_EROM`. The output changes only on
success. The archive links this feature on demand. Direct-source users add
`spxf_space.c` and `spxf_space_rom.asm`.

Storage rules that consumers must preserve:

- Select the intended slot before each batch of path operations. Slot 0
  normally mounts local XFS. Store configuration and saves there. HTTP(S)
  mounts cannot store files. On firmware 2.1 a read/write open sends
  [a GET or POST request](firmware-2.1.md#http-requests-through-files).
- Allow up to 127 name bytes for open, rename and replacement, and 253 for
  commit. `spxf_open_long()` extends open to 507. A valid `0:`–`3:` prefix
  on an accepted input is separate from the XFS name. Native calls and retained reads recognize TNFS mounts and
  preserve the existing 255-byte total there. After a file
  close error, propagate the error and discard the descriptor.
- Commit new RAM-backed files when they need to survive power-off. A previous
  commit does not identify where a subsequent write lands on layered firmware.
  Use the [storage guide](storage.md) for the version-specific rules.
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
bindings, and proof procedures are in [Storage](storage.md).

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

See [Memory and paging](memory.md) and [the complete driver
contract](driver.md) before modifying the bridge.

## Optional controller services

[`spxwifi`](wifi.md) provides stateless scan, AP metadata, connect and
disconnect. Results are caller-owned; legacy SSID-only firmware leaves zero
BSSID/RSSI. Fixed-width credential structs cover the ROM's complete reads.
Join success means request acceptance; the consumer checks Wi-Fi/IP completion.
`make wifi-proof` builds a scan-only TAP; joining uses a separate opt-in target.

- `spxmount_mount()` binds an exact caller-owned mount descriptor to slot 0-3;
  empty optional strings are `""`, not NULL. It does not select the slot.
  Close a slot's files and directories before `spxmount_unmount()`. An
  occupied slot returns `SPXMOUNT_EBUSY`. `spxmount_info(slot, uri128)` reads
  the URI of a slot mounted by the XFS module. For an authenticated HTTPS mount,
  supply the scheme and credential in the final two fields.
  [Mounting with a Vault token](firmware-2.1.md#authenticated-https).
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
  `rm`). Output uses an unprefixed local XFS path. On firmware 2.1, new files
  go to USB when available, otherwise to temporary RAM.

The asynchronous engine defaults to channel 1. Submit with `spxengine_async()`
and poll with `spxengine_result()` from the foreground. The `_on` variants
take channel 0 or 1 as their first argument. Reserve a selected channel until
its result has been collected. Channel 0 is shared with normal controller
calls. Reviewed 2.0 and 2.1 builds accept 511 input bytes excluding NUL.
The legacy layout accepts 127.
Both accept 127 output-path bytes and 255 operation bytes. [Engine contract](cart.md#asynchronous-engine-calls).

On the reviewed 1.6, 2.0 and 2.1 builds, pass `SPXENGINE_IMAGE_SCR` to either engine entry point
to convert PNG/JPEG input into a 6,912-byte Spectrum screen. After async
completion, open the result on local XFS. `zip list` and
`zip extract 'member'` use the same entry points. A missing engine returns
`SPXENGINE_EENGINE`, so an application can load a preconverted resource on
firmware 1.5.

The native archive pulls each requested operation and its dependencies.

## Ping and input on firmware 2.0 and later

- `spxicmp_ping(&request)` sends one Echo Request. Supply a unicast IPv4
  address in network order, a 512-byte scratch buffer, an identifier/sequence
  pair, a deadline of 1–32767 ticks and result storage. Implement
  `spxicmp_ticks()` and `spxicmp_idle()` for your event loop. Success requires
  a matching peer, identifier, sequence, payload and checksum, followed by
  a successful socket close. [Complete 48K example](../driver/beta2_proof/main.c) ·
  [Ready-to-build ping TAP](../driver/icmp_proof/README.md).
- `spxinput_gamepad(&pad)` reads HID state, Kempston input and USB vendor and
  product IDs on firmware 1.5 and later. For a game loop, `spxinput_kempston()`
  reads the port directly. On 2.0 and 2.1 bits 5, 6 and 7 mean Fire 2, Fire 3
  and Start. On 1.5 use bits 0–4. USB keyboards and controller buttons
  mapped to keys use the ordinary Spectrum keyboard interface.
- `spxinput_expander(SPXINPUT_EXPANDER_POLL, &status)` reads accessory
  update state and progress. Only `SPXINPUT_EXPANDER_START` requests
  installation. While state is `SPXINPUT_EXPANDER_UPDATING`, use POLL.
  Ping and expander control return `SPXN_ENOTSUP` on older or unknown builds.
  `spxinfo_has_beta2()` recognizes the reviewed 2.0 and 2.1 builds. [Reviewed identities](sources.md#ota-review-2026-12-21).

## Persistent program settings

Use `spxcfg_copy()` to open a RAM transaction, then
`spxcfg_find_section()` or `spxcfg_create_section()` with a product-specific
section ID. Read strings using `spxcfg_get_string(item, out, sizeof out)`
with at least `SPXCFG_STRING_SIZE` (255) writable bytes. Writes accept
1–254 data bytes and string IDs 0–63. `spxcfg_commit()` saves edits to
flash. Use `spxcfg_abandon()` to discard edits or release the transaction
after a failed commit. The module admits stable 1.5 and the reviewed 2.0 and 2.1 builds by their
reviewed identities. [Configuration API](../driver/spxcfg.h).

## Function reference

Every public function, grouped by header. The archive links only the
functions a program calls. The sections above and the header comments give
the complete contracts. TCP calls are in the [TCP table](#tcp-api-and-state).
Rows marked **you provide** are hooks the program defines. A hook that
waits with `HALT` needs interrupts enabled. With the z88dk Spectrum startup,
add `#pragma output CRT_ENABLE_EIDI = 0x03` ([examples](../examples/README.md)).

### Stream helper: `spxn_stream.h`

| Function | Contract |
| --- | --- |
| `spxn_send_all(buf, len, zero_budget)` | Send the whole buffer. Returns `SPXN_OK`, a negative `spxn_send()` error, or `SPXN_ESENDSTALL` after `zero_budget` zero-byte sends |
| `spxn_send_idle()` | **You provide.** Called after each zero-byte send, normally to wait one frame |

### UDP: `spxudp.h`

| Function | Contract |
| --- | --- |
| `spxudp_open(sock)` | Open a datagram socket in a caller-owned record |
| `spxudp_sendto(sock, buf, len, dest)` | Send one datagram of at most 2047 bytes to an eight-byte endpoint |
| `spxudp_poll(sock)` | `0` or `SPXN_POLL*` bits; each call replaces the receive grant |
| `spxudp_recvfrom(sock, buf, max, src)` | Receive one datagram after `SPXN_POLLIN`; pass the full buffer capacity |
| `spxudp_close(sock)` | Close the socket; a ROM close error still forgets the fd |

### Network time: `spxtime.h`

| Function | Contract |
| --- | --- |
| `spxtime_sntp(&request)` | Resolve, query and validate one SNTP server; writes UTC time and FAT date/time |
| `spxtime_parse_sntp(packet, len, out)` | Decode a received NTP response without a socket |
| `spxtime_idle()` | **You provide.** Called between polls; `timeout_ticks` counts these calls |

### TLS and SSH: `spxtls.h`, `spxssh.h`

| Function | Contract |
| --- | --- |
| `spxtls_connect(host)` | TLS 1.2 stream to port 443; then use `spxn_poll/send/recv/close` |
| `spxtls_connect_port(host, port)` | TLS on any port; `SPXN_POLLHUP` before data means the handshake or certificate check failed |
| `spxssh_connect("user@host", port)` | SSH client offload; a text control phase precedes shell bytes |

### Files: `spxf.h`

| Function | Contract |
| --- | --- |
| `spxf_select_slot(slot)` | Choose mount slot 0–3 for the following path calls |
| `spxf_open(path, flags, mode)` | Open a file with `SPXF_RDONLY` … `SPXF_EXCL`; returns handle 0–255 or a negative error |
| `spxf_open_long(path, flags, mode)` | Open a name of up to 507 bytes, such as a signed URL, on reviewed 2.0 and 2.1 builds; `path` is writable with four spare bytes. [Long paths](storage.md#long-paths-and-signed-urls) |
| `spxf_read(fd, buf, max)` | Byte count, possibly short; `0` at end of file |
| `spxf_write(fd, buf, len)` | Byte count, possibly short |
| `spxf_seek(fd, offset, whence, &pos)` | Signed 32-bit seek from `SPXF_SEEK_SET`, `_CUR` or `_END` |
| `spxf_close(fd)` | Close a file; the handle is released even when the ROM reports an error |
| `spxf_unlink(path)` | Remove a file |
| `spxf_mkdir(path)` | Create a directory |
| `spxf_rmdir(path)` | Remove a directory |
| `spxf_rename(src, dst)` | Rename on the current slot; the destination takes no `N:` prefix |
| `spxf_commit(path)` | Move a RAM-layer file or directory into flash so it survives power-off |
| `spxf_replace_atomic(target, temp, buf, len)` | Write, commit, verify and rename; the old file remains until the new one is durable |
| `spxf_opendir(path)` | Open a directory; returns a handle or a negative error |
| `spxf_readdir(dir, name256)` | Next name into a 256-byte buffer; `SPXF_EOF` at the end |
| `spxf_telldir(dir, &pos)` | Save a position in an open, unchanged directory |
| `spxf_seekdir(dir, &pos)` | Resume after a saved position |
| `spxf_closedir(dir)` | Close a directory |
| `spxf_space(slot, counter, &kib)` | Total or free KiB on the reviewed 1.6, 2.0 and 2.1 builds; `SPXN_ENOTSUP` on 1.5 |
| `spxf_open_count()` | Number of file and directory handles this driver holds |
| `spxf_close_all()` | Close every file and directory handle before returning to BASIC |
| `spxf_open_raw(path, de)` | Diagnostic open with a raw flags word; not for applications |
| `spxf_stat(path, out, raw)` | Declared only with `SPXF_ENABLE_STAT`; disabled for production |
| `spxf_mount_profile_init()` | Declared only with `SPXF_MOUNT_PROFILE_1_6`; verifies the 1.6, 2.0 and 2.1 XFS slot vectors |

### Mounts: `spxmount.h`

| Function | Contract |
| --- | --- |
| `spxmount_mount(slot, &spec)` | Bind `protocol://host/path` to a slot; `SPXMOUNT_EBUSY` when occupied |
| `spxmount_unmount(slot)` | Remove a binding after its files and directories are closed |
| `spxmount_info(slot, uri128)` | URI of a slot mounted by the XFS module, such as `xfs://ram/` |

### Wi-Fi: `spxwifi.h`

| Function | Contract |
| --- | --- |
| `spxwifi_scan()` | Scan and return the number of networks found |
| `spxwifi_get_ap(index, &ap)` | SSID, BSSID and RSSI of one scan result |
| `spxwifi_connect(&credentials)` | Submit a join request; check `spxn_status()` for association and IP |
| `spxwifi_disconnect()` | Request disconnection after closing sockets |

### Controller information: `spxinfo.h`

| Function | Contract |
| --- | --- |
| `spxinfo_version(out32)` | Firmware build string such as `1.5-540277fd`; `SPXN_ENOTSUP` before 1.0 |
| `spxinfo_string(id, out, capacity)` | Serial, version, matchmaking name and peer strings (operation 21) |
| `spxinfo_read(&info)` | Operation 7 text; reading may consume a queued message |
| `spxinfo_has_beta2()` | Nonzero on reviewed builds with the 2.0 ABI, including stable 2.1 |

### Engines: `spxengine.h`, `spxengine_async.h`

| Function | Contract |
| --- | --- |
| `spxengine_call(input, output, operation)` | Run one controller engine, such as `jsonpath`, `cp`, `zip` or `image`, and wait |
| `spxengine_async(input, output, operation)` | Submit on channel 1 without waiting |
| `spxengine_result()` | `SPXENGINE_PENDING`, `SPXENGINE_DONE` or an error for channel 1 |
| `spxengine_async_on(channel, input, output, operation)` | Submit on channel 0 or 1 |
| `spxengine_result_on(channel)` | Poll channel 0 or 1 |

### Input: `spxinput.h`

| Function | Contract |
| --- | --- |
| `spxinput_kempston()` | Read Kempston port `$1F`; mask with `0x1F` on firmware 1.5 |
| `spxinput_gamepad(&pad)` | USB gamepad state and vendor and product IDs (operation 14) |
| `spxinput_expander(action, &status)` | Poll or start an accessory update on reviewed 2.0 and 2.1 builds |

### Ping: `spxicmp.h`

| Function | Contract |
| --- | --- |
| `spxicmp_ping(&request)` | Send one ICMP Echo on reviewed 2.0 and 2.1 builds. Returns `SPXICMP_ETIMEOUT` without a matching reply |
| `spxicmp_ticks()` | **You provide.** A monotonic 16-bit tick counter, normally frames |
| `spxicmp_idle()` | **You provide.** Let the tick counter advance, normally one frame |

### Bulk load: `spxload.h`

| Function | Contract |
| --- | --- |
| `spxload_pages(path, offset, page, page_offset, length, &loaded)` | Load a local XFS file into reserved cartridge SRAM pages `$C0`–`$DF` |

### Vault (`spxvault.h`)

| Function | Successful result |
| --- | --- |
| `spxvault_exists(name)` | 1 if present, 0 if absent. Runs without prompting |
| `spxvault_request(name, description, out, capacity)` | Prompt for import, save on approval and return the byte count |
| `spxvault_read(name, out, capacity)` | Prompt for read approval and return the byte count |
| `spxvault_write(name, source, length)` | Prompt to store the supplied bytes and return 0 |
| `spxvault_delete(name)` | Prompt to delete the entry and return 0 |

Use product-specific names of 1–31 printable ASCII bytes and import instructions
of 1–79 printable ASCII bytes. Values are binary. A zero-byte read can succeed.
Only consume the output after success. Reserve a separate byte if the value
will be used as a C string. The largest value is 3,778 bytes and available
space is shared. These foreground calls use the signed ROM module and require
ordinary Spectrum RAM for their strings, buffers and stack. Call outside a
held-ROM burst. A missing module returns `SPXVAULT_UNAVAILABLE`. Handle
cancellation separately from missing keys and storage failures using the
`SPXVAULT_*` codes. [Header](../driver/spxvault.h) · [Runnable example](../examples/vault/vault.c).

### Settings: `spxcfg.h`

| Function | Contract |
| --- | --- |
| `spxcfg_copy()` | Start a transaction by copying configuration flash to cartridge RAM |
| `spxcfg_find_section(section)` | Select an existing section |
| `spxcfg_create_section(section)` | Select or create your product's section |
| `spxcfg_get_string(item, out, capacity)` | Read item 0–63 into at least 255 bytes; `SPXCFG_ENOITEM` when absent |
| `spxcfg_set_string(item, value)` | Store 1–254 bytes in the RAM copy |
| `spxcfg_commit()` | Write the changes to flash and end the transaction |
| `spxcfg_abandon()` | Discard the changes without writing flash |

### Matchmaking: `spxmatch.h`

Every matchmaking call needs a `SPXN_ROM_HELD` build and a held cartridge
mapping with interrupts disabled. The header states the mailbox exclusion
rules.

| Function | Contract |
| --- | --- |
| `spxmatch_open(service_host, ip4be)` | Register a stream socket in the firmware lobby; returns its hardware index |
| `spxmatch_send(socket, command, action, text)` | Issue one mailbox command, such as MATCH, SET_NAME or CODE |
| `spxmatch_status()` | `SPXMATCH_BUSY`, or the stage once the command completes |
| `spxmatch_select(socket, command, index, revision, code)` | GET_PEER or CONNECT for one lobby slot |
| `spxmatch_read(&snapshot)` | Copy the completed lobby snapshot |
| `spxmatch_socket_index()` | Hardware index 0–3 of the driver's current stream |
