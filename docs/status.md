# Hardware evidence

This log records observed results on the Spectranext cartridge and the
scope of the corresponding emulator and host checks. Use the
[toolchain guide](toolchain.md) to run the proof TAPs.

| Capability | Physical result |
| --- | --- |
| [ICMP echo to the LAN router](#icmp-echo-to-the-lan-router-2026-11-29) | The native driver and the SDK each verified an Echo Reply on beta 2.0. The native TAP reported one frame. |
| [TCP and VFS basics](#driver-proof-evidence-2026-08-18) | Outbound TCP, inbound accept and data transfer, file I/O |
| [Selective linking](#selective-backend-link-on-cartridge-2026-11-27) | Native and compact XFS libraries exercised in one TAP |
| [Asynchronous engines and mount slots](#async-engine-and-xfs-mount-slots-on-cartridge-2026-11-28) | HTTP work and foreground polling completed. Mount alternation reached the intended file |
| [Replacement after restart](#mounts-persistence-on-cartridge-2026-11-28) | Exactly four bytes survived the reported Spectrum power cycle |
| [Q15 layered-storage cases](#q15-persistence-on-cartridge-2026-11-27) | Phases 2 and 3 passed. See the test record for missing firmware and setup details |
| [Pending hardware coverage](#pending-physical-validation) | Vault and authenticated HTTPS on 2.1, optional Wi-Fi, USB storage and version-specific XFS cases |

## ICMP echo to the LAN router (2026-11-29)

On cartridge firmware `2.0-79607872`, the revised `NATIVE20.TAP` displayed
`Gateway unavailable`. The operator entered `192.168.0.1`, the LAN router,
at the `Target IPv4:` prompt. The screen showed `ICMP ECHO VERIFIED`, an
elapsed time of one Spectrum frame and **`PASS BETA2 NATIVE ICMP`**.
The native `spxicmp_ping()` validated the reply source, ICMP checksum,
identifier, sequence and payload, then successfully closed its RAW socket.
The same run reported expander state 0, progress 0, gamepad state 4 and
Kempston 0.

The native TAP read back from TNFS was 9,340 bytes, SHA-256
`fe27b7f5feb16fb9bd12e299a88770a03e5a397761bc7777b8af0b172232288d`.
The earlier native TAP had passed `255.255.255.255` to the driver, which
returned `SPXN_EINVAL` (`-6`) before opening a socket.

The operator ran `PING20.TAP` on the cartridge against the LAN router
(`192.168.0.1`) and reported **`ICMP ECHO VERIFIED`**. This verdict requires
the expected source IPv4, a valid ICMP checksum, matching identifier, sequence
and payload, and a successful socket close. The TAP accepts firmware builds
whose banner starts with `2.0-`. The operator did not report the full banner
or the round-trip time.

The served TAP was 7,532 bytes, SHA-256
`448708efc7402d6211f56d6f0c9f21805d84ab9addb709908edb6ad08acdff9c`,
linked with the [official SDK at f62819b1](https://github.com/spectranext/spectranext-sdk/commit/f62819b160892d6bc02db821fe84814d7e1b33d5).
See the [probe and loading instructions](../driver/icmp_proof/README.md).

## Async engine and XFS mount slots on cartridge (2026-11-28)

| TNFS TAP | Physical verdict | SHA-256 |
| --- | --- | --- |
| `ASYNC.tap` | `PASS ENGINE ASYNC` | `fb86bf236d21804e7acbef4272da0d8b4944663054ed770738d12ad528353e6e` |
| `LATENCY.tap` | `PASS ENGINE ASYNC LATENCY` | `c88edb1e86ca5dff21e2caec94286aa227c0d48a13bffa13d3a13de16ca93360` |
| `MOUNTS.tap` (first run) | `FAIL XFS MOUNT SLOT` | `65cc6a9956650641e04c0ff51faf0db93c70e3ce71d4ab04d1efe090b2208d0b` |
| `MOUNTDBG.tap` | `/MTS_B READ 5 ROM 0` (`LOCAL`) | `5f34cb5081ae1a5cde8b43aef367580e5f442d815453c968d194f3dd408608b1` |
| `LAYER.tap` | `LAYER HID ATOM` | `c0da7e4e56759d1e04f76353382413808a284cf763e79662844d8b3efc1a009c` |
| `MOUNTS.tap` (corrected) | `PASS XFS MOUNT SLOT` | `947dcb1699c8e94d74e977feec8e4db22c137c4f94074049c6a8a5aa7a8f25ad` |

ASYNC used channel 0 while channel 1 owned the request, read back `42` and
recognized the unknown-engine error. LATENCY also read back `42` from a
single delayed HTTP request. Submission took 1 frame, the first poll took
0 frames and its result was observed 1 frame after the start. Of 54 polls,
53 returned pending. The foreground loop advanced 53 times over a pending
span of 52 frames. Total time was 54 frames and the maximum gap between
polls was 1 frame.

The first MOUNTS run reported `SELF SELECT 1` and the expected `NATIVE OPENDIR 0 CLOSEDIR 0`.
After the last HTTP marker read, the atomic replacement call reported success.
The subsequent check for exactly four bytes `ATOM` in local `/MTS_B` failed
with `FAIL ATOMIC LOCAL TARGET ROM 0`. MOUNTDBG read back the original five
bytes `4C 4F 43 41 4C` (`LOCAL`). The exact firmware build was unreported.

LAYER repeated the replacement on the fresh destination `/MLY0_B` with
temporary `/MLY0_T`. The cartridge reported the following sequence.

```text
PRE DST LOCAL TMP ABSENT
REPLACE 0 STAGE 6 ROM 0
POST DST LOCAL TMP ABSENT
UNLINK DST 0 ROM 0
PEEL DST ATOM TMP ABSENT
LAYER HID ATOM
```

Stage 6 is RENAME. After it succeeded, the original `LOCAL` remained
visible at the destination. A single unlink of that visible entry exposed
the four bytes `ATOM` at the same path. This explains the MOUNTS readback
failure. The diagnostic does not identify the physical storage layers.

On the cartridge, the corrected 11202-byte `MOUNTS.tap` reported
`SELF SELECT 1` and `NATIVE OPENDIR 0 CLOSEDIR 0`. The first reopen of
`/MTS_B` after the replacement printed `OK /MTS_B READ 4 ATOM`, followed
by **`PASS XFS MOUNT SLOT`**. Both mount profiles also passed in FuseX. The Z80 harness
also exercised a visible five-byte shadow above the renamed file and
injected read, close and rename failures. TNFS served the verified TAP
bytes and the HTTP fixture served `REMOTE`.

## MOUNTS persistence on cartridge (2026-11-28)

After switching the Spectrum off and back on, the operator reported
`OK /MTS_B READ 4 ATOM` and **`PASS MTS PERSIST 2/2`**. The second phase
opened the destination read-only, checked its exact length and contents,
verified the committed test marker and found the temporary absent. The
preparation phase explicitly commits the marker after atomic replacement.
The destination is read back directly after the replacement and again after
the power cycle.

The TAP was served over TNFS as `MTSPWR.tap`, 9618 bytes, SHA-256
`8f0093afabcc01f035f4d3834d37e5e0cf76b0133bf46e5952193c30b54eb122`.
The operator confirmed the Spectrum power cycle. The exact firmware build,
board revision, USB storage state and cartridge power arrangement were unreported.

## Q15 persistence on cartridge (2026-11-27)

The two cartridge screenshots show `OBSERVED XFS Q15 2/3` and
**`PASS XFS Q15 3/3`**. The values match on both screens.

```text
OVER COMMIT 0 / SHADOW UNLINK 0
UPDATE OPEN 0 / COMMIT 3
```

On the final run, Q15 read back `NEW-COMPLETE` from both the overwritten
file and the atomic replacement. The temporary was absent. Removing the
shadow had exposed the original `ABCDEF`. The file opened for update still
contained `ABxyEF`, even though its commit had returned ROM error 3 (EIO).

The TAP served over TNFS as `Q15.tap` was 11159 bytes, SHA-256
`364b3d78c9ea34d255018e274e595a73fad071ab40c67d86df834d5703cc2d2b`.
The photos cover phases 2 and 3. The firmware build, board revision, first
boot, physical power cycles and USB state await operator confirmation. The
TAP selects local slot 0 and prints the no-USB heading unconditionally.
[Test procedure and verdicts](persistence.md).

## Selective backend link on cartridge (2026-11-27)

The cartridge loaded `backend-proof.tap` over TNFS as `BACKEND.tap` and
printed **`PASS BACKEND GUARDS`**. The 10092-byte TAP has SHA-256
`2cdd2a9de670a3b0e639e1812622a21b9a9583e6aabe763859adaaa2f8348b75`.
Board revision and exact firmware build were unspecified.

The proof links the native driver and compact XFS archives together. It
rejected an overflowing SRAM span and invalid VFS paths, preserved the
temporary file after an invalid replacement, and created and overwrote a
relative destination through the compact adapter. `OK ZIP UNKNOWN ENGINE`
confirmed that the driver reported the cartridge's unknown-engine reply
(`$FF`). ZIP extraction, a successful SRAM transfer and persistence across
power cycles each require a separate test.

## Pending physical validation

- **Wi-Fi:** real scan/BSSID/RSSI, join with and without a BSSID hint,
  authentication failures, DHCP, disconnect and repetition on the previous
  supported firmware. [Builds and checklist](wifi.md).
- **XFS on firmware 1.1, without USB storage:** execute Q15 three times with
  two physical power cycles, preserving all outputs and immutable markers.
  Overwrite, shadow deletion, update and atomic replacement remain unaccepted
  on 1.1; production persistence policy is unchanged. [Procedure](persistence.md).
- **USB/revision C:** separately validate visible layers, persistence, rename
  and ejection. Q15 does not certify USB or copying USB files to onboard flash.
- **Long OPEN:** run `open-long-proof.tap` on `2.1-d4450169`. Expected
  verdict: `PASS LONG OPEN`. It passed over HTTP on FuseX, which runs the same
  Z80 ROM with its own controller code. HTTPS is untested.
  [Build and fixture](storage.md#long-paths-and-signed-urls).

Host, target-link and FuseX results below do not close these physical cases.
Record board, exact firmware build and artifact hashes with each acceptance;
earlier hardware evidence remains valid only for its recorded configuration.

<a id="vault-on-beta-21"></a>

### Vault on firmware 2.1

**Pending on physical hardware.** Build [the Vault example](../examples/vault/vault.c)
with `make -C examples` and load `examples/build/vault.tap` on
`2.1-d4450169`. It uses the dedicated key `spectranext.example.vault` and
the disposable value `vault-ok` (8 ASCII bytes). The first approved save on a new cartridge
provisions its device key in one-time programmable memory.
[Firmware review](firmware-2.1.md).

1. Select **I** to import, scan the QR code from a phone on the same LAN and enter
   the test value. Check the key name on the Spectrum, approve **Save and use**
   and verify that the program receives the expected eight bytes.
2. Switch off all power to the Spectrum and cartridge. Power up, relaunch
   the program and request the saved key by name without importing it again.
3. Decline the first read. Verify that the program reports cancellation and
   returns `-1`. Relaunch, select **R** again, approve the new prompt and
   check for `PASS: eight test bytes matched`. Relaunch and select **D**
   to remove the test entry. A subsequent launch should offer **I** again.

Record the board revision, displayed firmware build, test program and SHA-256,
power-cycle confirmation and both read results. A pass requires cancellation
on the declined read and an exact match on the approved read after power loss.

Authenticated HTTPS has a separate pending check. Mount a controlled HTTPS
origin with a disposable Bearer token and read a private file. Verify that
the initial HEAD and file request authenticate and that a redirect to a second
controlled origin omits the header. Record status codes and header presence
only. [Descriptor and ROM coverage](firmware-2.1.md#authenticated-https).

## XFS persistence Q15 preparation (2026-10-15)

The [three-boot Q15 proof](persistence.md) covers overwrite of a committed name,
shadow deletion, a non-creating update and `spxf_replace_atomic()` without an
extra destination commit. Separate immutable armed/running markers and a new
checksummed result record avoid the earlier proofs' in-place phase overwrite.
Partial or interrupted sequences fail without removing evidence.

**Host PASS:** verdict tests complete three simulated boots under both the
legacy in-place and RAM-overlay models, including short transfers. Injected
commit/data loss, volatile rename, corrupt record/marker, stale paths,
directory/close errors and invalid transfer counts fail as intended. Final
phase does not write; a live foreign handle is left untouched.

**Target PASS:** `sdcc_iy` compiles and links the real VFS/atomic helper/ROM
bridge and console, with no TCP or experimental STAT. TAP is 10950 bytes;
CODE payload is 10870 bytes (10159 CODE section), BSS 386 bytes. These are the
complete diagnostic's costs, not added resident production memory. Peak stack,
cycles, flash contention and physical I/O latency remain unmeasured.

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| `persistence-proof.tap` | 10950 | `a33f07e4735ffc9ffe2e70a53fe0b35dbfa61600373f17f47eae72fe1fc82f0a` |
| `persistence-proof_CODE.bin` | 10870 | `a82008e9ddfd3efb14527508ed759614845bca3bfee4239cc965c3be2e27c725` |

**FuseX setup PASS:** the same TAP reports `SETUP XFS Q15 1/3` through fresh
private profiles on current firmware 1.1 (`1.10.0-fusex-0.3`) and previous 1.0
(`1.10.0-fusex-0.1`). This verifies ROM execution and setup, not durability.
An injected phase-1 fixture on current FuseX reaches the second-phase shadow
test and correctly reports `FAIL XFS Q15` / `SHADOW VIEW ERR 2`: its host-file
backend has no committed lower copy to reveal after unlink. No done marker or
durability PASS is emitted. This is a successful negative verdict, not a
cartridge storage regression.

Physical 1.1/no-USB acceptance and a safe bounded storage-layer query remain
pending; USB needs a separate proof. Production persistence policy is preserved.
The pinned emulator's internal storage metadata does not reach its public
STAT/READDIR serializer, so enabling `spxf_stat()` would not solve that gap.

## Optional Wi-Fi module: API 0.11.0 (2026-10-15)

`spxwifi` now provides scan, 71-byte SSID/BSSID/signed-RSSI results, join from
134-byte caller-owned fixed-width credentials, and disconnect. Preclearing AP
results supports the old 64-byte ROM copy; old joins ignore the BSSID hint.
The module does not query the firmware version or link TCP/VFS and adds no
resident driver state. The platform firmware minimum is unchanged.

**Host PASS:** the API suite covers count 0/1/64/255, legacy/current result
writes, termination/canaries, negative RSSI, every optional BSSID byte, open AP,
credential bounds, non-Spectranext rejection, ROM carry and raw errors. The
scan verdict suite passes five cases; the opt-in join verdict suite passes ten,
including a scripted positive DHCP result, no-DHCP timeout, ROM status failure,
request rejection, cleanup and final disconnect failure/state timeout.

**Target PASS:** standalone Wi-Fi link/footprint gate and complete API 0.11.0
surface link pass with `sdcc_iy`. The standalone comparison reports **434 bytes
incremental linked CODE, 0 bytes BSS** versus the same CRT/ROM bridge and caller
objects without Wi-Fi calls. That CODE includes call sites and newly needed
library helpers, not a claimed per-function size. Caller-owned buffers remain
71 bytes per AP result and 134 bytes per credential object; peak stack/cycles
and physical radio latency have not been measured.

**FuseX scan PASS:** the same scan TAP reports one AP, zero unavailable
BSSID/RSSI metadata and `PASS WIFI SCAN` on current `1.10.0-fusex-0.3`
(firmware 1.1), previous `1.10.0-fusex-0.1` (1.0), and historical
`1.8.0-fusex-0.7` (0.8). The historical control confirms the SSID-only ABI;
it does not admit 0.8 as a supported platform.

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| `wifi-proof.tap` | 6671 | `f6281f03ea5e4b5142ca038837d63e480af15674f4f3c049ec5b3e7cd367fa24` |
| `wifi-proof_CODE.bin` | 6591 | `301df2aae31ae0ed971fd6acbf81200359868dd6c7d370d7206ef70878282071` |
| `wifi-fixture/wifi-join-proof.tap` | 7190 | `f20b232ac623a2cce7033f4199a86c1cb2ceae4eccdac23d7c195bba1fc1096f` |

The join TAP above is compiled with the fictitious host fixture, not real AP
credentials. In current and historical FuseX it fails closed at `WAIT IP`.
The current official controller's join stub only sets associated state 2,
never DHCP/IP state 3; see
[`spectranext_controller.c`](https://github.com/speccytools/fusex/blob/30a3af3a6dd158bad04a5339e6f43d0e71d5e133/peripherals/nic/spectranext_controller.c).
This is a negative emulator verdict and supplies no positive radio/DHCP evidence.

Physical scan metadata, authentication, BSSID selection, DHCP and disconnect
remain pending. The scan-only TAP never changes association; the separate
opt-in join target requires private credentials and owns the test radio session.
[API, build steps and physical checklist](wifi.md).

## Firmware 1.1 / SDK review (2026-10-15)

Official metadata confirms SDK `0.1.3` at `d03fe7e3` remains the latest stable
SDK, and FuseX `1.10.0-fusex-0.3` at `30a3af3a` is the latest stable emulator.
Its shipped ROM and controller both identify firmware `1.1-88b77c01`.
The installer admits that exact build after `1.0-35711222`; this records build
identity/ordering and does not grant cartridge persistence acceptance.
Pinned source revisions and binary hashes, the operation-7 HL/DE documentation
contradiction, and the port recommendations are in [the assessment](firmware-1.1.md).

**FuseX PASS:** the rebuilt `info-proof.tap` on Classic 48K through a fresh
private profile emitted `OK DETECT`, `OK INFO`, `STATUS 0`, `NO MESSAGE`,
`VERSION 1.1-88b77c01` and `PASS`. Empty operation-7 messages are valid; the
proof now mirrors screen output through the existing `$043B` console helper.
The portable archive was downloaded, its pinned SHA-256 verified and its
actual bytes installed through the bootstrap path. The new distribution needs
XML config; the tooling preserves that format and migrates its old INI output.
The same final TAP also passed against FuseX `1.10.0-fusex-0.1`, returning
`VERSION 1.0-35711222`, with its legacy INI profile.

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| `info-proof.tap` | 6485 | `27ba11388620934a720b47fa0cb05a306dea538cb6fcc4fc33f1c52bf8c6c0e7` |
| `info-proof_CODE.bin` | 6405 | `fe3ddfbb73c5b429f0b707368f0dd80de9258ca0a23cc3aa809b8bf8283a7d7a` |

Host validation: 47 tooling tests passed, one host-specific test skipped;
20 installer tests passed, including target assembly/package generation;
the controller-info host contract passed. The current `sdcc_iy` info, seek
and directory-remove TAPs compiled. Seek/RMDIR artifacts only print to the
Spectrum screen, so stdout-based runs supplied no runtime verdict for them.
Sandbox execution also prevented an emulator verdict; the successful info run
used the same binaries outside that isolation. It is not hardware evidence.

Physical 1.1, SFTP, USB/revision C, changed overwrite/commit semantics and the
second controller channel remain unaccepted. The latest reported physical
firmware acceptance is still 1.0 below. No network state-machine or persistence
runtime was changed on the basis of the new documentation.

## Firmware 1.0 in FuseX (2026-10-06)

The firmware author released firmware 1.0 for the cartridge and FuseX, and SDK
0.1.3. FuseX `1.10.0-fusex-0.1` carries ROM build `1.0-35711222`, admitted
after stable `0.9-a08ce27e` in the installer ordering. Operation 15 returns that
string there; the `0.8-f15fefb8` image answers it with carry.

**HW PASS, operator-reported 2026-10-06**: on the cartridge with firmware 1.0,
a multi-file TAP launched directly from an HTTPS resource through
Load Resource URL, using retained DAT/OVL descriptors with rebind and seek.
The firmware LSEEK fix resolves the 0.9 failure. The exact 1.0 build string on
the cartridge was not recorded.

## Direct HTTP launch and local persistence (2026-10-02)

A TAP with separate data and overlay files launched on the cartridge from
a LAN HTTP mount via `%load "boot.zx"`. The server recorded one GET for each
of the launcher, TAP, data and overlay files. The session and local state
screens remained usable after the host stopped serving HTTP. The operator
reported that a saved setting and bookmark survived switching the Spectrum
off and back on. Assets were downloaded again on the next launch.

The firmware build and absence of older local assets were unrecorded. This
run covers direct HTTP launch and retained descriptors in one session.
Use the [direct HTTP(S) recipe](porting.md#direct-https-launch-without-installation)
to validate another application.

## SPXI v2 installer: host gates pass, hardware pending (2026-09-29)

The installer no longer stages through high RAM and an XFS package temporary.
It reserves one SRAM page per started 4 KiB of package, downloads the whole
package into those pages, reads it back to check its CRC, validates the table
and every block header there, and expands each entry block by block straight
into `SPXI.TMP`. It also disarms the programmable trap before its first ROM
call and reports `ERROR P FD` when the allocator is short of pages. This lifts the
former 48,128-byte package and 37,470-byte file limits to 94,208 bytes of
package and 24-bit files, and removes the package write and read-back on flash.

Host evidence: `make -C driver installer-check` runs the real image against the
mock ROM, which now backs all 25 allocator pages and every file the installer
creates with ZX Next memory-model pages. It installs a 32,880-byte package
spread over nine pages and a 70,000-byte entry in three blocks, rejects every
malformed layout and an SRAM page that loses a byte before its first XFS call,
and drives the staging primitives over all 23 pages and the 64K boundary.
Seeded defects in page lookup, block iteration, layout validation, 24-bit
position carry, the CRC check and the trap disarm each fail the gate.

Pending hardware: build `installer-persistence-proof` (twelve-page packages
with a two-block 40,000-byte file) and repeat the base, update and power-cycle
procedure in `toolchain.md`. The unmeasured risk is page availability: v1 never
needed more than three pages, and pages are now reserved only after the
package is open, in case a ROM module allocates one when it opens a network
file. `ERROR P FD` means the allocator refused a page.

## Stable firmware 0.9-a08ce27e acceptance: 2026-09-07

A hardware port run on `0.9-a08ce27e` validated installation, launch, an
update, local state across power cycles, and a direct TCP session with peer
detection. This places the stable build after beta `0.9-9cca51b2` in the
installer's firmware ordering. The platform minimum is `0.9-6fc153a3`.

## Resource mount hotfix acceptance: 2026-09-05

The installer previously reported `P23` when slot 2 was unmounted during
Load Resource URL. Runtime commit `bf771c1` preserves the launcher's mount
until it finishes reading the package. Real hardware confirmed HTTP resource
loading and launch. Emulated-ROM tests exercise source slots 1, 2 and 3,
including paging from slot 3 with slot 2 absent.

## Installer three-page staging acceptance: 2026-09-03

The deterministic `installer-persistence-proof` exercised packages beyond the
two-page staging boundary on the physical cartridge. Version `1.0.0` installed
from TNFS slot 2 and its local slot-0 TAP printed `BASE PASS`. Version `1.0.1`
then replaced it and printed `UPDATE PASS`. After TNFS was stopped and the
Spectrum was fully powered off, the installed TAP printed `UPDATE PASS` again.

This binds allocation, mapping and release of three temporary ROM-managed SRAM
pages to the complete TNFS-to-XFS install and durable update paths. The package
limit is now 48,128 bytes; smaller packages continue reserving only the pages
they need. The accepted artifacts are:

| Resource | Artifact | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| base `1.0.0` | `UPDP.INS` | 3297 | `1361F4CE7BF36E96596AA373E9DF9B0407F92C3BEB7EE4FC6EB355036780FD04` |
| base `1.0.0` | `UPDP.PKG` | 45422 | `F1328F332321EC6CA38660A427A8F18648FB441A2A782F8A603B4F004D415545` |
| update `1.0.1` | `UPDP.INS` | 3297 | `9D35DFF38F0EC2ED9DFB0075F57EBA13FA4B6233EFE360CC21B7549F10BDF626` |
| update `1.0.1` | `UPDP.PKG` | 45418 | `0E0044FA753F895B1DB3088645D89F1819F9BDB229E423609D969D4B632F8C0B` |

## FuseX-only installer `I03` closure: 2026-08-30

A clean install succeeded in FuseX, while an update returned XFS `$03` at
stage `I`. On Windows, the emulator's C runtime `rename()` rejected an existing
destination. The modified FuseX 1.9.1 build used
`MoveFileExA(..., MOVEFILE_REPLACE_EXISTING)`; the update then completed.
The same update-over-existing path also passed on hardware with firmware
`0.9-9cca51b2`.

## Installer update persistence and two-page staging acceptance: 2026-08-30

The deterministic `installer-persistence-proof` installed version `1.0.0`
from TNFS slot 2, printed `BASE PASS` from the installed slot-0 TAP and then
survived a full power-off. Version `1.0.1` replaced that committed install,
printed `UPDATE PASS`, and after TNFS was stopped and the Spectrum was fully
powered off, the local slot-0 TAP printed `UPDATE PASS` again. This proves the
new update bytes reached flash; the benign post-`RENAME` `EIO` did not mask a
RAM-only overwrite.

Both packages exceed the one-page SRAM threshold and therefore exercise the
final two-page `RESERVEPAGE`/`PUSHPAGEA` staging path. The accepted artifacts
are:

| Resource | Artifact | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| base `1.0.0` | `UPDP.INS` | 3296 | `BC71BA1EFFBAC68476988C00C4AB153EDEB05CEAB9E4F64EBF78ED967AE497DE` |
| base `1.0.0` | `UPDP.PKG` | 41414 | `2FEEC2D9D6B53C2A775A612F43AE04221C12152EF012A5081417D3C9B6E142F3` |
| update `1.0.1` | `UPDP.INS` | 3296 | `2FF2F989F97118F4C43DA9124D788F714AE8ECE0BDB56FF77263EF690724F52A` |
| update `1.0.1` | `UPDP.PKG` | 41409 | `C8BE5B08523BE9828F18DC7CCFA5110A240D99191FDF4C43DA72AA79933EE469` |

In both runs `boot.zx` completed the installer and returned to BASIC with
`OK`; the operator loaded `UPDP.tap` directly from slot 0 for the content
verdict. This proof therefore closes staging and persistence, not a new
automatic-launch transition acceptance.

## Installed packages did not reach flash: 2026-08-29

Installing a package over TNFS left nothing behind. On the physical cartridge
the whole install had to be repeated after every power-off, while it survived
a reset intact, and files placed by an older installer survived power cuts.
That pattern is XFS's overlay: the entries were published but still in RAMFS.

`installer_transaction.asm` committed only `INSTALL_REPLACE_PATH`, and even
that was gated on `replace_touched`, which carries the errno of the `UNLINK`
that clears a leftover temp: `$03` `EIO` for a committed leftover, `$02`
`ENOENT` when there is none. A clean install has no leftover, so the gate read
`$02`, the temp was never committed, and `RENAME` published a RAM-only entry.
`spxf_replace_atomic()` commits its temp unconditionally, which is why its
three-boot Q14 proof stayed durable while this path did not; the two are
separate implementations, and only the native one had been proven against a
power cut.

Each entry is now committed after its `RENAME`. `EIO` there means the name is
already backed by flash, which is what an update over an existing install
looks like, so only that byte is treated as benign; any other failure leaves a
published entry a power cut would lose and fails the transaction.

Installation over TNFS and via Load Resource URL over HTTPS survived a full
power-off on the tested cartridge. The installer result covers the files it
publishes. Application-owned state uses the application's own write path.

## Programmable-trap NMI acceptance: 2026-08-29

An incoming connection triggered the Spectranet NMI menu on the physical
cartridge after loading the TAP through virtual tape.

A breakpoint at `$0066` on FuseX 1.9.1 with firmware `0.9-9b043466` caught the
NMI with `SP=$FF36`, `(SP)=$0563` and Page A mapped to the W5100 registers: a
healthy stack, inside the cart's own socket ROM. The ROM's virtual tape arms
the programmable trap at `$0562` with expected return `$0564` and leaves it
armed for the session, and Fuse fires that trap on `PC` alone
(`z80/z80_ops.c`), without checking paging. `HLCALL` pages cart flash over
`$0000-$3FFF`, so the fetch took an NMI whose return address did not match
`$3F0C/$3F0D`, and `$0066` fell through to the menu.

Firmware `0.8-f15fefb8` puts `$0562` inside a `jr c` and never presents an M1
boundary there; `0.9-9b043466` puts a one-byte `ld e,l` there. Nothing a
program does influences it, which is why reverting driver and game commits
changed nothing and why an artifact loaded without `%tapein` never failed.

`spxn_rom_detect()` now writes `$80` rather than `(saved & $08) | $80`, so the
`CTRLREG` write it already performed clears bit 3, the trap enable. Detect
gates every driver entry point. Three bytes smaller.

The firmware and load path gave these results with the same test application.

| Firmware | Launch | NMI |
| --- | --- | --- |
| `0.8-f15fefb8` | `%tapein` | no |
| `0.9-9b043466` | `%tapein` | yes |
| `0.9-9b043466` | no `%tapein` | no |
| `0.9-9b043466` | `%tapein`, with the fix | no |

After the fix, a TNFS-installed TAP completed the incoming connection and
continued running on the physical cartridge.

Note for hardware installer runs: the installer reads its package from mount
**slot 2** (`INSTALL_SOURCE_SLOT`). The generic `tools/dev tnfs` development
default remains slot 3, while the port checklist emits the required explicit
`--slot 2`. Omitting that option for an installer resource fails the fetch
stage with `ERROR P 23`, `TNOTMOUNTED`.

## GitHub Pages HTTPS resource-root acceptance: 2026-08-28

A generated installer resource hosted on GitHub Pages first failed cartridge
`%mount` with `No such file or directory`. GitHub Pages returned HTTP 404
HTML for the directory URL because `index.html` was absent; `boot.zx` and
`index.txt` were already 200. After adding a Pages-only `index.html` (not
listed in `index.txt`), the same HTTPS root returned 200 and the operator
accepted the physical mount.

The canonical URL is that directory root with a trailing slash. A
path-preserving HTTPS typing alias may exist; the hardware PASS used the
canonical GitHub Pages root. Vendor sample dirs on S3 return 200
`application/x-directory`; GitHub Pages HTML 200 is sufficient for this
firmware.

## XFS atomic replace acceptance: 2026-08-28

`atomic-replace-proof.tap` (Q14) selected local XFS slot 0 and used isolated
paths `/q14-ar-tmp`, `/q14-ar-dst` and `/q14-ar-ctl`. Setup committed `OLD` at
the destination plus an `ARMED` control; the temp was absent. After a physical
power-off, the same TAP proved those preconditions and called
`spxf_replace_atomic()`: write and close the temp, `CHMOD` commit once, public
`$3EE4` over the existing destination. It reported `ATOMIC PASS 2/3`,
`TARGET NEW EXACT` and `SOURCE ABSENT`. After a second power-off it reported
`DURABLE PASS 3/3` and `PASS OBSERVED`. Length was bound with `LSEEK_END` plus
one exact-size `READ`.

Firmware `0.9-6fc153a3` returns `EIO` `$03` for `UNLINK` of a missing
`/`-absolute path, not `ENOENT` `$02`; `OPEN` of that same missing path is
`ENOENT`. A flash-backed existing path also rejects `UNLINK` with `EIO`. The
helper therefore treats both `ENOENT` and `EIO` from its initial `UNLINK` as
temp absent, then `OPEN $0302`. This does not make `UNLINK` of committed files
succeed and does not linearize a power cut inside the ROM `RENAME` call. The
compact `esx_freplace` adapter is unchanged.

The accepted TAP was 11,685 bytes with SHA-256
`e8589328e98b801a5e1a08cefe44b85fedf509b4c180aa6a9d2faecfe54f93c8`.

## Installer progress and direct-code launch acceptance: 2026-08-28

An installed resource built from platform commit `c5a3e97` showed progress
and reached the direct-code launch on the physical cartridge. The loader
loaded its binary at `$7000` and entered it directly. This validated the
loader's display and transition into the application.

## Installer leftover-committed replace-temp acceptance: 2026-08-27

The generic SPXI installer recovered a leftover committed `SPXI.TMP` on
the physical cartridge. It ran from TNFS slot 2. A failed `UNLINK` of a
flash-backed replace temporary returns EIO `$03` (installer
stage I). The installer opened the leftover with `O_WRONLY|O_TRUNC`
(`$0202`), skipped a second `CHMOD`, verified size and CRC, and renamed
it over the destination. The install completed; no installer error was
reported.

This closes retry after a previous `CHMOD`-then-failed-`RENAME` (or
fail-closed leftover `UNLINK`) left `SPXI.TMP` on flash. It does not make
`UNLINK` of committed files succeed. A missing or RAM-layer replace
temporary still uses `OPEN $0302` and one `CHMOD`.
`spxf_replace_atomic()` is unchanged.

## XFS existing-destination RENAME acceptance: 2026-08-27

`rename-proof.tap` (Q13) selected local XFS slot 0 and used isolated paths
`/q13-rn-src`, `/q13-rn-dst` and `/q13-rn-ctl`. The first boot created, closed
and committed `OLD` at the destination, a complete `NEW` source and an `ARMED`
control, then reported `SETUP PASS 1/3`. After a physical power-off, the same
TAP proved those preconditions, called public `$3EE4` with the existing
destination, and reported `RENAME PASS 2/3`, `TARGET NEW EXACT` and
`SOURCE ABSENT`. After a second power-off it reported `DURABLE PASS 3/3` and
`PASS OBSERVED`. Length was bound with `LSEEK_END` plus one exact-size `READ`.
The control marker was overwritten in place after the first commit; a second
`CHMOD` is `EIO` `$03`.

This closes overwrite of an existing flash path without truncating `OLD`
before `NEW` is durable. It does not linearize a power cut inside the ROM
`RENAME` call. The accepted TAP was 11,247 bytes with SHA-256
`fdb39b90c06cdfd6f6a9d1e8e8889dbb6a10bc31cc1caf30b8438d03c13cc3fd`.
`spxf_replace_atomic()` is the native wrapper of that sequence. The compact
`esx_freplace` adapter is unchanged.

## Installer split-staging acceptance: 2026-08-26

The generic SPXI installer read, installed and launched a `38,385`-byte package
from TNFS slot 2 on the physical cartridge. The package crossed the `$9400`
(`37,888`-byte) primary staging boundary by `497` bytes. The installed TAP
printed `OK` and `OK FROM PC`; no installer error was reported. That proof
validated installed content, not transient video frames. After package bytes
were observed in visible VRAM with larger consumers, the screen spill path was
removed: split packages now retain their tail in cartridge SRAM `$C3+` and the
SCR is never staging memory.

The accepted package SHA-256 is
`4FCA1A4B9CFD159E7B280213F1F4945282209BDAD36C92BB88475A1AF7C0B152`;
the matching `SPLIT.INS` SHA-256 is
`8AA31F575A6D0CDAA360C085DE41F3A103264CBDF79178F659158F57324DE4DF`.
This closes physical validation of installer packages that require split
staging; packages within the declared RAM bounds no longer need a separate
hardware qualification solely because they exceed `$9400`.

## XFS directory scratch preservation: 2026-08-25

An application's live display state overlapped the adapter's 256-byte directory
scratch. The parent scan in `esx_freplace()` overwrote that state on save.
Commit `e9728da1aa9fb40367eb7b1d7ec1d4a76267cad7` adds a configurable preserve
range covering `esx_freplace()` and `esx_readdir()`. The emulated-ROM gate
rejects the unguarded case. Hardware confirmed display state after save and
exact restoration after a power cycle.

## XFS creation below a committed parent: 2026-08-25

A nested create below a committed `/CFG` returned `$02`. Creating below
`/CFG`, `0:/CFG`, `CFG` and `0:CFG` all returned `$02`. On the same directory,
reissuing `MKDIR /CFG` succeeded and the immediately following nested create
succeeded. This proves the committed directory was visible from flash but
needed a writable RAM parent materialized before accepting a new child.

The generic adapter now clears the ROM diagnostic per operation, positively
scans the parent, reissues `MKDIR` only for an absent child below a non-root
parent, and then performs exactly one write `OPEN`. `O_EXCL` is not used: a
separate hardware probe showed the firmware accepts it on an existing path.
The exact `xfs-adapter-proof.tap` (`8713` bytes, SHA-256
`7aef5496a33391830b67f6fbe23aa7b30ac7cfbc38bb4a7a21b3fcd9a3fccbaa`)
reported `FLASH PARENT OK`, `DIR VERIFY OK`, `FLASH CHILD OK`,
`DIR SCAN EXIST OK`, `PASS` on hardware.

## XFS directory persistence acceptance: 2026-08-21

`commit-proof.tap` selected local XFS slot 0 and completed two independent
commit cases. `CHMOD` with the XFS commit flag accepted a directory created by
`MKDIR`, and that directory remained present after a physical power cycle. In
the second case only the newly created child file was committed; both its
uncommitted parent directory and the verified five-byte child survived the
same cycle. The committed root control also survived, the TAP reported
`CFG DURABLE YES`, and the second run ended with `PASS OBSERVED`.

This closes porting question 9: a product may commit each new directory and
file explicitly, while committing a new child also persists its newly created
parent on the proven platform. The accepted TAP was 9,273 bytes with SHA-256
`9B9231877CB87FB0D092EF426A1249D4CFA16EAD4D56C369F7C89116B5E698DD`.

## Driver 0.7.0 LSEEK acceptance: 2026-08-20

`seek-proof.tap` selected slot 0, wrote `ABCDE`, reopened it, sought to byte 2,
reported `DEHL 0000:0002`, read `C` and ended with `PASS` on the physical
cartridge. This binds both the returned position and the descriptor position
used by the following `READ`. The accepted TAP was 7,824 bytes with SHA-256
`7C60ED770379BFDE826EBA8FF3F26F988CD7CB66298DE25686ADCFCD0B11C705`.

## Driver 0.7.0 RENAME acceptance: 2026-08-20

The physical cartridge on firmware beta `0.9-6fc153a3` selected slot 0,
created and closed a source, renamed it through public `$3EE4`, verified the
source absent and destination present, and ended with `PASS`. The same bounded
operation fails at the ROM call on stable 0.8 because that ROM's module vector
is misbound. The platform therefore requires `0.9-6fc153a3` or later rather
than maintaining a reduced stable-0.8 compatibility mode. The accepted TAP was
7,773 bytes with SHA-256
`9EBC68291590F984F38CA96F8E3D70D7BE1CBF2D223198287167176E23177384`.

## Driver 0.6.0 RMDIR acceptance: 2026-08-20

`vfs-proof.tap` completed identically in FuseX and on the physical cartridge
with stable firmware 0.8. It selected local XFS slot 0, created `/vfs-dir`,
removed it through the public `RMDIR` path, verified that reopening it failed
and ended with `PASS`. The accepted TAP was 7,483 bytes with SHA-256
`60B8FEA511FAD2DBEF4FF15FE0777971A95C9C2A70D271A4F6835016084E4F3F`.

The preceding stable-0.8 `RENAME` probe created, wrote and closed its source
correctly but failed at the ROM call. Inspection of that XFS module found the cause:
public `$3EE4` reaches vector `$205C`, which jumps to `$27B9`, the previous
handler's epilogue; command-15 marshalling begins at unreachable `$27C9`.
Driver 0.7.0 now exposes the public vector under the firmware minimum recorded
above. It does not call a private module address or pretend stable 0.8 works.

## Driver 0.3.0 controller-info acceptance: 2026-08-20

`info-proof.tap` detected the physical cartridge, completed Spectranext
operation 7 with status `1`, and received the controller text
`FS: 7 files, 4094 KB free` / `Wi-Fi Signal: 77%`; the final result was
`PASS`. The accepted TAP was 6,157 bytes with SHA-256
`3BC513118CA797E3803CB6A15808F9B970F63F50FAF93106F0972589F797BA9B`.

FuseX accepted the same operation but left the caller-owned text buffer empty,
so the proof correctly ended with `FAIL EMPTY INFO`. Controller identity is
therefore hardware-proven while the empty FuseX result is an emulator
limitation, not a permitted successful result of `spxinfo_read()`.

## Driver 0.2.0 mount acceptance: 2026-08-20

`mount-proof.tap` completed identically in FuseX and on the physical cartridge
with stable firmware 0.8. The proof mounted the canonical HTTPS tree in slot 3,
selected it, opened/read/closed a remote file, switched to the pre-existing XFS
in slot 0, opened/read/closed its root directory, unmounted slot 3 and restored
slot 0. Every phase reported `OK` and the final result was `PASS`.

The accepted TAP was 9,109 bytes with SHA-256
`788436F5179D572C0E32D3C6DEC3C7DEBB20EC98138146311C8846F1122E62A4`.
This closes the `spxmount_mount()` / `spxmount_unmount()` ABI, its dedicated
IX-descriptor ROM bridge, HTTPS/XFS coexistence and slot restoration as
hardware-proven. The proof did not alter or unmount slot 0.

## Hardware evidence: 2026-08-18

The TNFS proof used `tnfsd` v24.0522.1 on Windows over UDP 16384.

| Step | Result |
| --- | --- |
| Mount and select `tnfs://<host-ip>/` | Mounted |
| `%tapein "app.tap"` + `LOAD ""` | Loaded and ran; printed `OK FROM PC` |
| Save from Spectrum to the mount | A 43-byte BASIC file reached the host |

This proved bidirectional Wi-Fi delivery with no cable and no cart removal.
TNFS replaced HTTP as the normal hardware transport; HTTP remains the
read-only fallback.

Also proven on hardware:

- Resource Index and the official `https://spectranext.net/demo/hn`.
- Manual HTTP mount, `%cat`, TAP load, and execution when the host firewall
  admitted TCP 8000.
- `%save` on XFS slot 0.
- Power-on mounting through committed `boot.zx`, saved with `LINE 20` and
  local-XFS autoboot enabled in the launcher's Filesystem Mounts.

The original boot failure was not Wi-Fi timing or ROMFS shadowing. Wi-Fi was
already connected; the BASIC file lacked an autostart `LINE`. Confirmed traps:

- `%save` and `%chmod` write to the current slot. With slot 3 selected, the
  file lands on TNFS and XFS commit flags are meaningless to that server.
- Committing an existing flash path again returns `I/O Error`; overwrite it
  in place on the tested firmware. See [the overlay rules](storage.md) for later builds.
- `%fsconfig` is absent. Filesystem Mounts belongs to the launcher, not Magic.
- `%browser` needs slot 0; `%fs` selects but does not mount.
- TAP uses `%tapein` + `LOAD ""`; `%aload` requires `CODE` and an address.
- Text streams use `%open`, not `%fopen`.

## Driver proof evidence: 2026-08-18

The standalone TAP ran on the real cartridge over TNFS from a macOS arm64 host.

Hardware-proven network paths:

- detect returns Spectranext (`1`);
- dotted-address resolution produces big-endian IPv4;
- outbound `SOCKET` / `CONNECT` / `SEND` / `CLOSE` works;
- rejected destination ports 22 and 443 never reach the ROM;
- a refused outbound connect rolls back to `CLOSED` without leaking its fd;
- `SOCKET` / `BIND` / `LISTEN` succeeds and a host completes a real inbound
  TCP handshake;
- listener `POLLFD` reports `POLLCON`;
- `ACCEPT` returns a distinct fd, then `POLLIN` / `RECV` / `SEND` completes a
  host-verified `Q`→`R` exchange.

Inbound TCP is **hardware-proven usable**. Three earlier Mac-hosted runs had
produced a contradictory non-return result:

1. `POLLFD` reported `POLLCON`, then ROM `ACCEPT` remained blocked.
2. Treating the listener fd as the connection produced no `POLLIN` while the
   peer stayed open for 60 seconds; data became visible only around peer close,
   and the return path was not a usable session.
3. Entering ROM `ACCEPT` immediately after `LISTEN`, before the peer connected,
   still remained blocked after the host completed the handshake and held it
   for 60 seconds.

The original Spectranet source shows why this distinction matters: `F_pollfd`
only reads `Sn_IR`, while `F_accept` spins until `Sn_SR` becomes `$17`
(ESTABLISHED) or `$1C` (CLOSE_WAIT). Spectranext emulates those W5100 registers
in RP2350 firmware. The register proof below refuted the original hypothesis
that the external LISTEN-to-ESTABLISHED transition was missing.

The controlled Windows proofs below established both that ROM `ACCEPT` returns
and that its returned fd supports POLL/RECV/SEND. `spxn_accept` therefore uses
the ROM path in normal builds.

Hardware-proven VFS paths:

- the working `OPEN` encoding is the 16-bit flag word in `DE`;
- `WRITE` wrote 24 bytes, `VCLOSE` released the file handle, and `STAT`
  reported size 24 plus a nonzero modification time.

## Inbound register proof: 2026-08-18

The diagnostic was repeated from a Windows host. Phase A
reported 11 PASS and no FAIL, phase B completed the inbound handshake, and the
Spectrum wrote the 42-byte PRE/LIVE dump through TNFS. The listener was socket
bank 1, mapped by fd page `$15` in both snapshots:

| Snapshot | S1 `MR` | S1 `IR` | S1 `SR` | fd map |
| --- | --- | --- | --- | --- |
| PRE | `$21` | `$00` | `$14` (LISTEN) | `14 20 15 80 80` |
| LIVE | `$21` | `$01` (CON) | `$17` (ESTABLISHED) | `14 20 15 80 80` |

This rules out a missing state transition, a stuck SYN_RECV state, and an
invisible child socket in this run. The emulated register is correct when read
outside `F_accept`. This safe proof deliberately did not invoke ROM `ACCEPT`;
the controlled proofs below supplied the ACCEPT and data-path observations.

## Completed single `ACCEPT` decision

Do not repeat the register proof or `accept-proof.tap`. The controlled Windows
run completed the planned return/non-return decision.

Three earlier Windows attempts were invalid and do not count as `ACCEPT`
evidence. The first scanned for a bank already in LISTEN before the peer could
connect. The next two duplicated SOCKET/BIND/LISTEN and gated entry on the
unvalidated byte at `$3F14+fd`; both stopped red before proving an `ACCEPT`
call. Collector connection proved only the outbound announcement.

The replacement diagnostic reused production `spxn_listen()`, captured exact
public fd `$16`, selected the unique hardware bank `$15`, and persisted PRE
`IR=$00 SR=$14`. Connect-back succeeded on the first attempt. The observed
border sequence was blue, briefly green, then red. Static artifact gates prove
green is reachable only after LIVE `IR.CON/SR=$17` and return from the sole
HLCALL `ACCEPT`; therefore `ACCEPT` returned. The collector kept the peer alive
for the full 60 seconds.

Red came afterward: the second VFS save failed to replace the PRE trace, which
remained `ACPT 04 16 15 FF 00 14 ... 04`. Carry and returned A are therefore
unknown. The old assumption that public fd must be `0..4` is also refuted;
`$3F14+fd` was never a valid identity operation for fd `$16`.

Outcome of that discriminator: the general “ROM ACCEPT never returns”
hypothesis was false. It justified exactly one bounded backend validation,
reported next; no further timing variants were needed.

The bounded validation passed on clean hardware. One invalid attempt was
discarded because two old diagnostic collectors still held earlier connections
to the cart. After those exact processes were stopped and the Spectrum/cart
was power-cycled, the run produced blue→yellow→green. The collector recorded:

- connect-back succeeded on the first attempt
- host sent `Q` and received `R` one second later;
- return trace: listener fd `$16` → accepted fd `$17`, result zero;
- data trace: `POLLIN=$04`, `RECV` count 1 byte `Q`, `SEND` count 1;
- raw traces `41435044011617000000000000000001` and
  `41435044041617000004015101010004`.

This closes the inbound blocker. Normal `spxn_accept()` now invokes ROM
`ACCEPT`, stores the returned fd, and enters connected state; POLL/RECV/SEND
then use that fd. The proof-only accessors remain absent from normal builds.

Host preflight passed on Windows 2026-08-18: 40 Python tests, driver, storage,
both ACCEPT host gates, normal TAP, and both static artifact checkers are
green. After removing unreachable legacy phases and adding the controller
status primitive, the normal TAP is 11,305 bytes; `accept-proof.tap` is 6,520
bytes and `accept-data-proof.tap` is 6,464 bytes.

The normal TAP's current scope is phase A plus the PRE/LIVE register dump in
phase B. Its former VFS/relisten/final-report functions had been unreachable
since the register proof was made terminal and were removed on 2026-08-18.
The earlier VFS hardware result above remains valid historical evidence; VFS
also retains its independent host suite.

## XFS LSEEK binding, overlay-load cost and firmware A/B: 2026-08-19

An older compatibility seek reopened the overlay atlas and discarded its
prefix in 160-byte reads. Alternating between two overlays produced 113
discard reads per key and about 125 ROM VFS calls in total.

Static evidence closes the previously open ROM ABI question. The canonical
ROM defines `LSEEK $3ECF` as `A=fd`, `C=SEEK_SET/CUR/END`, signed `DEHL`
offset. The stock ROM image's XFS page `$0C` vectors its file-operation slot
`$2037` to `$24F1`; disassembly shows it forwarding the fd, whence and four
offset bytes as controller command `$10`, then returning the new position in
`DEHL`. The local XFS task/emulator source dispatches `XFS_CMD_LSEEK`, and its
filesystem engine implements all three origins through `fs_lseek()`.

The official adapter now issues one `IXCALL` to `LSEEK` and keeps the handle
open. The native `spxf` API exposes the same 32-bit operation.

A separate A/B hardware run tied repeated controller resets during file
access and network traffic to `0.9-0881254b`. The vendor confirmed a firmware
memory leak and supplied `0.9-6fc153a3`. The corrected build completed the
same workload and passed the public `RENAME` check.

## TLS 1.2 client binding: 2026-08-20

The optional `spxtls_connect()` path passed on the physical cartridge with
stable firmware `0.8-c66d0eaf`. The proof resolved `example.org`, connected to
port 443, sent a plaintext HTTP/1.0 request through the controller offload and
received a decrypted `HTTP/` prefix before printing `PASS`. This binds DNS,
SNI, TLS 1.2, certificate validation, SEND/POLL/RECV and close as one live path.

FuseX is not an acceptance oracle for this path. Its controller-side
`GETHOSTBYNAME` implementation resolves the address but does not add the
hostname to the reverse cache consulted by the emulated TLS socket. The socket
therefore omits SNI and SNI-dependent servers reject the handshake. The first
proof endpoint, `example.com`, was also unavailable through the host DNS during
this run; `example.org` was selected only after independently confirming DNS,
TCP 443, TLS 1.2 and an `HTTP/` response from the development host.

## Controller engine binding: 2026-08-20

The optional zero-copy `spxengine_call()` path passed in FuseX and on the
physical cartridge with stable firmware `0.8-c66d0eaf`. The proof created a
JSON input file on local XFS, invoked `$3EF0` operation 6 with
`jsonpath $.answer`, read the controller-generated binary output and required
the scalar value `42` before printing `PASS`. This binds the three mailbox
pointers and capacities, explicit input mount, RAM-XFS output, JSONPath engine
and documented length-prefixed result format as one live path.

The public wrapper remains engine-neutral: callers supply the argv-shaped
operation string, so JSONPath and future controller engines do not add a Z80
parser, result tree or resident 256-byte concatenation buffer. Raw controller
errors remain available through `spxn_rom_error()` and are translated into the
disjoint public `SPXENGINE_*` range.

## Final cartridge binding proof: 2026-08-23

The normal proof passed on the physical cartridge from a Windows host. The exact 12,016-byte TAP had SHA-256
`ACCEC05CCC9C1C67903972F4F6867DF24C01325E00B80CDDBABAD58EE8314B7A`.
Its screen output remained legible from `INFO ctrlreg probe 0080 detect 1`
through `DONE`; the host collector recorded 11 PASS, no FAIL, and the terminal
register proof again observed listener S1 transition from `SR=$14` to `$17`
with `IR.CON` set. The Spectrum also saved the 42-byte PRE/LIVE dump through
TNFS.

This run closed a visible corruption found during the final check. The network
operations were correct, but the old detector restored or retained the wrong
`CTRLREG` state after probing, leaving the cartridge mapped while `printf`
read the Spectrum ROM font. The current official SDK's
`spectranext_detect fix` preserves only control bit 3 during the probe and, on
the inverted Spectranext match, leaves the final bit-7 write in place instead
of restoring the original byte. The shared ROM bridge now follows that fixed
sequence while still restoring the saved byte on non-Spectranext paths. A
linked-artifact gate binds the mask, final write and no-restore return.

Windows launch and repeatability defects found during the same closeout are
also fixed: `dev.cmd` propagates child failures, Make receives the running
Python interpreter explicitly, FuseX is pinned to 100% speed, and the proof
collector clears the TNFS read-only attribute before removing an earlier dump.
Final host gates passed with 68 Python/C tests (one skipped), both Z80 surface
links, 15 installer tests, and the normal, ACCEPT and accepted-data TAP
artifact checks. The latter two TAPs are 7,183 and 7,054 bytes respectively.

## SPXI large-package staging: 2026-08-26

`ERROR P 60` on the physical cartridge is the ROM page allocator refusing the
installer's first `RESERVEPAGE`, not a VFS or package fault. Stage `P` covers
reservation, fetch and SPXI validation; every failure the installer generates in
that stage reports `$FE`, and every ROM VFS error is below `$24`, so `$60` can
only come from the one call in stage `P` that is neither. The controlled
comparison agrees: `42090d4` ran the identical fetch path with no
`RESERVEPAGE` and reached `PREPARING`; `d1d4459` added only `sram_reserve` and
failed before the first VFS call.

The defect is the ABI. `RESERVEPAGE` consumes `A`: the allocator writes the
caller's byte into its table as the owner of the slot it returns, and a zero
byte in that table means "free" (`sources.md`, disassembled from the shipped
firmware; all three ROM call sites set a non-zero tag first). `d1d4459` called
it with `xor a`. The second, related defect is that `PUSHPAGEA`/`POPPAGEA` keep
the displaced page on the Z80 stack, so the pair must be reached by `CALL` from
one frame; the runtime jumped into `PUSHPAGEA` with its own saved interrupt
state on top of the stack.

`42090d4`'s earlier `Nonsense in BASIC` has the same root: fixed pages
`$C3/$C4` are not proof of ownership, and writing 7 KiB over pages the ROM had
handed to a live module corrupted the cartridge.

The generic repair reserves exactly the pages a package needs under a non-zero
owner tag, keeps them in a per-page table so they need not be contiguous, maps
one at a time between a matched `PUSHPAGEA`/`POPPAGEA` pair, and releases every
page on success and on failure. The staging geometry, the 44,032-byte capacity,
the SPXI format, the two TNFS→XFS phases and the untouched 6912-byte SCR are
unchanged.

The host gate now models the causal surface instead of stubbing it: the mock
implements the real allocator including the zero-tag trap, the stack-based page
helpers, per-page storage for the two mapped pages, a reservation check on every
map, and a two-phase watchdog. It runs the shipped 41,148-byte package, which
crosses one cartridge page boundary, and verifies the restored prefix, the
cached temp byte stream, the 6912-byte SCR outside the status panel and page
release on both the success and failure paths. Restoring either defect fails the
gate. `make -C driver installer-check` passes.

## XFS open-update acceptance: 2026-09-19

The disposable `open-update-proof` TAP verified the following behavior on the physical cartridge.

- `ROM_OPEN` `DE=$0002` opens an existing file write-only without truncating.
- `LSEEK_END` reports the real size and a 2-byte append preserves the prefix
  and the exact size on reopen.
- The same holds for a flash-backed file; `RE-COMMIT` on it returns `EIO`
  (`-1`), which is expected and adds no durability.
- A missing path stays absent: `$0002` never creates.
- A >160-byte (300 B) block copy through reopen/seek with one live handle at a
  time reproduces content and size exactly.
- Opening another file invalidates the predecessor adapter handle; the stale
  ROM descriptor is rejected or observably remapped to the replacement.

The probe was disposable and is not kept. The promoted surface is
`esx_fopen_update()` plus `esx_fseek_end()` in `adapters/xfs_compat.asm`;
`make adapter-check` binds `A=2`, `DE=$0002`, `BC=0` and the shared `xfs_open`
path for the update open, and the `SEEK_END` geometry with the size left in
the bridge registers for the seek. The same physical proof covered
`LSEEK_END`, so both primitives come from tested ROM behavior.
The compatibility seam also exposes `esx_frename(old)` with the destination
in `esx_buf`, reusing the already accepted ROM RENAME promotion path.

Hardware verification is closed by the 2026-08-30 installer update and
two-page staging acceptance above.
