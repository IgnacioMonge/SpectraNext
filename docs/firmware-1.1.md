# Firmware 1.1 / SDK compatibility review

Checked 2026-10-15 against official release metadata, SDK source, the shipped
FuseX ROM/controller binaries and current backend code. This is a compatibility
assessment; physical acceptance remains recorded separately in [status.md](status.md).

## Versions and evidence

Release dates below use Europe/Madrid.

| Component | Verified revision | Meaning |
| --- | --- | --- |
| Cartridge firmware | 1.1, announced 2026-10-13 | Latest vendor announcement; earlier boards retain software features, USB host needs revision C |
| SDK | [0.1.3](https://github.com/spectranext/spectranext-sdk/releases/tag/0.1.3), `d03fe7e3127ecbb2b2670e5a1a59fdaaaff00813` | Latest published stable SDK and current master, released 2026-10-06; no separate 1.1 SDK release |
| FuseX | [1.10.0-fusex-0.3](https://github.com/speccytools/fusex/releases/tag/1.10.0-fusex-0.3), `30a3af3a6dd158bad04a5339e6f43d0e71d5e133` | Stable release 2026-10-12; includes firmware `1.1-88b77c01` |
| Backend API | 0.11.0 | Optional Wi-Fi module added after the firmware review; minimum stays `0.9-6fc153a3` |

The portable Windows archive SHA-256 is
`4b94aeb7cd922346f1eddc925d49b6ff6e70af366d3d370be4066115fcf90e91`.
Its 131072-byte `roms/spectranet.rom` hashes to
`45321fe45553a6149b73c972d543580e95883c21cf23b938bfb2a9b0172617cc`;
its 788-byte `roms/spxcontroller.bin` hashes to
`8cc51566616fc3333df0acb7a2d6a205a88dcb466119e36fa229d52d7d4e0ce6`.
Both files match the release's source tree byte for byte.

## Required adaptations

- Keep the socket/VFS jump-table bridges, foreground ownership and IX/IY/IFF
  preservation. No evidence requires a different C ABI or a replacement SDK
  library; this backend uses its own `sdcc_iy` wrappers.
- Operation 7 is a queued message read on 1.1. Empty text with carry clear is
  valid; `info-proof` must accept it. `spxinfo_read()` keeps its existing ABI
  and opaque fields; use `spxinfo_version()` for firmware identity. The proof
  mirrors its screen output to the existing console port so `fusex-test` can
  verify the real ROM result without reading the screen.
- Bind operation 7 from the binary: `$3EF0` reaches `$0F45`, maps page `$48`
  into Page B and calls `$2000`; operation 7 reaches `$212A`, saves **HL**,
  copies 128 bytes to that destination, and returns the pending byte in A.
  The live syscall summary says DE; it contradicts the shipped controller.
  Do not change our HL argument to DE.
- Pin the current portable FuseX archive and verify its hash before extraction.
  Its portable ZIP removes the old installer/7z dependency. Admit the exact
  `1.1-88b77c01` build in installer version ordering; this admits a manifest
  version, not physical compatibility certification.
- Portable FuseX builds with libxml2 read XML configuration; the private profile
  writer must preserve that format and migrate its former INI output. Older
  native Windows builds without libxml2 retain their INI format.

## Storage requires renewed acceptance

The [current overlay contract](https://docs.spectranext.net/filesystem/overlayed-filesystem)
describes lookup order **USB > RAM > flash > ROMFS**. Writes create a replacement
on USB when present, otherwise RAM. A write over a committed path can therefore
leave a temporary replacement. Commit applies to a visible RAM-backed path;
it does not copy a USB file into onboard flash.

The backend's earlier hardware evidence establishes different overwrite/commit
rules on the tested 0.9 builds. `esx_freplace()` reports whether a name existed;
that alone cannot identify the layer receiving the new write on 1.1. Consumers
that skip commit for every existing name need a fresh overwrite/power-cycle
proof. Do not silently remove the old workaround or assume that a successful
close proves onboard persistence. Likewise, `spxf_replace_atomic()` and the
installer commit their temporary before rename; USB-backed operation needs
its own policy and acceptance before being advertised as supported.

Existing restrictions stay binding until those cases pass. Test new file,
overwrite of committed file, RAM shadow deletion, commit, rename onto existing
destination, update and power cycle without USB first; repeat with USB on
revision C, recording the visible storage layer. No hardware result is inferred
from an emulator run or a documentation update.

The [Q15 three-boot proof](persistence.md) now covers no-USB overwrite, shadow
deletion, non-creating update and the native atomic helper, with immutable
phase markers and a checksummed observation record. Its host models and target
build do not replace physical acceptance. Automatic layer selection remains
pending: the pinned FuseX STAT/READDIR serializer drops internal storage
metadata, and SDK 0.1.3 binds no separate bounded layer query.

## Suitable additions to the backend

| Priority / status | Capability | Recommended scope and acceptance |
| --- | --- | --- |
| Implemented, physical acceptance pending | Wi-Fi management | Optional `spxwifi` module: scan, 71-byte SSID/BSSID/RSSI result, join from fixed-width credentials with optional BSSID hint, disconnect. Precleared metadata supports legacy ROMs without a version probe; legacy joins ignore the hint. [Contract and tests](wifi.md). No backend UI or credential store. |
| Q15 prepared; hardware/query pending | Layer-aware persistence | [Three-boot acceptance](persistence.md) covers legacy/overlay observations. Production policy is preserved: the pinned Z80 metadata serializer omits storage, and `spxf_stat()` remains experimental. A bound layer query and physical 1.1 durability are still required. |
| Available through existing seam | SFTP mounts | `spxmount_mount()` already passes arbitrary protocol/host/path/user/password to ROM. Use protocol `sftp`, then ordinary `spxf_*`; no new transport or SFTP client needed. Verify authentication, failure, seek, read/write, close and handle limits with an owned test server. |
| Available through existing seam | Controller-side file copy | Existing `spxengine_call(input, output, "cp")` can offload a resource copy, as in the official streaming example. Validate mounted source, destination layer, partial-output cleanup and persistence; no new engine dispatch API is needed. |
| Implemented as optional `spxload` (caller owns the pages), hardware proof pending | XFS-to-cartridge-RAM bulk read, operation 8 | Optional caller-owned packed 139-byte request: path[128], offset u32, page u8, page offset u16, maximum u32; result DEHL. Validate absolute path, page range, overflow and allocator ownership. Reserve pages before transfer; never overwrite ROM-owned pages. Short reads and failure cleanup need target proofs. |
| Optional for matchmaking (`SPXMATCH_CHANNEL1`), hardware and FuseX proof pending | Second controller channel | 1.1 exposes a separate workspace and command/status pair; it is raw access, not a new blocking SDK call. 1.4-5217bab9 runs it as its own RP2350 task (`controller1`), so `spxmatch` can leave channel 0 to `$3EF0` operations, DNS and XFS reads. Other uses stay consumer driven, with exclusive channel ownership, bounded polling and reset/timeout lifetime rules. Keep blocking calls out of ISR. |
| Optional diagnostics | Settings read and bootloader diagnostics | SDK operations 9 and 11 can support explicit diagnostics. Keep settings writes, upgrade and DivMMC policy changes outside normal backend startup. |
| No port needed | USB Kempston input and DivMMC integration | USB controller emulates Kempston in firmware. `esxdos://` exposes an externally connected DivMMC through VFS; it does not turn this Classic 48K target into a Next/esxDOS application. |

Bulk reads can reduce Z80 copies but consume 4 KiB allocator pages and require
paging/stack/interrupt proofs. Two channels add live request ownership and can
increase controller contention; neither establishes a cycle or latency saving
without measurement. Wi-Fi metadata needs 71 caller-owned bytes; the XFS request
needs 139. No new resident buffers, caches, workers or SDK/toolchain downloads
are required for the existing driver. New modules should remain selectively linked.
The initial firmware-review changes did not alter the existing TCP/VFS runtime.
The later optional Wi-Fi module has its own footprint and validation record in
[status.md](status.md); no cycle, contention, peak stack or cartridge latency
improvement is claimed.

## Primary references

- [Official 1.1 announcement](https://blog.spectranext.net/spectranext-1-1-whats-new)
  establishes release/features/hardware split, not assembly ABI.
- [SDK header](https://github.com/spectranext/spectranext-sdk/blob/d03fe7e3127ecbb2b2670e5a1a59fdaaaff00813/include/spectranext.h)
  and [SDK wrappers](https://github.com/spectranext/spectranext-sdk/blob/d03fe7e3127ecbb2b2670e5a1a59fdaaaff00813/libraries/libspectranet/spectranext_api.asm).
- [Controller layout](https://github.com/speccytools/fusex/blob/30a3af3a6dd158bad04a5339e6f43d0e71d5e133/peripherals/nic/spectranext_controller_layout.h),
  [controller implementation](https://github.com/speccytools/fusex/blob/30a3af3a6dd158bad04a5339e6f43d0e71d5e133/peripherals/nic/spectranext_controller.c)
  and [shipped controller binary](https://github.com/speccytools/fusex/blob/30a3af3a6dd158bad04a5339e6f43d0e71d5e133/roms/spxcontroller.bin).
- [Official two-channel example](https://github.com/spectranext/spectranext-examples/blob/bb8f8f1e00806dbd9bba4775e27deedcf4bcfd86/bad-apple/controller.asm),
  [SFTP](https://docs.spectranext.net/filesystem/sftp) and
  [USB storage](https://docs.spectranext.net/filesystem/usb).
