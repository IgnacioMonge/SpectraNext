# Firmware 1.2 / SDK 0.1.4 compatibility review

Checked 2026-10-16 against the SDK 0.1.4 source, the FuseX 0.4 prerelease
source and shipped controller binary, and the firmware author's matchmaking
notes of the same day. Rechecked 2026-10-29 against FuseX 0.6–0.8, the
published Spectranext ROM source and the vendor documentation of 2026-10-19;
see [Recheck 2026-10-29](#recheck-2026-10-29). This is a compatibility
assessment; physical acceptance stays in [status.md](status.md). The
[firmware 1.1 review](firmware-1.1.md) remains binding for everything not
repeated here.

## Versions and evidence

| Component | Verified revision | Meaning |
| --- | --- | --- |
| Cartridge firmware | 1.2 (OTA) | Adds matchmaking and operation 21. The physical build ID is not recorded here; emulator and source build IDs are in the [recheck](#recheck-2026-10-29) |
| SDK | [0.1.4](https://github.com/spectranext/spectranext-sdk/releases/tag/0.1.4), tag `10178a98`, commit `13f6218cddef487d7ca3ff700cb173b6ca816a34` | Stable release 2026-10-16; adds `spectranext_get_string()` and the matchmaking layouts |
| FuseX | [1.10.0-fusex-0.4](https://github.com/speccytools/fusex/releases/tag/1.10.0-fusex-0.4), commit `aa2727be50ea8c612204c16ef63b1a657e90ac17` | **Prerelease**, republished under the same tag on 2026-10-16 (assets 19:58–20:04 UTC); firmware `1.2-c11ebaa1`. An earlier build of this tag reported `1.2-6e04d77b`. By 2026-10-29 the release was withdrawn; the tag remains |
| Examples | `spectranext-examples` `5d453418d9c341535105b6c264bfb0f9133d04df` | `p2p-chat` prints local/peer names, serials and the initiator |
| Backend API | 0.11.0; 0.12.0 since `spxmatch_socket_index()` | `spxinfo_string()` is an optional, selectively linked addition to `spxinfo.c`, like `spxinfo_version()` |

Shipped files at the FuseX commit: `roms/spectranet.rom` (131072 bytes)
`e2ff44da9e5a7a5a6d63c10949e16f587deb28f41a768d93618d82128372229d`;
`roms/spxcontroller.bin` (896 bytes)
`bc85d53ff60fc587b567dfd56441d5c8a70015ab9b7d501fe7ef197aed930130`.
The release's `SHA256SUMS-windows.txt` lists the portable ZIP as
`783441ed90d2cee086cfb248a312cee04169506744223ebf1fb581ba9c641d7f`. That ZIP
was not downloaded or pinned. `bootstrap-fusex` deliberately keeps the 0.3 pin
(firmware 1.1): moving it to a 1.2 image changes the emulator gates' firmware
and needs those gates re-run first. A stable 1.2 release exists since 0.6.

## Operation 21: controller strings

Bound from the shipped 1.2 controller binary (`$3EF0` reaches Page B `$2000`;
operation `$15` dispatches to `$2067`), and matching the SDK wrapper:

- **C** = string ID, **B** = capacity including the NUL (1..255), **HL** =
  destination. Success: carry clear, A = 0, NUL-terminated text.
- B = 0, a destination that wraps the 16-bit space, or one that touches
  `$2000..$2FFF` returns carry without writing.
- ID 1 (version) is copied from the controller ROM itself; other IDs go
  through mailbox command `$15` with the ID at `$2800` and capacity at `$2801`.
  A mailbox error writes an empty string and returns carry with A = 1; a value
  longer than the capacity can leave a truncated copy with carry.
- Firmware `1.1-88b77c01` (controller `8cc51566…`, 788 bytes) has no `$15`
  case and falls through to `ld a,1 / scf`: carry, A = 1, buffer untouched.
  Carry therefore cannot separate old firmware from an unavailable value.
- The first 1.2 beta, `1.2-6e04d77b` (FuseX commit `db2fbebb`, controller
  `447bdf71…`, 788 bytes), already offers matchmaking but has no operation 21
  either. A version of 1.2 or later proves matchmaking, not the strings.

IDs (`spectranext_strings.h`): 0 serial, 1 version, 2 matchmaking name,
3 peer serial, 4 peer name, 5 initiator serial. FuseX `match_get_string()`
serves serials of up to 64 characters and names of up to 23, falls back from
an empty name to the serial, and answers IDs 3–5 only while the sole
matchmaking stream is established. Every ID therefore needs 65 bytes
(`SPXINFO_STRING_SIZE`); a 24-byte name buffer fails on the fallback. Both endpoints receive the same initiator
serial regardless of TCP role, so comparing it with ID 0 assigns host and
guest without user input.

`spxinfo_string(id, out, capacity)` wraps the operation. It rejects a null
buffer or zero capacity locally, returns `SPXN_ENOTSUP` without a cartridge,
and maps every carry to `SPXN_EROM` with `out[0] == '\0'`, including the
truncated case. Gate matchmaking features on firmware 1.2 or later through
`spxinfo_version()`, as the firmware author recommends.

## Matchmaking notes for consumers

- `GETHOSTBYNAME` of `<service>@match.spx` returns the synthetic marker
  `198.18.0.1`; `CONNECT` to it runs the firmware peer menu inside the ROM call.
  Commands 16–20 drive a custom menu through the mailbox
  ([controller documentation](https://docs.spectranext.net/api/matchmaking/controller)).
- `CONNECT` completion clears CON on the matched socket in this build
  (FuseX `match_compat.c`, `s->ir &= ~1`; the author reports the same for the
  new OTA beta). Earlier 1.2 betas left CON raised; consumers that poll for
  idle should keep masking it on connected streams.
- `SOCKET` treats D = `$FF` as a backend selector in E. The SDK socket wrapper
  loads DE from its protocol argument; direct ROM callers must set DE. The
  shared register block keeps the previous call's DE (after `spxn_resolve()`
  into a stack buffer it is `$FFxx`, which can open a TLS or SSH socket), so
  `spxn_connect()`, `spxn_listen()` and `spxudp_open()` now pass DE = 0.
- ROM calls must not take pointers into Page B, where page-resident overlays
  run; the vendor documentation now states this.
- Two devices behind one NAT need hairpinning; the firmware has no LAN
  discovery or relay. Use a direct LAN connection on the same network.

## Matchmaking host without the menu

`spxmatch.c` binds these facts from the
[controller documentation](https://docs.spectranext.net/api/matchmaking/controller)
and, for the `$3F00` table, the Spectranet system variables as recorded in
the host-lobby design (not re-read from ROM source here). `SETPAGEA` and
`$3F06` are checked against a disassembly of FuseX 0.4's
`roms/spectranet.rom`: the jump-table entry `$3E33` jumps to `$0F38`, which is
`push bc / ld bc,$003B / ld ($3F06),a / out (c),a / pop bc / ret` (flags
untouched), and `PUSHPAGEA` (`$3E81` → `$0F4E`) saves page A by reading
`($3F06)`. Rechecked 2026-10-29 on the FuseX 0.7 and 0.8 images: the targets
moved to `$0F26` and `$0F3C`, with identical bodies. No physical OTA image was
checked; the driver keeps its carry check after `SETPAGEA` as a guard. They
serve a host that registers in the lobby itself; the guest still runs the
firmware menu inside ROM `CONNECT`. They are not yet run on hardware.

- A stream socket opened without `CONNECT` after `GETHOSTBYNAME` of
  `<service>@match.spx` is registered with command 16. Its hardware index is
  the byte at `$3F00 | fd` (`$14..$17`) minus `$14`.
- The mailbox is controller page `$48`. `SETPAGEA` (`$3E33`, HLCALL, A =
  page) maps it into page A and writes the live page byte at `$3F06`; save
  that byte first and restore it with a second `SETPAGEA` on every path.
  Page A at `$1000..$1FFF` and the `$3F00` table are readable only while the
  cartridge is mapped.
- Workspace `$1800..$1FFD`, command `$1FFE`, status `$1FFF`. A command writes
  the 29-byte zero-filled request at `$1800` (socket index +0, action +1,
  index +2, revision +3 as u16, text[24] +5), `$FF` to status, then the
  command number. Status `$FF` is busy, 0 done and 1 a controller failure.
  When done, the 220-byte snapshot at `$1800` holds the stage at +0 and the
  error text at +98. One command is outstanding at a time.
- Command 16 MATCH: action 0 starts or refreshes and polls, 1 cancels, 2
  leaves (`SPXMATCH_POLL`, `SPXMATCH_CANCEL`, `SPXMATCH_LEAVE`). On
  cancellation, cancel or leave through MATCH, then close the descriptor too.
  MATCH rate-limits server refreshes itself; polling its status does not send
  an HTTP request every frame.
- A failed lobby registration or refresh (including STUN failures, an
  unreachable API or an invalid response) returns stage 5 with the reason in
  the error text and already releases the matchmaking session; the
  controller does not retry it. To retry, close the descriptor, resolve the
  service again and issue MATCH on a new ordinary socket.
- Command 19 SET_NAME saves up to 23 printable ASCII characters in the
  cartridge as a local setting. It needs no MATCH session, ignores the socket
  field, sends no network request and does not change the stage; it also
  works after cancellation, failure or pairing. Names are trimmed; a blank
  name restores the serial fallback. A waiting lobby advertises the new name
  on its next MATCH refresh. Its error text is empty or `Name save failed`.
  FuseX 0.4 applied it only while preparing or waiting; FuseX 0.6 and later
  follow the vendor documentation.
- Stages: 0 preparing, 1 waiting, 2 connecting, 3 connected, 4 cancelled,
  5 error. At stage 3 the original socket is the connected stream: send and
  receive on it and never issue ROM `CONNECT`. Cancel or leave also releases
  a connected transport.

## Pending

- Operation 21 on the physical 1.2 OTA and on a FuseX 1.2 image through
  `info-proof` (built, not run). On 1.2 or later it fails unless IDs 0–2
  are served; peer IDs may be unavailable without a match. Update the
  cartridge to an OTA published on or after 2026-10-16 first: `1.2-6e04d77b`
  fails this proof by design.
- A physical build ID for 1.2 and installer ordering for it.
- A `spxmatch` host paired with a guest on the cartridge.
- Emulator gates on a FuseX 1.2 image before `bootstrap-fusex` leaves 0.3.

## Recheck 2026-10-29

Checked against the upstream repositories and the vendor documentation site,
whose pages were last modified on 2026-10-19.

| Component | Revision | Finding |
| --- | --- | --- |
| SDK | 0.1.4, `13f6218c` | Still the latest release. The only later commit, `ec347e92`, adds CI workflows and README sections; no API change |
| Examples | `5d453418` | Unchanged |
| Homebrew tap | `a3c1f823` | Still 0.1.4 |
| FuseX 0.4 | tag `aa2727be` | Release withdrawn. Tag 0.5 (`918c1370`) never had a release |
| FuseX 0.6 | [1.10.0-fusex-0.6](https://github.com/speccytools/fusex/releases/tag/1.10.0-fusex-0.6), `e792eb074581fa573c1fb738484529ebc77303ed` | Stable, 2026-10-19. Same ROM and controller as 0.4 (`1.2-c11ebaa1`); emulator matchmaking fixes |
| FuseX 0.7 | [1.10.0-fusex-0.7](https://github.com/speccytools/fusex/releases/tag/1.10.0-fusex-0.7), `8c4d250ac9474a6e4adcb4ff62c6ec72a89e471e` | Stable, 2026-10-22, "UDP fixes"; firmware `1.2-148c48bd` |
| FuseX 0.8 | [1.10.0-fusex-0.8](https://github.com/speccytools/fusex/releases/tag/1.10.0-fusex-0.8), `8af56cc309c3376e2acaa9bbbe4a08a89e165ae9` | Latest stable, 2026-10-22, "browser fix (downgrade)"; firmware `1.2-f844ddb7` |
| ROM source | [spectranext/rom](https://github.com/spectranext/rom) `1c1708a721204a9a04e60236f87033f675dcc1bd` | Published 2026-10-18. `rom/VERSION` reads `1.2-80dca1f2`, labelled final; it matches no FuseX image |

Shipped files: FuseX 0.7 `roms/spectranet.rom`
`5236d70a89e589e4898c62bfcf932f1ef84b84fbf17783ffbd1bbea3e73b7c92`,
`roms/spxcontroller.bin`
`743eea90194ee5167d7b2fba58eed42158fc53719bee130a5e8d2e0b1fc26dd2`;
FuseX 0.8 `roms/spectranet.rom`
`bfb75a9bbd1dc4e6db481ab40c8805e00c0005a7b5f7a555583d4dcbaf900d2f`,
`roms/spxcontroller.bin`
`8ea496f079ac2f2925af5a4f9d147b398194fba3a7900922c37ea64d5e4da64a`.
None of these images was downloaded as a portable release or pinned.

- **Operation 21:** the 0.7 and 0.8 controllers (896 bytes) differ from
  `bc85d53f…` only in the 8-byte version text at `$2377`. The `$15` dispatch to
  `$2067` is unchanged, so the binding above holds for both.
- **Paging helpers:** `SETPAGEA` and `PUSHPAGEA` keep their bodies; only their
  targets moved ([above](#matchmaking-host-without-the-menu)).
- **Matchmaking:** FuseX 0.6 made SET_NAME a local setting and stopped
  retrying lobby registration and refresh, matching the vendor
  [controller documentation](https://docs.spectranext.net/api/matchmaking/controller).
  The [rules above](#matchmaking-host-without-the-menu) now follow it.
- **UDP `RECVFROM`:** the behaviour depends on the build
  ([sockets](sockets.md#udp-datagram-boundaries)).
- **eSXDOS compatibility:** the vendor documents an `RST $08` layer that maps
  supported eSXDOS calls to the active VFS mount without DivMMC
  ([API](https://docs.spectranext.net/api/esxdos)). Its source is
  `modules/esxdos` (module `$F9`) in the ROM repository. The module ident
  `esxDOS shim 0.01` is present in every FuseX image from `1.1-88b77c01` to
  `1.2-f844ddb7`. It is not proven on this project's hardware and is not a
  backend seam ([porting](porting.md)).
- **FuseX 0.6 and later** disable the Spectranet with an error when
  `spectranet.rom` is missing or not 131072 bytes long; earlier builds did not
  check. On Windows, XFS rename now replaces an existing destination.
