# Session status

Last hardware session: 2026-08-18. +2/+3, Wi-Fi up, launcher OK.

## Hardware evidence: 2026-08-18

The original TNFS proof used `tnfsd` v24.0522.1 win-x64 on a Windows host
at `192.168.0.211`, serving the repository's `serve/` directory over UDP
16384. These addresses identify that historical session; they are not setup
instructions.

| Step | Result |
| --- | --- |
| Mount and select `tnfs://192.168.0.211/` | Mounted |
| `%tapein "app.tap"` + `LOAD ""` | Loaded and ran; printed `OK FROM PC` |
| Save from Spectrum to the mount | `desde-spectrum.zx`, 43 bytes, reached the host |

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
  in place without a second commit.
- `%fsconfig` is absent. Filesystem Mounts belongs to the launcher, not Magic.
- `%browser` needs slot 0; `%fs` selects but does not mount.
- TAP uses `%tapein` + `LOAD ""`; `%aload` requires `CODE` and an address.
- Text streams use `%open`, not `%fopen`.

## Driver proof evidence: 2026-08-18

The standalone TAP ran on the real cart, loaded over TNFS from a macOS arm64
host at `192.168.0.166`. The address records that session only; current tools
discover and compile the active host address automatically.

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

## Portable workspace check: 2026-08-18

The repository workflow is now platform-neutral and owns platform discovery in
`tools/dev.py`. It no longer embeds Windows paths or workstation addresses in
operational instructions.

Observed on the current macOS arm64 checkout:

- `tools/dev doctor` finds Python 3.9.6, `make`, `gcc`, z88dk, the
  LAN IPv4, and FuseX.
- `bootstrap-tnfs` installed the official native v24.0522.1 daemon under the
  ignored `tools/tnfsd/` directory.
- The TNFS probe mounted, listed, wrote, verified, deleted, and unmounted
  against that daemon.
- Network and storage host suites pass.
- `build` produces the proof TAP with the selected collector address encoded
  as four build defines; changing hosts requires no source or documentation edit.
- `spx` is absent. It is optional and only needed for the FuseX SDK channel,
  not for TNFS delivery or the binding hardware proof.

## Inbound register proof: 2026-08-18

The diagnostic was repeated from the Windows host at `192.168.0.211`. Phase A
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

- announcement from `192.168.0.101`, connect-back first attempt;
- host sent `Q` and received `R` one second later;
- return trace: listener fd `$16` → accepted fd `$17`, result zero;
- data trace: `POLLIN=$04`, `RECV` count 1 byte `Q`, `SEND` count 1;
- raw traces `41435044011617000000000000000001` and
  `41435044041617000004015101010004`.

This closes the inbound blocker. Normal `spxn_accept()` now invokes ROM
`ACCEPT`, stores the returned fd, and enters connected state; POLL/RECV/SEND
then use that fd. The proof-only accessors remain absent from normal builds.
No product tree has changed.

Host preflight passed on Windows 2026-08-18: 40 Python tests, driver, storage,
both ACCEPT host gates, normal TAP, and both static artifact checkers are
green. After removing unreachable legacy phases and adding the controller
status primitive, the normal TAP is 11,305 bytes; `accept-proof.tap` is 6,520
bytes and `accept-data-proof.tap` is 6,464 bytes.
`doctor` finds Python 3.11, GCC, z88dk, TNFS, FuseX, and LAN `192.168.0.211`.

The normal TAP's current scope is phase A plus the PRE/LIVE register dump in
phase B. Its former VFS/relisten/final-report functions had been unreachable
since the register proof was made terminal and were removed on 2026-08-18.
The earlier VFS hardware result above remains valid historical evidence; VFS
also retains its independent host suite.

## NetChessZX prototype integration: 2026-08-19

The isolated worktree `C:\dev\NetChessZX-worktrees\spectranext` now consumes
the Spectranext platform package without changing chess rules, session
semantics or wire protocols. The work is committed and synchronized on
`codex/spectranext-prototype`; `C:\dev\NetChessZX` and `main` are untouched.

- MQTT against the Windows Qt client, DIRECT host/guest, and ABOUT overlay
  load/restore have passed in FuseX.
- The reusable `spxtime` service performs SNTP over UDP/123 before the session
  owns its TCP socket. It returns UTC display fields and a UTC FAT stamp; the
  product's optional `/tz` setting affects display only. Host tests bind the
  UDP register contract, NTP epoch conversion, calendar limits and rollover.
- `spxn_stream.c` owns all-or-error TCP completion. MQTT and DIRECT both use
  its bounded retry contract; a zero-byte ROM send is backpressure, not a
  disconnect.
- The driver-owned XFS compatibility adapter implements create, write, unlink,
  mkdir, commit and bounded directory iteration, pins slot 0, converts the
  ROM's NUL filename into the existing compact dirent seam, owns one live
  compatibility handle and performs absolute seek through the native ROM
  `LSEEK` entry without closing or reopening the file.
  Its mount-point helper preserves the path pointer in HL; the linked adapter
  gate binds that invariant so OPENDIR cannot regress to an invalid path.
- The product-neutral VFS now exposes `spxf_select_slot()`, separates handle
  kinds by `(handle, namespace)`, shares the transient ROM error byte across
  TCP/UDP/VFS, and has non-overlapping error ranges. ROM `STAT` is excluded
  from the default target surface: its capacity-free variable output remains
  behind `SPXF_ENABLE_STAT` until one bounded target canary proves the
  caller-owned 278-byte scratch contract.
- SNTP emits a canonical 48-byte VN4 request and caps receive to the ROM's
  2047-byte datagram limit. Target gates compile/link UDP, time and stream code
  with the real z88dk ABI; the proof TAP itself uses `spxn_send_all()`.
- Product configuration uses one versioned 16-byte format. Spectranext stores
  `/CFG/SHATRANJ.CFG`; esxDOS/Next builds use `/SYS/CONFIG/SHATRANJ.CFG`.
- Spectranext driver gates and NetChessZX host/module/ABI/size gates pass. The
  current audited artifacts are TAP 36,105 bytes, OVL 23,181 bytes and DAT
  2,670 bytes. TIME is 1,884/2,048, CONFIG 1,755/2,048, SAVELOAD is
  1,241/2,048, and the resident SP gap is 671 bytes (hard floor 512). Relative
  `SPXN_DIR` consumption is normalized before build-directory changes.
- The compatibility adapter rejects reads without a live read-mode file and
  writes without a live write-mode file. Its artifact gate binds both guards.
  Proof-only ROM dump/probe code is excluded from consumer links and remains
  present in proof TAPs.
- A failed first SAVE write/close removes the uncommitted RAM-layer path. A
  retry therefore cannot mistake that ghost for an existing persistent save
  and skip its one-time commit.

## XFS LSEEK binding, overlay-load cost and firmware A/B: 2026-08-19

The slow NetChessZX setup menu was not key scanning or frame timing. Every
useful key alternates the SETUP overlay at atlas offset 10,242 and MENU_CONFIG
at offset 7,558. The old compatibility seek closed and reopened the atlas,
then discarded its prefix in 160-byte reads. That cost 65 + 48 = 113 discard
reads per key, roughly 125 VFS jump-table calls including open, close and the
two real overlay reads. FuseX and physical hardware both showed the resulting
delay; only hardware additionally rebooted the controller.

Static evidence closes the previously open ROM ABI question. The canonical
ROM defines `LSEEK $3ECF` as `A=fd`, `C=SEEK_SET/CUR/END`, signed `DEHL`
offset. The stock ROM image's XFS page `$0C` vectors its file-operation slot
`$2037` to `$24F1`; disassembly shows it forwarding the fd, whence and four
offset bytes as controller command `$10`, then returning the new position in
`DEHL`. The local XFS task/emulator source dispatches `XFS_CMD_LSEEK`, and its
filesystem engine implements all three origins through `fs_lseek()`.

The official adapter now issues one `IXCALL` to `LSEEK` and keeps the handle
open. The native `spxf` API exposes the same 32-bit operation. This removes the
demonstrated VFS storm without changing NetChessZX UI, rules, protocol or atlas
format. A physical-cart run completed the packaged install, loaded the game,
made the setup menu materially smoother and connected DIRECT to the Qt host.
This closes the observed overlay-load latency. No ROM was changed.

Longer play then isolated a controller-firmware regression. Build
`0.9-0881254b` repeatedly displayed `SYSTEM FAILURE` and reset the Spectrum
after roughly 5--7 plies, with both DIRECT and MQTT, either colour and different
moves. Long idle PING sessions remained stable. The same physical cartridge,
Spectrum and exact TAP/OVL/DAT completed 12 MQTT plies and continued exchanging
PING traffic after downgrading only the firmware to the published stable build
`0.8-c66d0eaf`. The A/B result makes the firmware version the causal variable;
the repeated legal `OPEN`/`LSEEK`/`READ`/`VCLOSE` overlay path is the exposure,
but the exact failed resource or task inside closed firmware 0.9 is not known.
The application and reusable driver require no workaround to operate on the
stable firmware; a corrected 0.9 remains an upstream firmware concern.

## Packaged install hardware run: 2026-08-19

The short `SJUPD.ZX` bootstrap loaded one compressed `SJPK.BIN` package from
TNFS, staged it in XFS RAM, then verified and stored TAP, OVL and DAT from that
local cache. The screen reached `READY`; the TNFS server log showed one
sequential package transfer followed by `CLOSE`, with no network request during
the XFS install phase. `CONTINUE` then launched the installed game used in the
physical run above.

That run also found one bootstrap-only defect after successful installation:
the BASIC `USR` test stopped at line 40 because the machine-code return was put
in HL, while ZX BASIC reads `USR` from BC. The bootstrap now returns zero in BC
on success. The corrected binary has target-link and codec/CRC evidence, but
its automatic post-`READY` launch has not yet been repeated on hardware.

An earlier FuseX artifact closed the combined CLOCK, `/tz`, SAVE, LOAD and
configuration-persistence smoke. The first post-hardening run then exposed an
OPENDIR regression: save creation succeeded, but the browser remained FREE
because slot selection clobbered the directory path in HL. The helper now
preserves HL and the adapter artifact gate checks it. Repeat FuseX validation
then showed the new save in the list and loaded it successfully. The later
audit hardening above has host, target-link, ABI and size evidence; its final
rebuilt triple passed the requested FuseX smoke on 2026-08-19. Also still
open: physical-cart validation and one real power-cycle proving that newly
created `/CFG` and save paths remain durable. FuseX restart is not that flash
proof.

## XFS mount-point binding: 2026-08-19

`DAT?` on the NetChessZX prototype was an unbound **mount point**, not a
missing file and not a driver defect. Evidence, all from the local stock
FuseX ROM (`roms/spectranet.rom`, 131,072 bytes) and a live FuseX memory
read:

- The VFS jump table for path calls (`OPENDIR`, `OPEN`, `UNLINK`, …) is
  `CALL $0BD6`. That dispatcher resolves the slot (`$0D13`: optional
  `n:` prefix, else the current slot `$3F6F`), then reads
  `($3F97 + slot)`. Zero means unmounted and it returns carry with
  `A = $23` at `$0BEB`. `$23` is index 35 of the ROM error strings,
  `Filesystem not mounted`.
- `SETMOUNTPOINT $3EE7` is `$0CB6`: `cp 4 / ccf / ret c / ld ($3F6F),a`.
  It only range-checks and stores; it cannot fail for slot 0 and it
  mounts nothing.
- Boot automount reads flash page `$1F` offset 0 (`$2D1C`, config module
  `$FE` function 3). The stock config holds exactly one entry, sub-key
  `00` = `xfs://ram/`, so **only slot 0 is mounted at boot**.
- Live FuseX memory after boot confirms it: `$3F97 = $0C` (slot 0, XFS
  driver page `$0C`), `$3F98..$3F9A = 00`, `$3F6F = 00`.
- The Launcher's Resource Index (`$B420`, and `$D1E7`) does
  `ld a,2 / MOUNT / ld a,2 / SETMOUNTPOINT`. After it, the current slot
  is 2, which nothing mounted — the exact `AOPEN 0x23` seen earlier.

Fix: `driver/adapters/netchesszx_xfs.asm` pins slot 0 with
`SETMOUNTPOINT` before `OPEN` / `UNLINK` / `OPENDIR`. The ROM cannot
fail that call, so its carry is not tested. No ROM change was needed and
none was made.

Verified in FuseX on 2026-08-19: Launcher → `48 BASIC` → tape → `LOAD ""`
brings SHATRANJ 1.1 up with the board and piece sprites drawn from
`SHATRANJ.DAT` on XFS slot 0, and no `DAT?`. Artifacts: TAP 36,100 bytes,
OVL 21,381 bytes, DAT 2,670 bytes; `SP_GAP` 676 bytes (hard floor 512,
warning 768). Those sizes are the historical mount-point discriminator, not
the final prototype. The later integration record above supersedes its build
and validation state.

## Reproducing the binding proof

On whichever host will build, serve, and collect:

```
tools/dev doctor
tools/dev build
tools/dev deploy driver/build/proof.tap
tools/dev tnfs
```

In a second terminal:

```
tools/dev proof
```

Allow TCP 2000-2001 and UDP 16384 when the tool prints firewall guidance. On
the Spectrum, mount the TNFS URL printed by the host, then:

```
%tapein "app.tap"
LOAD ""
```

The collector delays its inbound connection long enough for a clean `PRE` and
holds it open while the TAP captures `LIVE` without printing. Before touching
the known-blocking inbound close path, the TAP writes both snapshots as the
42-byte `serve/spxn-regdump.bin` file through TNFS and stops. The collector
decodes that file and exits non-zero unless the same listener bank changes from
`SR=$14` to `SR=$17` with `IR.CON` set. FuseX cannot replace this run: its cart
boot consumes the keyboard, while snapshots have no cart attached. Host tests
cover the driver rules; real hardware binds the emulated register behaviour.
