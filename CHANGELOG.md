# Changelog

## [Unreleased]

### Added

- `spxinfo_version()` reads the firmware build version through SPECTRANEXT
  operation 15 (firmware 1.0, SDK 0.1.3), such as `1.0-35711222`, and returns
  `SPXN_ENOTSUP` on older firmware, which answers with carry. The controller-info
  proof prints it. (`driver/spxinfo.c`)
- Firmware `1.0-35711222` is admitted after `0.9-a08ce27e` in the installer's
  firmware ordering. (`tools/build_installer.py`)
- Status records direct HTTPS launch on cartridge firmware 1.0, where the
  firmware fixes LSEEK on retained HTTPS descriptors.
- Optional size gates for the compact `esx_*` adapter: `SPXN_XFS_NO_REPLACE`,
  `SPXN_XFS_NO_DIR`, `SPXN_XFS_NO_UPDATE`, `SPXN_XFS_NO_COMMIT` and
  `SPXN_XFS_NO_CREATE` leave unused calls out of each copy a consumer links
  (up to 623 of 1114 bytes). With none defined the adapter bytes are
  unchanged; `adapter-check` also links and checks the smallest surface.
  (`driver/adapters/xfs_compat.asm`, `docs/storage.md`)
- `tools/dev direct [installer.json] [--output DIR] [--preview PNG]` stages the
  direct HTTP(S) launch resource from the installer manifest: the compact
  remote `boot.zx`, the launch TAP with its CODE block byte-identical and the
  installer loading screen appended as SCREEN$ behind a rewritten
  `CLEAR/BORDER 0/LOAD CODE/LOAD SCREEN$/PAUSE 100/USR` loader, the declared
  OVL/DAT files, `index.txt`, `package.json` and host-root extras, then
  verifies the staged bytes. Only the canonical z88dk loader is rewritten;
  other loaders and `direct-code` launches fail closed. (`tools/direct_resource.py`)
- A reusable direct HTTP(S) launch recipe covers retained assets, local durable
  state, loader packaging, handle limits and real-cartridge validation. It
  corrects the former requirement to install every overlay-heavy product and
  records the bounded HTTP/server-off and power-cycle consumer observations.
- Optional `SPXN_XFS_KEEP_HANDLES` lets the compact storage adapter retain
  caller-owned read-only VFS descriptors across local configuration operations,
  borrow them for its existing READ/SEEK calls, and release them explicitly.
  Idempotent active cleanup also retries descriptors hidden by a failed open.
  The option adds no BSS and keeps ordinary path operations on slot 0.

- A standalone `icmp-proof.tap` checks the emulated socket mode before sending
  one experimental ICMP echo, validates framed replies, and closes its owned
  socket. Unconfirmed mode sends nothing; timeouts do not claim lack of support.
  Physical evidence records mode `03`, status `13`, protocol `00`: allocation
  and closure work, but this sequence does not confirm ICMP mode or send an echo.
- A standalone `raw-proof.tap` diagnoses experimental RAW socket allocation
  after a UDP open/close control, reports ROM errors, and
  closes only descriptors it owns. Opening RAW does not certify ICMP support;
  the probe sends no packets and changes no firmware or stored configuration.
- Optional `spxn_accept_single()` consumes a connected listener without
  opening a replacement listener. Driver API 0.10.0; ordinary accept behavior
  remains available. Connected polls suppress the persistent CON notification
  so single-client consumers can idle normally.
- `tools/dev port local-test` validates an integrated consumer target from its
  integration branch without requiring a new branch, worktree, commit or push.
  It reuses the full declared gate set and generic installer, records source
  and artifact fingerprints, and rejects changed inputs during validation.
  Local reports include pending hardware cases but cannot authorize a port
  handoff. Existing isolated port and publication requirements are unchanged.
- `esx_fopen_update()` opens an existing file for writing without creating or
  truncating it, so a consumer can amend stored data in place. It keeps the
  adapter's single-handle rule and still has no `O_RDWR` mode.
- `esx_fseek_end()` seeks the active handle to end-of-file and leaves the
  resulting position, the file size, in the bridge registers. With
  `esx_fopen_update()` it appends without truncating and lets a reader
  validate an exact length without probing past EOF.
- `esx_frename()` exposes the ROM rename transaction used by
  `spxf_replace_atomic`, closing any live compatibility handle before
  promoting a committed temporary.

### Changed

- `tools/dev bootstrap-fusex` pins FuseX `1.10.0-fusex-0.1` with firmware
  1.0. Its ROM has no SN Index module, so the profile keeps such a ROM
  unpatched instead of failing; older FuseX builds remain usable via `--exe`.
- TCP connection ownership is derived from the existing state, removing a
  redundant flag and its updates without changing socket calls or errors.
- The Z80 interface gate tracks API 0.10.0 and links both accept modes.
- **Breaking for installer builds:** the SPXI installer package format is now
  version 2. The runtime stages the downloaded package only in cartridge SRAM
  pages reserved from the ROM allocator, validates the CRC, table and every
  block header there, and expands each entry block by block directly into the
  replace temporary. No package copy is written to XFS any more. Packages up
  to 94,208 bytes (23 SRAM pages) and files with 24-bit sizes install; SPXI v1
  stopped at 48,128 bytes of package and 37,470 bytes per expanded file.
  Published resources keep working because each carries its own installer;
  rebuild a resource to adopt v2. A package now needs one free SRAM page per
  started 4 KiB (v1 needed at most three).
- The installer computes its CRC-16 from a lookup table built at start and
  verifies files in 1 KiB reads, and its bar advances while the package
  downloads. The package CRC is now taken from the bytes read back out of
  SRAM, so a page that loses data is caught before the first XFS write.
- Installer errors name three stages (`P` download and validation, `V` check
  of the existing installation, `I` installation) and report `FD` when the
  ROM allocator is short of SRAM pages instead of an arbitrary owner tag.
- The installer mock ROM runs under z88dk-ticks' ZX Next memory model: every
  allocator page and every file a paging run creates is backed by real storage,
  so host gates install and read back packages and files larger than the 64K
  test image. The gate now fails when a candidate does not return.
- `installer-persistence-proof` packages now need twelve SRAM pages and carry
  a two-block 40,000-byte file.
- `port request` now suggests local testing for a committed manifest on the
  integration branch. New ports retain their declared branch and worktree.

### Fixed

- `spxn_connect()` and `spxn_listen()` clear DE before ROM SOCKET. A stale DE
  from `spxn_resolve()` (the caller's buffer, often a stack address `0xFFxx`)
  reached SOCKET with D=0xFF, so the firmware took E as a TLS/SSH/GRE backend
  selector and matchmaking rejected the socket with "Socket unavailable".
  (`driver/spxn.c`)
- `spxn_poll()` masks the persistent POLLCON on every connected stream, not
  only the consumed listener. An outbound stream, such as a matchmaking
  connect to `service@match.spx`, kept reporting it, so an idle stream never
  polled zero and consumers that yield only when idle stopped yielding.
  (`driver/spxn.c`, `docs/driver.md`)
- `port run` hashed the declared artifacts before building the resource, so a
  fresh checkout that declares `boot.zx`/`package.json` as artifacts could
  never pass and every changed input needed two full gate runs. `run_gates`
  now builds between the gates and the artifact fingerprint.
- `tools/dev http --root` and `dev deploy` rewrote the generated `index.txt`
  of a packaged resource (alphabetical, with `.nojekyll`/`index.html`), which
  broke `port check`/`run` identity validation and made the served folder
  differ from the published one. Packaged resources are now served byte for
  byte; loose folders still get a regenerated listing that skips dotfiles,
  `index.html` and names the cart's listing cannot carry.
- `package_resource` rejected neither `.`/`..` names (a copy outside the
  output directory) nor a `BOOT.ZX` case variant of the reserved launcher,
  which case-sensitive hosts serve as a missing `boot.zx`.
- The compact `esx_freplace` adapter published a live directory handle with
  `esx_result` 0 when the CLOSEDIR after a positive scan failed, which is the
  documented new-file signature: the consumer's unlink-if-new path could then
  delete the existing file. The handle is now hidden while the descriptor
  stays privately owned for a close retry; the adapter gate covers the case.
- The SPXI installer's `HLCALL`/`IXCALL` wrappers and SRAM page copy preserve
  IX and IY across ROM calls, as the driver bridge already does: with
  interrupts restored, IM1 writes through IY, so a ROM call that changed it
  corrupted RAM on the next keypress.
- The compact adapter without `SPXN_XFS_KEEP_HANDLES` left READ/WRITE enabled
  on an unrepresentable fd `$FF` whose rejection close failed, and the
  installer progress bar could paint across the row when a target fell
  behind the bar; both are guarded.
- Non-ASCII version or listing files now report an error instead of a
  traceback; `installer_screen_template.py` honours `--placement`;
  `tools/dev.cmd` no longer mangles arguments containing `!`.
- `docs/driver.md` lists every `IXCALL` user (`OPENDIR`, `MKDIR`, `RMDIR`,
  `RENAME`, `LSEEK`, `SENDTO`, `RECVFROM` were missing).
- The SPXI installer disarms the programmable trap before its first ROM call.
  A `%tapein` earlier in the session left it armed, which on firmware whose
  flash has an instruction boundary at `$0562` opens the NMI menu during a
  ROM call. It also clears its run state at entry, so re-running an image
  already in memory no longer overdraws the progress bar.
- `docs/memory.md` listed the trap entry points at `$3F78`/`$3F7B`/`$3F7E`;
  `spectranet.inc` places `SETTRAP`, `DISABLETRAP` and `ENABLETRAP` at
  `$3E78`/`$3E7B`/`$3E7E`. Calling the documented address runs system
  variables as code.
- The XFS compatibility `SEEK_END` adapter now clears the complete 32-bit
  offset, preventing stale register state from inflating reported file sizes.
- Port gate evidence is bound to the authority, base, candidate commit and
  artifact bytes captured by the executed gates. All report writers reject
  tracked, protected, input and artifact destinations and publish JSON
  atomically.
- The SPXI installer preserves the caller's interrupt state around every paged
  ROM call and fails closed when an existing version marker cannot be opened,
  read, validated or closed.
- Direct-code launch rejects CODE blocks below `$6000`, where ROM, display and
  the live BASIC launcher make `%aload` plus `USR` unsafe.
- SNTP accepts only supported protocol versions, requires a unicast server
  reply, and correlates its originate timestamp with a per-request token.
- `esx_freplace` resolves slash-free paths against `GETCWD` for both its parent
  scan and subsequent relative open.
- The port pipeline test suite compares against the resolved temporary
  repository, so `make check` no longer fails on macOS, where the temporary
  directory sits behind the `/var` symlink.
