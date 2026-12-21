# Binding sources

Binding provenance for the device canon. Read this file when validating or
changing device facts; normal implementation work uses the relevant surface
document instead.

## OTA review 2026-12-21

Both OTA channels served `2.1-d4450169`, built on 2026-12-11. The
3,855,312-byte MXNS image has SHA-256
`374e90377c5c44f0fa0f84cc8966373901f24627f62390d90fcb39e7c7567983`.
The SDK and ROM repositories had no commits after the 2026-12-10 review.
[Official image](https://ota.spectranext.net/2.1-d4450169-SPECTRAN.EXT).

Compared with `2.1-981cb29b`:

- The TNFS module on flash page `$03` clears the user and password pointers
  of the mount record (`IX+6` to `IX+9`) before parsing a URL. A URL without
  credentials previously left them unset. `spxmount` supplies all five
  pointers itself and does not use this parser.
- The other 31 Z80 flash pages, the ESP32-C3 application and the ROM filesystem
  contents are identical. The RP2350 application differs in its GNU build ID,
  the version string and two file timestamps.
- Controller page `$48` differs only in the version string at `$23CD-$23D4`,
  outside the code covered by the operation-22 signature (`$FEC8`).

The controller identity, HTTPS mount, Vault dispatcher and XFS capacity checks
passed on the unpacked image. The driver and the installer admit this exact
build, ordered after `2.1-981cb29b`. Cartridge tests are pending.

FuseX [1.10.2-fusex-0.1](https://github.com/speccytools/fusex/releases/tag/1.10.2-fusex-0.1)
bundles the same Z80 flash and controller page byte for byte. The
`bootstrap-fusex` pin stays at 1.10.1-fusex-0.3.

```sh
python3 driver/tests/test_input_ota.py build/firmware/2.1-d4450169
python3 driver/tests/test_https_mount_ota.py build/firmware/2.1-d4450169/z80/page0b_xfs_filesystem.bin
python3 driver/tests/test_spxvault_rom.py --rom-dir build/firmware/2.1-d4450169/z80
python3 driver/tests/test_spxf_space_rom.py --beta2-flash build/firmware/2.1-d4450169/z80/flash.bin
make -C driver library
python3 driver/tests/test_open_long_ota.py driver/build/lib build/firmware/2.1-d4450169
```

`test_open_long_ota.py` runs the compiled `spxf_open_long()` on the real
dispatcher and XFS module, with a modeled controller. It passes on
`2.0-79607872`, `2.0-cba36a12`, `2.1-9ba5a90d`, `2.1-981cb29b` and
`2.1-d4450169` for names of 127 to 507 bytes. On FuseX 1.10.2-fusex-0.1 the
`open-long-proof` TAP reported **`PASS LONG OPEN`** against the HTTP fixture.
On 1.10.1-fusex-0.3, with ROM 1.5, it reported `PASS LONG OPEN REFUSED`.

## SDK and OTA review 2026-12-10

The official SDK release `2.1` points to commit
`1c8b07482c41a8ec585b1bda7966e7c08f033c93`. Compared with our November
reference `f62819b1`, it adds the Vault wrappers and documents authenticated
HTTPS mounts, the engine output overlay and controller workspace destinations.
The controller command definitions now share a header across C and assembly.
[Release](https://github.com/spectranext/spectranext-sdk/releases/tag/2.1) · [Delta from November](https://github.com/spectranext/spectranext-sdk/compare/f62819b160892d6bc02db821fe84814d7e1b33d5...1c8b07482c41a8ec585b1bda7966e7c08f033c93).

Both OTA channels served `2.1-981cb29b`. The 3,855,312-byte MXNS image
passed length and payload digest checks. Its complete SHA-256 is
`0e9a6dec10e92ffb3809b81f47273e0fa476efb337ff6702e2a5e1c044d146dd`.
[Official stable image](https://ota.spectranext.net/2.1-981cb29b-SPECTRAN.EXT).

- Replayed operation 15 on `2.0-cba36a12`, `2.1-9ba5a90d` and
  `2.1-981cb29b`. Each returns its OTA identifier. Operations 14 and 23
  retain their input/status contracts. These three and `2.0-79607872`
  share the operation-22 mailbox signature (`$FEC8`), page 0 socket ROM
  and page 8 configuration module. The driver admits these exact builds for
  the reviewed 2.0 features. Installer build order follows the beta and
  stable images within each release line.
- Both 2.1 images have the same Vault module on flash page `$10` (SHA-256
  `3ef36acbea4e31576c28a35ab9680aed5644f067dbf0fd26f91f29f3af54d756`)
  and XFS module on page `$0B` (SHA-256
  `48a101fe1283bcbe9a32a5dcbe8124816da03d358a0838af8c9fb04d55cec161`).
  XFS stages the scheme at `$1188` and the credential at `$11C8`.

To reproduce with the unpacked image and z88dk on PATH, run the following
from the repository root. [Firmware extraction](firmware-image.md).

```sh
python3 driver/tests/test_input_ota.py build/firmware/2.1-981cb29b
python3 driver/tests/test_https_mount_ota.py build/firmware/2.1-981cb29b/z80/page0b_xfs_filesystem.bin
python3 driver/tests/test_spxvault_rom.py --rom-dir build/firmware/2.1-981cb29b/z80
```

## OTA review 2026-12-08

| Channel | Firmware | SHA-256 of complete OTA image |
| --- | --- | --- |
| [Stable](https://ota.spectranext.net/2.0-cba36a12-SPECTRAN.EXT) | `2.0-cba36a12` | `7d4b2a7fc58e1d14e5b53614fc7b26e5f2940b963bb6e5a53b3827a74560156a` |
| [Beta](https://ota.spectranext.net/beta-2.1-9ba5a90d-SPECTRAN.EXT) | `2.1-9ba5a90d` | `33a9abc05ec3eefe52e61911b915ff508f24e0256ecf8c12f4a5d4a7b946e25e` |

Both images passed the MXNS header length and payload digest checks.
The [2.1 review](firmware-2.1.md) records the Vault ROM module, SDK coverage
and the comparison with stable 2.0.

## OTA and SDK review 2026-11-29

The production channel still served `1.5-540277fd`. The beta channel served
`2.0-79607872`, SHA-256 `630d58ced53a421f3be22b8983fff22f9965001f551fdf9469392ce757fa634e`
(3,780,068 bytes). The SDK revision was `f62819b160892d6bc02db821fe84814d7e1b33d5`.
See the application contracts, ROM observations and verification commands in
the [beta review](firmware-2.0.md). [OTA image](https://ota.spectranext.net/beta-2.0-79607872-SPECTRAN.EXT) · [SDK revision](https://github.com/spectranext/spectranext-sdk/tree/f62819b160892d6bc02db821fe84814d7e1b33d5).

## OTA review 2026-11-25

| Channel | Firmware | SHA-256 of complete OTA image |
| --- | --- | --- |
| [Stable](https://ota.spectranext.net/1.5-540277fd-SPECTRAN.EXT) | `1.5-540277fd` | `3dcee9f0ffdb17837c01f927eebbd8356b89c1cf71168226df692248fdab1e87` |
| [Beta](https://ota.spectranext.net/beta-1.6-5fa04408-SPECTRAN.EXT) | `1.6-5fa04408` | `f2f5e5195f23ebda749a6ea45a651df2eaf6268fda5eacf8bfa807a806af3113` |

Both images match the 32 previously recorded bridge and controller facts for
`1.4-32d4e8c5`. Four additional facts follow the XFS module's `UNLINK`,
`MKDIR`, `RMDIR` and `RENAME` vectors. In 1.5 all four depend on the slot
left by the preceding XFS call. In the 1.6 beta all four save A across the
page switch and store the slot at `$1006` before copying the path. Stable
1.5 is the binary comparison baseline. Physical persistence acceptance uses
the separate [Q15 procedure](persistence.md).

In both images XFS page `$0B` writes the OPEN name at `$1008` and flags
at `$1088`. RENAME puts the second name at `$1088`, and CHMOD writes mode
at `$1106`. TNFS (module ID `$FA`) serializes paths separately. The XFS
VCLOSE backend-error exit releases the file mapping and VFS slot before
returning carry. On 1.5 the public SIZE/FREE vectors call the path parser
at `$0D62`. On the reviewed beta they call the mount dispatcher at `$0D68`,
and the XFS module returns the KiB count in DEHL. The beta's bundled
`engine-local` self-test specifies the `image` command and 6,912-byte SCR.

On Classic 48K, the official Windows FuseX release `1.10.1-fusex-0.3`
returned `VERSION 1.5-540277fd` via operation 15. The complete 128 KiB
Spectranet ROM in the ZIP matches the stable OTA Z80 flash (SHA-256
`2f36aa343d0c30ed74a730ab70a1979d14553c90034cbbadf659d360a7fae3c9`).
Installer manifests and the hardware-report parser recognize this exact
build for version ordering. A consumer handoff still requires its physical
test results. [Verified emulator release](https://github.com/speccytools/fusex/releases/tag/1.10.1-fusex-0.3).

The released [SDK 0.1.4](https://github.com/spectranext/spectranext-sdk/releases/tag/0.1.4)
exposes the synchronous engine call. The author's
[current API documentation](https://docs.spectranext.net/api/libraries/spectranext#spectranext_enginecall_async--spectranext_enginecall_result)
also describes asynchronous submission and polling. The SDK
[header inspected](https://github.com/spectranext/spectranext-sdk/blob/ec347e926d3e8a727a033299e9eb1e1920a5e974/include/spectranext.h)
has no declarations for that pair. The latest published emulator checked was
[FuseX 1.10.1-fusex-0.3](https://github.com/speccytools/fusex/releases/tag/1.10.1-fusex-0.3).

## Version review (2026-10-29)

The [firmware 1.2 recheck](firmware-1.2.md#recheck-2026-10-29) records FuseX
0.6–0.8 (latest stable `1.10.0-fusex-0.8`, firmware `1.2-f844ddb7`), the
withdrawn 0.4 release, the published ROM source, build-dependent UDP
`RECVFROM` boundaries and the eSXDOS compatibility layer. SDK 0.1.4 and the
examples are unchanged. Operation 21 and the paging helpers hold on the 0.7
and 0.8 images. The `bootstrap-fusex` pin stays at 0.3.

## Previous version review (2026-10-16)

[Firmware 1.2 / SDK 0.1.4 review](firmware-1.2.md) binds operation 21 from the
shipped FuseX `1.10.0-fusex-0.4` controller (`1.2-c11ebaa1`, commit
`aa2727be`) and SDK 0.1.4 (`13f6218c`), and records the matchmaking rules.
FuseX 0.4 is a prerelease; the stable pin below is unchanged.

## Version review (2026-10-15)

[Firmware 1.1 / SDK assessment](firmware-1.1.md) pins the complete source
revisions, release dates, binary hashes, register contradictions and validation
scope. Latest stable SDK remains 0.1.3 (`d03fe7e3`); latest stable FuseX is
`1.10.0-fusex-0.3` (`30a3af3a`), carrying firmware `1.1-88b77c01`.
The backend itself has no published tags or GitHub releases at this check;
its changelog continues tracking the first release under `Unreleased`.

Binding additions: SDK `include/spectranext.h` and
`libraries/libspectranet/spectranext_api.asm`; FuseX
`peripherals/nic/spectranext_controller_layout.h`, controller implementation,
and the shipped `roms/spxcontroller.bin` plus `roms/spectranet.rom`.
The 1.1 operation-7 handler at `$212A` uses HL, despite the live syscall
summary saying DE. Current Wi-Fi operation 2 copies 71 bytes, not 64;
operation 3 accepts a BSSID pointer in BC, or zero. Current XFS overlay
documentation supersedes the old unqualified layer-order summary; the older
hardware observations below remain evidence only for their recorded builds.

XFS follow-up, checked 2026-10-15: FuseX `30a3af3a`'s
`peripherals/fs/xfs.h` defines internal `xfs_stat_info.storage` values 0-3, but
`peripherals/fs/xfs.c` drops that field from public STAT and READDIR output.
The STAT serializer emits the 22-byte numeric prefix and two empty strings;
the directory extension carries type, size and mtime, without storage.
This does not bind a storage query for physical firmware. SDK 0.1.3 has no
separate bounded query; the production experimental STAT gate remains closed.
[Q15 acceptance preparation and source links](persistence.md).

## Binding source inventory

Wi-Fi module binding, checked 2026-10-15: SDK 0.1.3's header and wrappers agree
with the shipped current controller: scan op 1 returns count in A; op 2 uses
C/DE and copies 71 bytes; op 3 uses HL/DE/BC with two fixed 64-byte text reads;
op 4 disconnects. The 0.8 ROM in the historical FuseX control copies 64 bytes
at `$0E56` and ignores the incoming BC BSSID hint on join. `spxwifi` therefore
clears all 71 result bytes and needs no version probe. This is old-ABI evidence,
not support/physical acceptance for 0.8. [Contract and validation](wifi.md).

1. Spectranet wiki — **assembly** socket ABI and tutorials:
   https://spectrum.alioth.net/doc/index.php/Software
   https://spectrum.alioth.net/doc/index.php/Spectranet:_Tutorial_2
   https://spectrum.alioth.net/doc/index.php/Spectranet:_Tutorial_5
   and the per-call pages linked from Software (`Socket`, `Bind`,
   `Listen`, `Accept`, `Connect`, `Send`, `Recv`, `Poll`, `Close`,
   `Gethostbyname`).
2. Spectranext programmer docs — cart hardware, paging, `$3EF0`,
   detect, TLS, XFS, SDK:
   https://docs.spectranext.net/api/syscalls
   https://docs.spectranext.net/api/detect
   https://docs.spectranext.net/api/libraries/spectranext
   https://docs.spectranext.net/api/ports
   https://docs.spectranext.net/development/memory
   https://docs.spectranext.net/classic/guidance-to-programmers
   https://docs.spectranext.net/development/tls-https-sockets
   https://docs.spectranext.net/filesystem/overlayed-filesystem
   https://docs.spectranext.net/development/sdk
   https://docs.spectranext.net/api/basic
   https://docs.spectranext.net/tutorials/setting-up-mounts
   https://docs.spectranext.net/development/syncing-with-computer
   https://docs.spectranext.net/publishing/publish-a-resource
   https://docs.spectranext.net/filesystem/https-fs
   https://docs.spectranext.net/api/matchmaking/controller
   https://docs.spectranext.net/api/esxdos

3. Spectranet ROM sources — the jump table itself. Binding for
   addresses, register conventions, and constants when a wiki page is
   missing or a vendor page is vaguer:
   https://github.com/spectrumero/spectranet
   `include/spectranet.inc` (all entry addresses),
   `rom/vfsinterface.txt` (VFS registers),
   `include/fcntl.inc` (`OPEN` flags), `include/errno.inc` (ROM error values),
   `include/stat.inc` (`STAT`, file modes), `rom/save7ffd.asm` (host paging
   detection).

   Checked 2026-08-17: `spectranet.inc` agrees with the socket and
   paging tables here. It puts `READDIR` at `$3ED8` and `CLOSEDIR` at
   `$3EDB`; a vendor summary listing `READDIR` at `$3EDB` is wrong.
   Rechecked 2026-08-25: `errno.inc` binds `ENOENT=$02`, `EEXIST=$0B`,
   `ENAMETOOLONG=$15`, `EOF=$21` and `TNOTMOUNTED=$23`; host POSIX errno
   numbers are not interchangeable with these ROM bytes.

4. The shipped Spectranext cartridge firmware image itself, when a jump-table
   entry's register convention is not stated anywhere else. Binding only for
   that entry, and only with the build recorded beside the claim.
   [firmware-image.md](firmware-image.md) unpacks and disassembles an OTA
   `SPECTRAN.EXT` for such checks; its listings are evidence, not canon.

   Checked 2026-08-26 against `0.8-f15fefb8` (the image in the pinned FuseX
   profile; the emulator is not the oracle, its firmware image is). The `$3E00`
   jump table is a template at flash offset `$3F00`, copied into permanent
   SRAM. `RESERVEPAGE $3E9F` vectors to `$0B9F`: it scans 25 owner bytes at
   `$3FD4` for pages `$C1..$D9`, treats a zero byte as free, stores the
   caller's `A` into the slot it hands back, returns the page in `A`, and on
   exhaustion sets carry leaving the last byte it scanned in `A`. All three ROM
   call sites load a non-zero tag immediately before the call (`ld a,$D7`,
   `ld a,$DB` twice, and `ld a,($3F07)`). `FREEPAGE $3EA2` vectors to `$0BB6`
   and simply clears the slot for the page in `A`. `PUSHPAGEA $3E81` (`$0F62`)
   is `ld ($3F88),hl / ld hl,($3F06) / ex (sp),hl / push hl / call SETPAGEA /
   ld hl,($3F88) / ret`, so it leaves the displaced page on the Z80 stack;
   `POPPAGEA $3E84` (`$0F71`) consumes it. `SETPAGEA $3E33` (`$0F4C`) writes
   the live page byte at `$3F06`, not `$3F05`.

   Firmware 1.0 (`1.0-35711222`, in FuseX `1.10.0-fusex-0.1`, released
   2026-10-06 with SDK 0.1.3 at `d03fe7e3`) adds SPECTRANEXT operation 15,
   `spectranext_get_version()`: HL points to a 32-byte buffer outside Page B
   and receives the NUL-terminated build version. Checked 2026-10-06 in FuseX:
   1.0 returns no carry and `1.0-35711222`; `0.8-f15fefb8` returns carry with
   A unchanged (15) and the buffer untouched. The 1.0 ROM no longer contains
   the SN Index module (`$DB`). The firmware author reports that 1.0 also
   fixes LSEEK on a retained HTTPS descriptor; cartridge acceptance was later
   reported on 2026-10-06 in [status.md](status.md).

   The register notes above come from the 0.8 image. The `0.9-6fc153a3`
   build was checked on hardware for the behavior recorded in the ledger.

5. Spectranext ROM sources — the Z80 side of the cartridge firmware:
   https://github.com/spectranext/rom (published 2026-10-18; checked at
   `1c1708a721204a9a04e60236f87033f675dcc1bd`, `rom/VERSION` `1.2-80dca1f2`).
   Binding for Spectranext-specific Z80 code at a recorded commit: controller
   gateway, matchmaking module, `modules/esxdos` and UDP changes. Inherited
   Spectranet entries stay bound by item 3. The checked commit predates the
   FuseX 0.7 and 0.8 images and differs from them; for those builds, item 4
   wins ([UDP example](sockets.md#udp-datagram-boundaries)).
