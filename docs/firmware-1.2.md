# Firmware 1.2 / SDK 0.1.4 compatibility review

Checked 2026-10-16 against the SDK 0.1.4 source, the FuseX 0.4 prerelease
source and shipped controller binary, and the firmware author's matchmaking
notes of the same day. This is a compatibility assessment; physical acceptance
stays in [status.md](status.md). The [firmware 1.1 review](firmware-1.1.md)
remains binding for everything not repeated here.

## Versions and evidence

| Component | Verified revision | Meaning |
| --- | --- | --- |
| Cartridge firmware | 1.2 beta (OTA) | Adds matchmaking and operation 21. The physical beta build ID is not recorded here |
| SDK | [0.1.4](https://github.com/spectranext/spectranext-sdk/releases/tag/0.1.4), tag `10178a98`, commit `13f6218cddef487d7ca3ff700cb173b6ca816a34` | Stable release 2026-10-16; adds `spectranext_get_string()` and the matchmaking layouts |
| FuseX | [1.10.0-fusex-0.4](https://github.com/speccytools/fusex/releases/tag/1.10.0-fusex-0.4), commit `aa2727be50ea8c612204c16ef63b1a657e90ac17` | **Prerelease**, republished under the same tag on 2026-10-16 (assets 19:58–20:04 UTC); firmware `1.2-c11ebaa1`. An earlier build of this tag reported `1.2-6e04d77b` |
| Examples | `spectranext-examples` `5d453418d9c341535105b6c264bfb0f9133d04df` | `p2p-chat` prints local/peer names, serials and the initiator |
| Backend API | 0.11.0 | `spxinfo_string()` is an optional, selectively linked addition to `spxinfo.c`, like `spxinfo_version()` |

Shipped files at the FuseX commit: `roms/spectranet.rom` (131072 bytes)
`e2ff44da9e5a7a5a6d63c10949e16f587deb28f41a768d93618d82128372229d`;
`roms/spxcontroller.bin` (896 bytes)
`bc85d53ff60fc587b567dfd56441d5c8a70015ab9b7d501fe7ef197aed930130`.
The release's `SHA256SUMS-windows.txt` lists the portable ZIP as
`783441ed90d2cee086cfb248a312cee04169506744223ebf1fb581ba9c641d7f`. That ZIP
was not downloaded or pinned: `bootstrap-fusex` keeps the stable 0.3 pin until
0.4 leaves prerelease.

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
`($3F06)`. Only that FuseX image was checked, not the physical OTA beta; the
driver keeps its carry check after `SETPAGEA` as a guard. They serve a host
that registers in the lobby itself; the guest still runs the firmware menu
inside ROM `CONNECT`. They are not yet run on FuseX 0.4 or hardware.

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
  cancellation or a setup error, cancel or leave through MATCH, then close
  the descriptor too. The controller rate-limits server refreshes, so
  re-issue action 0 about once a second, not every frame. Command 19 SET_NAME takes up to 23
  printable ASCII characters, needs an open MATCH session and saves the name
  in the cartridge; FuseX 0.4 applies it only while preparing or waiting.
- Stages: 0 preparing, 1 waiting, 2 connecting, 3 connected, 4 cancelled,
  5 error. At stage 3 the original socket is the connected stream: send and
  receive on it and never issue ROM `CONNECT`. Cancel or leave also releases
  a connected transport.

## Pending

- Operation 21 on the physical 1.2 OTA beta and on FuseX 0.4 through
  `info-proof` (built, not run). On 1.2 or later it fails unless IDs 0–2
  are served; peer IDs may be unavailable without a match. Update the
  cartridge to the OTA beta published on 2026-10-16 first: `1.2-6e04d77b`
  fails this proof by design.
- A physical build ID for the 1.2 beta and installer ordering for it.
- A `spxmatch` host paired with a guest on FuseX 0.4 and on the cartridge;
  so far only host contract tests cover the module.
- The unmerged local branch `claude/match-socket-fixes` (`4ee52cd`) carries
  its own DE and POLLCON changes; reconcile it with this tree.
