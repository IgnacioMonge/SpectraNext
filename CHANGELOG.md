# Changelog

## [Unreleased]

### Changed

- The README lists [OUIJA!](https://github.com/IgnacioMonge/ouija), an instant
  messenger, among the applications that use the driver. The four screenshots
  now share one size and frame, in two columns.

## [1.1.0] - 2026-12-21

### Added

- Driver API 0.20.0 adds `spxf_open_long()`, which opens names of up to 507
  bytes on reviewed 2.0 and 2.1 builds. A program can read a file from a long
  signed URL without copying it to local XFS. Tested on FuseX; the cartridge
  test is pending. [Long paths](docs/storage.md#long-paths-and-signed-urls).
- `SPXN_Z80_IO` reduces resident TCP code in SDCC builds while keeping
  the C API and existing ROM bridge. C remains the default. The new
  `spxn-io-check` compares both implementations with normal and held
  cartridge paging. See the [build flags](docs/driver.md#optional-z80-tcp-routines).
- Six example programs cover detection, cartridge status, an HTTPS request, a run
  counter saved in local XFS, network time and approved Vault access. `make -C examples` builds
  their TAPs, and `make -C driver check` builds them against the current API.
  [Examples and test coverage](examples/README.md).
- Driver API 0.18.0 names the documented ROM error bytes, such as
  `SPXN_ROM_ENOENT`, so a program can tell a missing file from an I/O error.
- The C API guide lists every public function by header. A host test fails
  when a public function is missing from the guide, when the quick start
  differs from `examples/detect` or when an example is not built.
  [Function reference](docs/api.md#function-reference).
- Driver API 0.19.0 exposes presence, assisted import, read, write and deletion
  through the signed Vault module in firmware 2.1. The SDK review documents
  authenticated HTTPS mounts and the USB or RAM destination of engine output.
  [SDK 2.1](docs/firmware-2.1.md) · [Pending cartridge tests](docs/status.md#vault-on-firmware-21).
- Driver API 0.17.0 adds one-shot ICMP Echo with a caller-owned 512-byte
  buffer, foreground clock hooks and reply validation on reviewed 2.0 and 2.1 builds. The
  `beta2-proof` TAP reads accessory status and pings the configured gateway.
  If the cartridge cannot supply a usable gateway, enter a target IPv4 address
  on the Spectrum keyboard. The native driver verified a reply from the LAN
  router on a physical cartridge. [Hardware result](docs/status.md#icmp-echo-to-the-lan-router-2026-11-29).
- Engines accept 511 input bytes on reviewed 2.0 and 2.1 builds and 127 on legacy firmware.
  The longer input leaves room for signed download URLs.
  Applications can select either asynchronous channel and collect its
  result independently. The original calls still select channel 1.
- Input APIs expose extended Kempston buttons, USB gamepad status and
  separate expander status and update requests on reviewed 2.0 and 2.1 builds.
- Applications can keep settings in a product-specific configuration section
  on stable 1.5 and reviewed 2.0 and 2.1 builds, with bounded string reads and explicit commit or
  abandon.
- Driver API 0.16.0 adds directory tell/seek and a 32-bit KiB query for
  total or free space. The query recognizes the 1.6 beta's slot ABI and
  returns `SPXN_ENOTSUP` on stable 1.5. The `cursor-space-proof` TAP
  exercises the public APIs and checks the engines available on each build.
- `SPXENGINE_IMAGE_SCR` requests a 256×192 SCR from PNG/JPEG on the
  1.6 beta. Image argument errors are decoded on both engine interfaces.

### Changed

- Installer manifests accept the reviewed 1.6, 2.0 and 2.1 OTA identifiers
  and distinguish the 2.1 beta from stable 2.1.
- The main README guides cartridge owners to setup, software, firmware support
  and hardware test results. The driver guide now hosts the complete example
  for building a TAP and loading it over Wi-Fi. The firmware guide compares
  stable and beta APIs and gives commands for the OTA and cartridge tests.
  [First TAP](docs/driver.md#build-your-first-tap) · [Firmware 2.0 guide](docs/firmware-2.0.md).
- The API and storage guides state which features work on stable 2.0 and 2.1
  instead of describing them as beta-only. The 2.1 guide documents GET and POST
  requests through HTTP(S) mounts, and the ping guide covers building and
  loading its TAP. [HTTP requests](docs/firmware-2.1.md#http-requests-through-files).
- The standalone ping TAP builds against SDK 2.1 and accepts firmware
  2.0 and 2.1. Choose a LAN IPv4 address at the keyboard or use the gateway.
  A physical cartridge verified an Echo Reply from the LAN router on 2.0. The
  screen reports the responding peer and round-trip time in frames.

### Fixed

- `port local-test` accepts clean, initialized submodules at their pinned
  commits and fingerprints their tracked files before and after the build.
- Synchronous engines, ICMP, expander control and configuration transactions
  recognize the reviewed stable 2.0 and beta/stable 2.1 builds, including
  `2.1-d4450169`. [Build comparison](docs/sources.md#ota-review-2026-12-21).
- `SPXF_MOUNT_PROFILE_1_6` follows the XFS page-`$0B` jump-table vectors so
  `spxf_mount_profile_init()` recognizes reviewed 2.1 builds alongside 1.6
  and 2.0 regardless of handler relocation.
- The `examples/vault` demo wipes its stack secret buffer before returning.
- Cartridge detection now masks the three border readback bits when restoring
  CTRLREG on the classic or absent-cartridge path, matching the SDK.
- The `spxn_stream.h` comment no longer calls a zero-byte send
  backpressure, which contradicted the driver guide. `spxn.h` points to
  the current API guide and no longer refers to a version 0 limit.
- The XFS capacity guard recognizes the relocated 2.0 slot dispatcher.
  The cursor proof also recognizes the controller identity embedded in the
  earlier 1.6 OTA.
- XFS validates paths before closing an active file or changing storage.
  Open, rename and replace enforce 127-byte name fields, and commit enforces
  the 253-byte field before its mode word. A valid input mount prefix does
  not consume name capacity. Native operations and retained reads keep
  the 255-byte total for identified TNFS mounts.
- A compact file close or retained-handle release reports a backend error
  and drops the consumed descriptor. Later opens can reuse its number safely.
  Clear a retained ID after `spxn_xfs_release_keep()` even when it fails.
  [Resource lifetime](docs/porting.md).
- Compact replacement resolves `0:name` and `0:/name` against the same
  local directory during the existence check and open. It rejects a
  nonlocal slot or empty basename before touching the current handle.

## [1.0.0] - 2026-11-28

### Added

- The documentation now starts with a buildable 48K example and TNFS
  instructions. The C API guide, hardware references and test records
  have separate entry points.
  The quick start directs users to the latest stable cartridge firmware.
  The README also shows three applications using the driver, with screenshots
  and links to their source repositories.
- License the project's original code and documentation under MIT and
  document the attribution for the installer font.
- `mount-persistence-proof` checks that the four bytes `ATOM` in local
  `/MTS_B` remain visible after a power cycle. The verification phase only
  reads the test files. The cartridge reported `PASS MTS PERSIST 2/2` after
  the Spectrum was switched off and back on.
  [Hardware result](docs/status.md#mounts-persistence-on-cartridge-2026-11-28).

- z88dk consumers can link individual network, storage, controller and ROM
  operations from `spectranext.lib`. The compact XFS adapter offers the same
  selection in a separate archive built for the consumer's memory layout.
  Existing direct-source builds keep their public API and feature defines.
  The [combined backend proof](docs/status.md#selective-backend-link-on-cartridge-2026-11-27)
  passed on the physical cartridge over TNFS.

- Driver API 0.15.0 adds optional nonblocking channel-1 engine submission and
  polling. Default channel-0 matchmaking remains available between polls.
- The optional `SPXF_MOUNT_PROFILE_1_6` build checks the cartridge's XFS
  instructions once at startup. Native and compact mutations skip their
  auxiliary directory calls on a matching ROM and retain them on older builds.
- `backend-proof`, `engine-async-proof` and `mount-slot-proof` exercise
  the backend through cart stdout in FuseX. `engine-async-latency-proof`
  measures foreground progress during a delayed HTTP request to the included
  HTTP fixture. The latency and mount-slot TAPs accept `PROOF_HTTP_IP` for
  cartridge runs. Start the fixture on that address with `--bind`. The
  default for FuseX is loopback. Repeated `fusex-test --next-boot`
  arguments restart the emulator with the same isolated XFS for multi-boot tests.
  The [backend implementation plan](docs/backend-implementation-plan.md)
  records the ROMs used, FuseX results and the physical Q15 observation.
  The cartridge passed both async engine TAPs and the corrected mount-slot
  TAP. Reopening the local destination immediately after atomic replacement
  returned all four bytes of `ATOM`.
  [Cartridge measurements and verdicts](docs/status.md#async-engine-and-xfs-mount-slots-on-cartridge-2026-11-28).

- Driver API 0.14.0 exposes separate archive/member and HTTP rate-limit engine
  results (`SPXENGINE_EARCHIVE`, `SPXENGINE_ERATELIMIT`). Callers can still
  inspect the raw firmware error. Features introduced with API 0.13.0 include
  `spxtls_connect_port()` (TLS on any port: other ports than 443 open the
  socket with the `$FFF0` backend selector, as the vendor self-test does);
  the optional `spxssh` module (`spxssh_connect("user@host", port)`, the SSH
  offload with its TRUST?/PASSWORD?/CONNECTED control phase);
  `spxmount_info()` (the URI of an XFS-module slot through MODULECALL
  `$3D`/`$FF`); the optional `spxload` module (`spxload_pages()`, controller
  op 8 loading a local XFS file straight into owned SRAM pages `$C0-$DF`);
  `SPXMOUNT_EBUSY`, `SPXN_SEND_MAX`, `SPXN_HOST_MAX` and the
  `SPXN_CONTROLLER_*` states; and opt-in `SPXMATCH_CHANNEL1`, which moves
  matchmaking to controller mailbox channel 1. Host tests cover these APIs.
  FuseX and the physical cartridge passed the SRAM range check. A successful
  SRAM transfer still awaits cartridge validation.
- The generic installer has an opt-in `--controller-fetch` variant: the
  controller copies the package to `/SPXI.PKG` with its `cp` engine and op 8
  stages it into the reserved pages before the CRC, then `rm` removes it. The
  default installer is unchanged in behaviour; the variant needs a hardware
  proof before it can become the default.
- `tools/firmware_ref.py check BUILD [--accept]` compares the facts the driver
  depends on (controller ops and handler hashes, jump-table shapes, mailbox
  submit, copy sizes, matchmaking sizes, RP2350 dispatch cap and the mount
  selection of four XFS path operations) with the
  accepted baseline `tools/firmware_facts.json` and exits 1 on any change.
- `tools/rsp.py` is a diagnostics-only GDB RSP client for FuseX and the
  cartridge debugger bridge: console commands through `qRcmd` and memory
  reads. It refuses `wifi-connect`, which the firmware logs in clear.

- `tools/firmware_ref.py` downloads an OTA `SPECTRAN.EXT` (stable or beta),
  checks its header digest, and unpacks it into `build/firmware/<version>/`:
  the 32 Z80 flash pages and controller page `$48` disassembled with
  jump-table names, the embedded dot commands and `/sys` programs, the
  RP2350 and ESP32-C3 images with linear listings, the RP2350 console
  commands, the Z80 and BASIC self-test programs, the ESP web files and a
  manifest. `diff` compares two builds. `docs/firmware-image.md` documents
  the container format, the update path and the 1.4-5217bab9 map as
  evidence, not canon: dot commands, configuration page, VFS dispatch,
  controller operations and mailbox commands, and the RP2350 and ESP32-C3
  roles. It records that `VCLOSE` on a socket never reaches `CLOSE` and that
  the controller mailbox wait has no timeout. Output stays local and
  untracked; the vendor firmware declares no licence.
- Opt-in `SPXN_OMIT_ACCEPT` and `SPXN_OMIT_STATUS` leave `spxn_accept()`
  and `spxn_status()` out of `driver/spxn.c`. `spxn_status()` now lives in
  `driver/spxn_status.c`, which `spxn.c` includes by default and a consumer
  can compile on its own where it reads the status. Without the defines the
  build, API and behaviour are unchanged; host tests cover both options. A
  consumer that stages `spxn.c` must include `spxn_status.c` and preserve
  its `lib/spxn/` source directory.
- The optional MATCH module supports joining codes: `spxmatch_select()`
  takes the code CONNECT sends for a protected peer (NULL for public ones),
  `spxmatch_read()` also copies the caller's own generated code into the new
  snapshot field `code`, and `SPXMATCH_CMD_CODE` with `SPXMATCH_CODE_ON`/
  `SPXMATCH_CODE_OFF` names the controller command that enables or disables
  it. Existing callers add one argument; the snapshot's earlier offsets are
  unchanged. (`driver/spxmatch.c`, `docs/driver.md`)
- The optional MATCH module now supports guest pickers: indexed `GET_PEER`
  and `CONNECT` requests carry the displayed revision, and a bounded compact
  snapshot reader exposes sparse peer slots without entering the ROM menu.
  Existing host calls and resident driver state remain unchanged.
- Driver API 0.12.0 adds `spxmatch_socket_index()`, returning the active stream's hardware socket index,
  including a guest connected through the firmware menu, so consumers can
  issue `MATCH_LEAVE` before closing in either role. It rejects closed or
  listening state and invalid table entries without a ROM call. Existing
  APIs and socket ownership are unchanged.
- Opt-in `SPXINFO_STRING_ONLY` compiles only `spxinfo_string()` from
  `driver/spxinfo.c` for consumers that do not use controller messages or
  the version call. Without the define, all three SDK functions remain
  available with their existing API and behavior.
- Optional stateless `spxmatch` module for a matchmaking host that waits in
  the firmware 1.2 lobby without the firmware menu: `spxmatch_open()` resolves
  the `@match.spx` service and opens a stream socket without `CONNECT`, which
  the driver keeps as its connected stream, and returns its hardware index.
  The socket setup lives in the module; the resident core driver gains only a
  small adopt hook. `spxmatch_send()` issues one mailbox command (MATCH start
  or poll, cancel or leave — `SPXMATCH_POLL`, `SPXMATCH_CANCEL`,
  `SPXMATCH_LEAVE` — and SET_NAME) and `spxmatch_status()` polls it without
  blocking. Page A is restored on every path, including a failed map; the
  saved page is the live page-A byte at `$3F06`, which a disassembly of
  FuseX 0.4's Spectranet ROM confirms `SETPAGEA` writes (the physical OTA
  beta is not checked). The cartridge must be held mapped
  (`SPXN_ROM_HELD`). Host contract tests and a two-FuseX integration
  cover host/guest pairing and transport closure. Physical-cartridge
  acceptance remains pending. (`driver/spxmatch.c`, `docs/firmware-1.2.md`,
  `docs/memory.md`)
- `spxinfo_string()` reads SPECTRANEXT operation 21 (firmware 1.2, SDK 0.1.4):
  serial, version and matchmaking name, plus the peer serial/name and the shared
  initiator serial during an established match. Failure and older firmware
  return `SPXN_EROM` with an empty string; every ID fits
  `SPXINFO_STRING_SIZE` (65 bytes), because an empty name falls back to the
  serial. Host contract tests and the Z80 surface gate cover it. `info-proof`
  prints the six strings and fails on firmware 1.2 or later when the serial,
  version or matchmaking name is missing; host verdict tests cover that rule.
  FuseX and hardware runs are pending.
  (`driver/spxinfo.c`)
- A firmware 1.2 / SDK 0.1.4 / FuseX 0.4 review binds operation 21 from the
  shipped controller and records the matchmaking rules: CON cleared on
  CONNECT, the `SOCKET` DE selector, the Page B pointer restriction and the
  lack of same-NAT pairing. (`docs/firmware-1.2.md`)
- Three-boot Q15 XFS persistence proof covers committed-file overwrite, shadow
  deletion, non-creating update and native atomic replacement. Immutable phase
  markers reject partial reruns; simulated legacy/overlay verdict tests and a
  standalone target build prepare renewed 1.1 acceptance. Production commit
  policy stays unchanged because the pinned Z80 metadata API omits storage
  layer identity. The [physical Q15 run](docs/status.md#q15-persistence-on-cartridge-2026-11-27)
  passed with `0 / 0 / 0 / 3`, including exact update data after a commit
  returned EIO. USB storage requires a separate acceptance.
- Optional `spxwifi` management module (driver API 0.11.0): scan, caller-owned
  SSID/BSSID/RSSI results, join requests and disconnect. Legacy SSID-only ROMs
  leave zero metadata and ignore the BSSID hint; the module needs no version
  query, TCP/VFS dependency or resident state. Fixed-width credentials cover
  the ROM's complete text reads. Host verdict tests, a standalone Z80 size/link
  gate, a scan-only TAP and an opt-in private join/disconnect TAP are included.
  Radio/authentication/DHCP hardware acceptance remains pending. (`docs/wifi.md`)
- A versioned firmware 1.1 / SDK 0.1.3 compatibility assessment records primary
  source revisions, ROM hashes, XFS persistence changes and prioritized backend
  additions: Wi-Fi management, layer-aware persistence, bulk SRAM reads and
  optional asynchronous controller access. SFTP can use the existing mount seam;
  1.1/USB hardware acceptance remains pending. (`docs/firmware-1.1.md`)
- Installer manifests can name the verified `1.1-88b77c01` firmware build,
  ordered after `1.0-35711222`; the platform minimum is unchanged.
- Optional port `network_mode: "wifi-management"` derives physical scan, join
  and disconnect cases for WiFi managers in isolated and local-test reports.
  Omitted mode retains the two-instance session; other capability, seam and
  evidence checks remain required.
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
  (up to 653 of 1171 bytes). `adapter-check` also links and checks the
  smallest surface.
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

- Stable OTA `1.5-540277fd` is the binary reference for the 36 driver checks.
  The beta `1.6-5fa04408` changes how UNLINK, MKDIR, RMDIR and RENAME
  select their mount. Installer manifests and hardware-report validation
  recognize the verified stable build ID.
- The ESP32-C3 in `1.4-32d4e8c5`
  retries once before it reports a lost or failed association, so size join
  timeouts for two attempts and treat a failing socket call as the loss signal
  (`docs/wifi.md`). `docs/firmware-image.md` records the delta, including the
  web tools' new share flow, which gives a relay operator full debugger access
  after one confirmation. None of this has been observed on FuseX or the
  cartridge yet.
- `spxn_send()` sends at most `SPXN_SEND_MAX` (1024) bytes per ROM SEND: on
  1.4 the controller reports `$0800` free at once and copies the TX ring
  later, so back-to-back 2047-byte SENDs could overwrite unsent bytes.
- `spxf_read()` returns 0 at end of file (ROM carry with A = `$21`) and for a
  zero-size request, instead of `SPXN_EROM`.
- `spxmount_mount()` maps the page-0 dispatcher's `$2B` (no module claims the
  protocol) to `SPXN_ENOTSUP` and `$2A` (slot already mounted) to
  `SPXMOUNT_EBUSY`.
- `spxengine_call()` accepts an input without an `N:` prefix (the current
  slot), which the `rm` engine requires, and maps `-3` from `cp`, `rm` and
  `lz4` to `SPXENGINE_EARGV` instead of a JSON error.
- The ROM bridges return the raw ROM F (`ROM_ZERO` is now `0x40`); the IXCALL
  target no longer passes through BSS, and held builds test the held flag
  once, which shortens both bridges; every caller already masks the result.
- `spxn_close()` closes the listener before the connected stream, so a
  deferred firmware listener is not re-armed on the freed bank.
- The installer computes the package CRC in place in the mapped SRAM window,
  probes `SPXI.TMP` with a read-only OPEN, and decides leftovers and the
  post-RENAME commit by carry (+9 bytes).
- The sockets, storage, cart, driver, porting and toolchain docs record
  the firmware 1.4 disassembly behind the behaviour the driver relies
  on: zero-length RECV, asynchronous TX, mount-slot selection, page-A error
  bytes, server-sized TNFS STAT, ACCEPT only after `SPXN_POLLCON`, and the
  matchmaking mailbox exclusion.

- `tools/dev bootstrap-fusex` pins stable FuseX `1.10.1-fusex-0.3` with firmware
  `1.5-540277fd`, verifies the portable Windows x64 ZIP and extracts it without
  7z. Its ROM has no SN Index module, so the profile keeps such a ROM
  unpatched instead of failing; older FuseX builds remain usable via `--exe`.
  The private profile uses XML for portable builds with libxml2, preserving
  options and migrating the former INI file; older native Windows builds keep INI.
- TCP connection ownership is derived from the existing state, removing a
  redundant flag and its updates without changing socket calls or errors.
- The Z80 interface gate tracks API 0.11.0 and links both accept modes plus
  the optional Wi-Fi management surface.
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
- `AGENTS.md` again holds only SpectraNext rules: canon routing, cartridge
  safety, consumer-port authority and hardware delivery closure. The general
  agent policy it carried moved to the user-level instructions. The file is
  part of the port authority, so consumer ports re-gate against the new commit.

### Removed

- `INSTALLER-I03-HANDOFF.md`: the incident is resolved and its closure is
  recorded in `docs/status.md`.

### Fixed

- Native atomic replacement now verifies the committed temporary and the
  reopened destination. When an older XFS entry hides the renamed file, the
  driver confirms the temp is absent, removes one shadow and rechecks the
  bytes. MOUNTS reports the immediate four-byte `ATOM` readback separately.
- `spxload_pages()` checks the available SRAM span before loading. Oversized
  32-bit lengths can no longer wrap the end address and pass the check.
- `spxn_rom_error()` after `spxf_replace_atomic()` names what failed. A
  successful replace used to leave the page-A byte of its best-effort `UNLINK`
  (on firmware 1.4, whenever the temp was absent), and the cleanup `VCLOSE` or
  `UNLINK` after a failed step could overwrite that step's errno. Now success
  leaves 0 and a failure keeps the failing step's byte. Including verified
  publication, the helper adds 803 bytes CODE and 0 bytes BSS over the empty
  bridge. The `z88dk-ticks` harness checks both cases.
- `make` from Git Bash on Windows no longer leaves an empty `driver/NUL`
  file: the proof-header recipe, which already needs a POSIX shell, discards
  its output to `/dev/null`.
- `spxn_recv()` and `spxudp_recvfrom()` with a zero size no longer reach ROM
  RECV/RECVFROM, which has no zero-length check and copied 64 KiB over the
  whole address space when data was pending.
- Through the 1.5 binary reference, XFS UNLINK, MKDIR, RMDIR and RENAME
  reuse the previous mount slot, so after
  a call on another XFS-module mount (HTTPS, SFTP) they acted on that mount.
  `spxf_*`, `spxf_replace_atomic()` and the XFS adapter now run OPENDIR on the
  same path first, which selects the slot without writing a buffer.
- Failed UNLINK, MKDIR, RMDIR, RENAME, CHMOD, CHDIR and GETCWD return the
  caller's page-A number, not an errno; the documented "EIO `$03`" was page 3.
  `spxf_replace_atomic()` and the installer decide by carry, so a consumer
  that leaves a reserved page mapped no longer fails every save.
- `spxn_resolve()` rejects names longer than 63 characters, which controller
  op 5 (64-byte copy) would pass without a terminator. Native VFS paths must
  be 1–255 bytes and end in a byte other than ASCII space. Rename rejects an
  `N:` destination. Atomic replacement checks both names before touching
  the temporary file.
- `spxmatch` refuses cartridge reads unless `spxn_rom_held` is set and links
  only against a `SPXN_ROM_HELD` bridge; without it, it read the Spectrum ROM.
  A consumer that links `spxmatch.c` into an overlay with an explicit symbol
  export list must export `_spxn_rom_held`.

- ROM HL/IX and MOUNT bridges restore caller IX/IY before restoring IFF,
  closing the interrupt window that could expose a ROM-clobbered IY to IM1.
  The Z80 regression checks the enable boundary, stack, flags and both caller
  IFF states in normal and held dispatch. CODE/BSS size is unchanged.
- Device canon rechecked against upstream on 2026-10-29. It records FuseX
  0.6–0.8 as the stable 1.2 emulator line, and FuseX 0.4 as withdrawn. The
  published `spectranext/rom` source is now a binding source. MATCH rules
  follow the vendor controller documentation: SET_NAME is a local setting,
  and a failed lobby request ends the session without a retry. `RECVFROM`
  datagram boundaries are documented per build. The firmware's eSXDOS
  `RST $08` layer is recorded as unproven and not a backend seam.
  `bootstrap-fusex` keeps its 0.3 pin. The `AGENTS.md` storage rule now
  names that layer instead of denying esxDOS. (`AGENTS.md`,
  `docs/firmware-1.2.md`, `docs/sockets.md`, `docs/sources.md`,
  `docs/toolchain.md`)
- New consumer ports can validate their intake before build artifacts exist.
  Installer declarations, version inputs and artwork remain checked up front;
  compiled payloads and packaged resources still require full validation.
- `spxn_poll()` suppresses persistent POLLCON on every connected stream,
  allowing idle consumers to yield after outbound or MATCH connections.
  Listener readiness, receive grants and disconnect flags are preserved.
- `spxn_connect()`, `spxn_listen()` and `spxudp_open()` pass DE = 0 to
  `SOCKET`. They passed whatever the previous ROM call left; after
  `spxn_resolve()` into a stack buffer D was `$FF`, which firmware 1.2 reads
  as a backend selector, so a plain TCP or UDP socket could open as TLS.
- Controller-info proof accepts an empty operation-7 message on firmware 1.1.
  It mirrors output to the existing console port for unattended FuseX checks.
  Controller text is documented as diagnostic/message data; operation 15 supplies
  firmware identity. The binary's HL ABI is retained despite the vendor table's
  conflicting DE claim. Stale operation and mailbox summaries are corrected.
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
- Failed `esx_freplace` calls hide a previous handle if the initial relative
  `GETCWD` fails or the directory scan cannot close. Consumers cannot mistake
  that handle for a newly created file. The adapter retains its private
  close state so the caller can retry.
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
- `esx_freplace` selects slot 0 once per replacement and resolves slash-free
  paths against `GETCWD` for both its parent scan and subsequent relative open.
- The port pipeline test suite compares against the resolved temporary
  repository, so `make check` no longer fails on macOS, where the temporary
  directory sits behind the `/var` symlink.

[Unreleased]: https://github.com/IgnacioMonge/SpectraNext/compare/v1.1.0...HEAD
[1.1.0]: https://github.com/IgnacioMonge/SpectraNext/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/IgnacioMonge/SpectraNext/releases/tag/v1.0.0
