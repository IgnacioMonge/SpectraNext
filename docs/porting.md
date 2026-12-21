# Port an existing application

Add a Classic 48K target that uses the Spectranext cartridge for sockets and
XFS. Keep the application's UI, session logic and wire protocol above the
transport and file interfaces. The driver targets z88dk `+zx` with
`sdcc_iy` and firmware **`0.9-6fc153a3`** or later.

| If you need to… | Follow this section |
| --- | --- |
| Start a port or rebuild an integrated target | [Port pipeline](#canonical-port-pipeline) · [Local testing](#local-testing-of-an-integrated-target) |
| Adapt network and file I/O | [Transport rules](#rules-the-backend-adapter-must-keep) · [XFS migration](#storage-migration-recipe) |
| Launch from a server | [Direct HTTP(S) launch](#direct-https-launch-without-installation) |
| Install into local XFS | [Package and deliver an application](delivery.md) |
| Verify the final build | [Readiness checklist](#readiness-checklist) |

Before shipping writes to local XFS, test replacement and durability on the
intended firmware. [XFS compatibility](firmware-1.1.md#storage-requires-renewed-acceptance)

The installer validates the declared minimum firmware. Use a known build
identifier when the minimum depends on a beta. The
[firmware evidence](sources.md) and [installer checks](../tools/build_installer.py)
record the comparison rules.

## Canonical port pipeline

Run the pipeline from the application checkout. It owns the manifest,
build outputs and test reports. SpectraNext supplies the tools and shared
runtime from a committed checkout. The pipeline checks the base and driver
commits before it accepts a candidate.

### Authority boundary and adaptability

Keep application changes in the application repository. If the port needs
a new generic driver capability, integrate and test it in SpectraNext first.
Point the application at the resulting driver commit and regenerate the
gate reports so they describe the new build.

Copy `docs/port-manifest.example.json` from SpectraNext into the consumer and
run the external `tools/dev port` entry point while the current directory is
the consumer root. In the commands below, `SPXN_DEV` means
`/path/to/SpectraNext/tools/dev`; on Windows it means the absolute path to
`SpectraNext\tools\dev.cmd`. The manifest contains product data and
project-owned seams; it never names another application as an implementation
source. Every `REPLACE/WITH/...` entry in the example is an explicit intake
placeholder, not a suggested consumer directory layout.

Start or resume a port with this command.

```text
SPXN_DEV port request
```

On the declared integration branch, an existing committed manifest now routes
to `LOCAL_TEST_AVAILABLE`, not to creation of another port branch. This is the
maintenance path described below; a new port still uses the isolated lifecycle.

This request gate is read-only with respect to product state. It rejects the
SpectraNext checkout and consumer subdirectories as execution context. From the
consumer root it reports the binding authority and expected manifest. If the
manifest is absent, it routes to intake and the generic template. If present,
it validates the declared seam, derives the hardware checks and prints
the next command.

Before code changes, obtain and record:

- product name, lowercase slug and 1–8 character installed stem;
- authorized repository, local integration branch, port branch and worktree
  directory names;
- whether the product uses network, configuration, mutable files or a clock;
- the exact path globs allowed to change and the product paths that remain
  protected (rules, UI, session and protocol at minimum);
- host, unchanged Classic and Spectranext build/test commands;
- installer artwork, top/bottom information placement, version, firmware and
  installed files;
- the exact artifacts that will be exercised on hardware.

Commit the complete port manifest unchanged on the local integration branch
before creating the port branch/worktree. The manifest is the intake authority,
not a port-side allowlist that may be widened after implementation starts.
`check`, `run` and `handoff` compare the working copy with the copy committed on
`repository.base` and fail if they differ.

Recommended names are `port/<product-slug>-spectranext` and
`<product-slug>-spectranext`, but repository topology is project-owned. The
manifest declares the exact branch and worktree directory; the tool verifies
the checkout against those values instead of deriving names. It rejects an
allowlist covering the whole tree, missing gates, installer/port stem
disagreement and changes outside the declared seam. `repository.base` names
the live local branch that will receive the completed port, normally `main`;
a frozen commit ID or remote-tracking ref is invalid. That integration branch
must remain an ancestor of the port candidate. If it advances, `check`, `run`
and `handoff` stop until those commits are incorporated into the port and the
resulting bytes are validated again. This keeps one eventual product line
instead of certifying a stale parallel branch. Resolution remains deterministic
and makes no network request.

All port-manifest and installer paths must resolve inside the consumer checkout
or intake fails. `repository.path`, `installer.manifest`, `installer.output`
and `installer.preview` are relative to the port manifest. Installer source
paths are relative to the installer manifest. `artifacts[].path` is relative to
the consumer root. Every report path supplied on the command line must also be
inside that checkout and must be untracked, outside protected paths, installer
inputs/output, previews, declared artifacts and prior reports consumed by the
operation. Reports are written through a same-directory temporary and replace.
Declared artifacts use only `TAPE`, `OVLY`, `DATA`,
`BOOT`, `MANIFEST`, `PKG`, `SCR` or `ZX` roles.
Every installer `files[]` payload must appear in `artifacts` with the same path
and role; loading-screen and generated version-marker inputs are validated by
the installer compiler but are not installed payload artifacts. The installer
separately proves that `launch.tap` names one installed file.

Change seams use normalized POSIX paths. `*` and `?` stay within one path
segment; `**` may cross `/`; input backslashes are normalized to `/`.
`platform/*` therefore excludes `platform/sub/file.c`, while `platform/**`
includes it.

Intake validates installer declarations, version inputs and artwork without
requiring generated payloads to exist yet. The build and installer gates still
require and validate every declared payload before a passing report can be issued.

Run the intake and seam gate before a build:

```text
SPXN_DEV port check packaging/spectranext/port.json
```

The check compares the complete consumer diff against its base ref, including
untracked files not ignored by Git. Protected paths win over the allowlist.
Ignored build outputs are not part of the seam diff, but every declared
hardware artifact is read and hashed explicitly. The pipeline does not inspect
or assign meaning to consumer source strings: UI, diagnostics and textual test
fixtures are product concerns. `check` may inspect a dirty development state;
`run` deliberately requires a committed, clean candidate.

Commit the candidate on its port branch, then build it and bind the checks to
its bytes:

```text
SPXN_DEV port run packaging/spectranext/port.json build/port-gates.json \
  --zx0 z88dk-zx0 --assembler z88dk-z80asm
```

`run` first requires the SpectraNext authority checkout to be committed and
clean, then executes the declared host, Classic and Spectranext commands followed by
the checks derived from enabled capabilities (configuration, mutable storage,
network and clock), then invokes the generic manifest-driven installer
compiler. It writes the successful argv list, SpectraNext authority commit,
base/consumer commits and aggregate SHA-256 of every declared hardware
artifact. The evidence captures those identities when gates finish and rejects
any authority, base, candidate or artifact change before report publication;
cleanliness at report time alone is not evidence that the current commit ran.
It does not contain
product installer ASM or a product storage transaction. Each declared command
has a 600-second timeout and any timeout or non-zero exit fails closed. The
generic installer compiler remains the sole authority for package staging and
the 48K memory limit; the port wrapper does not duplicate that calculation.

FuseX installation, configuration and execution belong to SpectraNext. A
consumer that has a self-testing TAP delegates its emulator gate directly;
`{python}` expands to the interpreter already running the pipeline and
`{spectranext}` expands to this checkout:

```json
"spectranext": [
  ["make", "tap-spectranext", "SPXN_DIR={spectranext}/driver"],
  [
    "{python}", "{spectranext}/tools/dev.py", "fusex-test",
    "build/application-test.tap", "--expect", "PASS"
  ]
]
```

The consumer supplies only its TAP and textual verdict contract. It never
finds FuseX, edits an emulator profile, selects Launcher versus Resource Index,
or injects UI input. `fusex-test` uses the pinned repo-local distribution and a
fresh menu-state profile. Physical hardware remains binding where required.
`port check` rejects consumer scripts or manifest commands that launch FuseX
directly.

The static check recognizes literal process invocations, not comments or
diagnostic strings. In modified scripts it rejects invocations added or changed
relative to the integration base; unchanged Classic runners remain valid.
Dynamic command construction still requires review and the declared host gate.

When the configured installer output already exists, `port check` also verifies
its exact file set, hashes, boot program, loading screen, version and index. It
decompresses the SPXI package and compares every installed payload with the
current consumer artifacts; a stale copied resource fails closed.

Generate the physical checklist only from that passing report:

```text
SPXN_DEV port hardware-template packaging/spectranext/port.json \
  build/port-gates.json build/port-hardware.json
```

The capabilities derive the required cases. Every product installs and
launches. Configuration adds save, physical power-cycle reload and
update-preservation. Mutable storage adds save/load and power-cycle persistence.
Network defaults to a real two-instance session (`network_mode` omitted or
`"session"`). A network-enabled WiFi manager may instead declare
`"network_mode": "wifi-management"`: this requires physical `wifi-scan`,
`wifi-join` and `wifi-disconnect` cases in addition to installation and launch.
Check secured, open and manual joins, IPv4, failed credentials and cancellation
as part of that cartridge run. The mode never removes other capability cases
or the network host gate. Unknown modes and an explicit mode without network
capability fail closed. Both isolated acceptance and integrated `local-test`
reports derive the same cases, initially `PENDING`; mocks cannot satisfy them.
Clock use adds an authoritative-source check. Fill in the tested firmware and change
each result from `PENDING` to `PASS` only against the bound artifact set. The
firmware identity must start with `MAJOR.MINOR[.PATCH]`; its numeric prefix must
be at least the installer manifest's `minimum_firmware`. The generated report
also binds that declared minimum so it cannot be silently edited later.

After committing and pushing the exact tested state, create the handoff:

```text
SPXN_DEV port handoff packaging/spectranext/port.json \
  build/port-gates.json build/port-hardware.json build/port-handoff.json
```

Handoff fails unless the worktree is clean, all required hardware cases are
`PASS`, report commit and hashes still match, an upstream exists and local HEAD
equals `origin/<declared-branch>`. The local integration branch must also have a
configured upstream and match that tracking ref exactly; the check is local and
does not fetch. The output records origin, branch, base/head
commits, the SpectraNext authority commit, minimum/tested firmware, artifact
sizes/hashes and physical results.

The exact state transition is:

```text
request -> intake/check -> implement -> commit -> run -> hardware-template
             -> fill firmware + PASS on hardware -> push -> handoff
             -> fast-forward integration branch -> retire port branch
```

Do not reorder `commit`, `run`, hardware validation and `push`: the reports bind
the tested bytes to the exact consumer commit, while handoff proves that exact
commit is available remotely. Because the integration branch is an ancestor of
that commit, final integration is a fast-forward and does not create untested
merged bytes. The pipeline stops at the handoff: fast-forwarding the integration
branch and retiring its branch/worktree are explicit project-owned Git actions,
not automated or verified by `port handoff`. Retire the port branch only after
the project accepts and independently verifies that fast-forward.

### Stop rules

- No installer work starts before artwork and top/bottom placement exist. Use the
  generic compiler below; never fork or copy its runtime into a consumer.
- A diff touching protected product code is not a port. Split an independently
  authorized product bug into another branch/commit or repair the seam.
- No port-acceptance hardware cycle begins before `port run` succeeds and the
  preview is approved. Local maintenance testing instead requires `local-test`
  success and preview approval. One candidate has one version and artifact digest.
- Exercise persistence before higher-level network/gameplay behavior: install,
  configuration save, power-cycle load, update preservation, mutable files,
  then the real session.
- Change one causal axis per failed hardware gate. After two failed fixes for
  the same gate, stop editing, re-check the reproduction and compare the
  operation against the canonical driver/storage/installer contract.
- Keep one development server lease. Replacing served files does not justify a
  restart or remount when the transport already observes updates.
- Emulator success never substitutes for a binding cartridge result, and host
  mocks never prove flash persistence.
- Before a hardware cycle, run the emulated-ROM gates: they execute the exact
  installer image and the XFS seam against the documented jump table and assert
  registers, carry, mount point and paths. `driver/installer/harness_rom.asm`
  is the mock; `make -C driver installer-check` and `make -C driver
  adapter-check` run them. `python driver/installer/installer_harness.py
  <STEM>.INS --package <STEM>.PKG --package-name <STEM>.PKG` prints the call
  journal for one candidate.
- The XFS harness models path ancestry, directory entries and the documented
  ROM error bytes, but it is not a model of the cartridge's RAM/flash layers.
  Hardware remains the causal check for firmware storage behaviour.

### Local testing of an integrated target

The isolated lifecycle has a purpose: introduced by `d21d829`, it limits a new
port to its approved seam; `8c19764` additionally requires the integration base
to remain an ancestor and binds the exact command list, authority and artifact
bytes. `95d8bcd` pins the manifest on that base and rejects dirty platform
authority. Removing those checks from `run` or `handoff` would certify different
sources or a stale parallel product branch. They remain unchanged.

After integration, an authorized product fix is not a new port. From the
consumer root on `repository.base`, use:

```text
SPXN_DEV port local-test packaging/spectranext/port.json build/local-test.json
```

This command needs no consumer branch, worktree, commit or push. It accepts
dirty product sources (including protected product paths), but the manifest
must still match its committed integration-base copy. It preserves manifest
validation, required host/Classic/Spectranext and capability gates, command
deduplication/timeouts, the generic staged installer, resource validation,
firmware floor and artifact hashing. New direct consumer FuseX runners remain
forbidden. Platform authority must remain committed and clean.

The report must be an ignored path inside the consumer, not a tracked file or
declared artifact. The command fingerprints tracked and nonignored untracked
files, deletions and explicit installer inputs before and after the gates;
generated artifact paths, the installer output and preview are excluded from
the source fingerprint and checked as build outputs. Changed source fingerprints,
HEAD or platform authority abort report generation. Initialize submodules at
the commits pinned by the consumer HEAD. The report records each gitlink and
hashes its tracked files before and after the gates. Missing, dirty or mismatched
submodules, nested submodules and symlink inputs fail closed. Other ignored
files and undeclared external dependencies are outside the fingerprint. It does
not record edits reverted during execution.

The distinct `spectranext-local-test-1` report contains command results, source
and artifact hashes, TNFS instructions and hardware cases initially `PENDING`.
Approve the preview, exercise those bytes and record only observed results;
rebuilds invalidate prior observations. `hardware-template` and `handoff`
reject this report. A local success cannot replace the committed/pushed
evidence required for initial port acceptance. Do not promote a local report by
editing its schema. No Git mutation or publication is performed by `local-test`.

## What does not survive

| Existing dependency | On this cart | Cost |
| --- | --- | --- |
| esxDOS / divMMC `RST 8` file I/O | Edge-connector esxDOS is gone; the cart owns the connector. The firmware's eSXDOS `RST $08` compatibility layer maps a subset of calls to VFS but is unproven here and not a backend seam ([firmware 1.2](firmware-1.2.md#recheck-2026-10-29)) | Rewrite to VFS (`storage.md`); project policy |
| SD card as the data disk | XFS: RAM, flash, HTTP mount (`cart.md`) | Read-only data can be mounted; writes need XFS + commit |
| UART byte pipe + ESP-AT modem | Gone. No `AT+…`, no `+IPD`, no `CIPMODE` | Delete; the ROM does connect / send / recv |
| RX ring fed by polling a UART port | `POLLFD` then `RECV` | Ring can stay as the parser's buffer, fed by `RECV` |
| "one send writes the whole buffer" | `SEND` returns `0…len`, and `spxn_send()` passes at most 1024 bytes per call; zero is retried within a budget | Link `spxn_stream.c`, provide `spxn_send_idle()`, and call bounded `spxn_send_all()` |
| Blocking-free reads | `RECV` and `ACCEPT` block until their events occur | Poll before `RECV`; call `ACCEPT` only after `POLLCON`, at the product's wait-for-client point |
| SNTP over the modem (`AT+CIPSNTP*`) | No time syscall. Link `spxtime.c` + `spxudp.c` + `spxresolve.c` and call `spxtime_sntp()` before the session socket opens | Driver returns UTC; product supplies server, scratch, timeout, idle hook, result application, and any civil-time policy |
| esxDOS / NextZXOS RTC via `RST 8` | Same. No RTC is exposed to the Z80 | Same |
| Own NMI handler | Forbidden. Magic is their NMI | Treat NMI as a hard pause |
| 128K RAM banks | Assume unavailable (`memory.md`) | 48K budget only |
| Next hardware: NextRegs, Layer 2, sprites, Next UART, `.nex` | Not this machine (`identity.md`) | Not a port. A different product |
| Spectrum ROM calls while the cart is paged in | ROM is gone below `$4000` | `CALLBAS`, or keep the cart out |
| TLS on any port but 443, SSH | `spxtls_connect()` on 443; `spxtls_connect_port()` (`DE` = `$FFF0`) and `spxssh_connect()` (22, or `DE` = `$FFF1`) elsewhere, not yet hardware-proven | MQTT 8883 or IRC 6697 depends on that proof |

## What survives untouched

UI, rendering, input, fonts, game rules, line parsers, framing, and the
**wire protocol**. A port keeps talking to the same desktop clients and
the same brokers, so cross-play with existing builds is preserved. The
work is under the transport and storage seams, not in the product.

## Rules the backend adapter must keep

The driver (`driver.md`) owns one TCP connection and nothing else. The
family adapter absorbs items 1–4 and 9 so no session code changes; the
rest are properties the tree must already satisfy.

1. Complete TCP writes with `spxn_send_all()` or an equivalent bounded loop.
   Positive short sends advance; zero idles and retries, never means disconnect.
2. `poll` before `recv`. No `POLLIN`, no `recv`.
3. `POLLIN|POLLHUP` → drain first, then treat hangup. Do not `close`
   with data flagged.
4. Preserve listener and accepted descriptors separately. After `accept`, all
   data polling, receive, and send calls use the returned descriptor.
5. Every buffer — hostname, IPv4, payloads, file buffers — in Spectrum
   RAM `$4000+`, valid for the whole call, never in `$0000–$3FFF`.
6. Foreground only. No jump-table call from an ISR or from NMI. Not
   reentrant.
7. `IY` is preserved by the driver; the application keeps its own
   `IY` contract (SDCC `-iy` builds and the ROM IM1 ISR both care).
8. Sockets and files are not closed for you when the program returns
   to BASIC. Close them.
9. One driver-owned connection at a time. A listener plus its accepted
   connection are closed separately by the backend.
10. Destination 22 is rejected. Raw TCP also rejects 443; consumers that
    explicitly need TLS use `spxtls_connect(hostname)` and the normal stream
    calls after it succeeds. TLS on another port (`spxtls_connect_port()`)
    and SSH (`spxssh_connect()`) are not yet hardware-proven.
11. For JSON APIs, prefer `spxengine_call()` with a `jsonpath ...` operation
    over linking a Z80 JSON parser. Its input is an `N:path` file, or a path
    without a prefix in the current slot, and its output is a temporary file
    on RAM XFS.

## Storage migration recipe

1. Split the file layer into read-only assets and writable state.
2. Read-only assets (overlay atlas, font, help, data blobs): install them on
   XFS slot 0, or use the direct HTTP(S) launch recipe below. Direct launch
   requires explicit resource lifetime management, not just replacing ROM calls.
3. Writable state (config, saved games): XFS RAM layer, then commit.
   Never on an HTTP mount. If the first write or close fails, unlink the new
   RAM-layer path before returning the error; otherwise a retry can mistake an
   uncommitted partial file for an existing durable file and skip its commit.
4. Replace `RST 8` wrappers one for one with `OPEN` / `READ` /
   `WRITE` / `VCLOSE`. Keep the parameter-passing-through-globals
   style if the port already uses it; it survives paging fine.
5. Directory browsing is `OPENDIR` / `READDIR` / `CLOSEDIR`, not an
   esxDOS 8.3 directory entry. Any file-picker UI that parses esxDOS
   entries needs a new row formatter.
6. Budget four open handles, total, files and directories together.
7. **Pin the slot.** Every open resolves against whatever slot is
   current, which the user or a boot program can change. Select the
   application's slot explicitly (`spxf_select_slot()` over
   `SETMOUNTPOINT`, `$3EE7`) instead of trusting the current one. A compact
   compatibility adapter may pin before every path lookup. This is the same
   trap that sends a `%save` to a TNFS server instead of the cart, seen from
   inside a program. For direct launch, first open all remote assets on the
   inherited launch mount; subsequent local path operations may select slot 0.

### Direct HTTP(S) launch without installation

Use this optional product mode when read-only assets fit the controller's
memory and the four-handle budget. The source must be available at each launch;
an installed package remains the option for launching without that source.
This recipe does not change the existing port or installer acceptance gates.
A self-contained TAP needs only the remote launcher; retain descriptors only
for files the application actually reads during its session.

The [vendor HTTP(S) filesystem documentation](https://docs.spectranext.net/filesystem/https-fs)
places downloads at OPEN. Repeated physical OPEN/CLOSE therefore costs network
access. Retaining the descriptor lets runtime READ/SEEK reuse the open resource;
the cartridge server-off test is recorded in
[status](status.md#direct-http-launch-and-local-persistence-2026-10-02).
Do not generalize that result to TNFS or add an application cache, RAM-XFS copy,
HTTP client, or `spxtls` dependency: HTTPS mounts already own their transport.

For an existing compact `esx_*` consumer:

1. Link the canonical adapter and define `SPXN_XFS_KEEP_HANDLES` when assembling
   it (`-Ca-DSPXN_XFS_KEEP_HANDLES` through z88dk). Preserve its required state
   and scratch bindings. Use a driver revision containing the optional API and
   `spxn_xfs_close_active` (both present in `3c28e9b`); see the exact signatures,
   return values and failure rules in
   [retained resources](storage.md#retained-read-only-resources).
2. Detect the cartridge and initialize the adapter once. Before configuration,
   directory lookups, any slot-0 path operation, or opening the network session,
   call `spxn_xfs_open_keep("APP.OVL")` and the equivalent for each immutable
   resource. Use paths relative to the inherited launch mount; do not assume
   that the launcher chose slot 2 or 3. Each nonzero result is an encoded
   `fd+1`; keep it in consumer-owned storage for the session.
3. Change only the asset open/close boundaries. Before each logical asset
   read, require `spxn_xfs_use_keep(id) == 1`, then explicitly seek to the
   required offset (zero when replacing an ordinary reopen). Binding does not
   rewind. Reuse the existing READ/SEEK, exact-length and format checks.
   Ordinary close detaches the borrowed descriptor; it must not physically
   release the retained resource after each overlay or data read.
4. Keep configuration, bookmarks and saved games on local slot 0 using the
   existing durable-write transaction and unchanged formats. A logical asset
   read after a local save rebinds its retained descriptor; it does not reopen
   the remote filename. No mount-variable scraping or remount is needed.
5. On partial startup failure or actual application exit, call
   `spxn_xfs_close_active()` even if `esx_handle` is zero, then attempt
   `spxn_xfs_release_keep(id)` for every acquired ID. Clear each ID after
   the call, whatever it returns: the ROM has already released the descriptor.
   Report a nonzero result, but never release that ID again. Initialization is
   not cleanup. A network disconnect alone does not
   end the lifetime of resources still needed by the running application.

Native `spxf_*` consumers already receive independent descriptors: keep their
read-only descriptors open and use native READ/SEEK/CLOSE consistently, selecting
slot 0 explicitly for local path operations. Do not add the compact adapter or
mix its encoded IDs with native fds. The two surfaces do not share accounting.

Count retained assets, transient files/directories and any ROM-owned tape or
loader descriptor together: **at most four**. Two assets plus one transient
handle leave only one for the loader. The optional adapter adds no BSS; the
consumer stores one byte per retained ID. It does not remove the controller's
memory limit or the per-call cartridge I/O cost. Measure larger asset sets on
hardware; consolidate compatible assets in an atlas or retain the installed
model when the budget cannot be met. Do not unmount while descriptors are live.

Build the direct resource from the consumer root with the same installer
manifest the installed resource uses; nothing else is declared:

```
<SpectraNext>/tools/dev direct packaging/spectranext/installer.json
```

The default output is `build/spectranext-direct/` (`--output` selects another
new or empty directory; `--preview PNG` renders the loading screen). The
command stages, verifies and reports:

- remote `boot.zx`: the canonical compact tape launcher
  (`%tapein"APP.TAP":LOAD ""`, autostart, inherited mount). `build_local_launcher`
  selects slot 0 and is therefore never the direct remote entry point;
- the launch TAP with the header compaction of the declared launch mode and the
  installer loading screen (`screen.source`, without the installer status
  panel) appended as a SCREEN$ block. Its one-line z88dk loader becomes
  `CLEAR n: BORDER 0: LOAD ""CODE: LOAD ""SCREEN$: PAUSE 100: RANDOMIZE USR m`,
  so the picture covers the ROM's `Bytes:` line and any key skips the pause.
  The CODE block stays byte-identical. Only the canonical
  `CLEAR n: LOAD ""CODE: RANDOMIZE USR m` loader is rewritten; another loader
  or a `direct-code` launch fails closed instead of being silently replaced;
- every other declared file (OVL, DAT) unchanged, plus `index.txt`,
  `package.json`, `index.html` and `.nojekyll` from `tools/package_resource.py`.
  No installed `APP.ZX`, SPXI package or version marker is included.

Publish a coherent, versioned directory only through the authorized release
process, separately from the installer resource. HTTP is for LAN tests; the
public resource uses HTTPS. Keep remote `boot.zx` out of the owner's local
slot-0 autoboot file. Do not hand-encode BASIC or copy the installer.

Validate each consumer independently; another product's PASS is not inherited:

1. Run its build/memory/overlay and storage gates. Check partial OPEN failure,
   failed bind/seek/close, repeated resource use across local saves, and cleanup.
2. From the consumer root, serve the staged resource with
   `<SpectraNext>/tools/dev http --root build/spectranext-direct --port 8000`;
   a packaged resource is served byte for byte, listing included. Record the
   firmware, source revisions, payload hashes and access log. On the cartridge,
   use the printed URL in `%mount 3,"http://<host>:8000/"`, then `%fs 3` and
   `%load "boot.zx"`. Use an available slot; do not unmount live handles.
3. Require direct startup and one download per retained asset. Stop only the
   HTTP server and verify it is unreachable. Without resetting the cartridge
   or disabling its network, repeatedly load all relevant overlays/data while
   exercising the application's live network session and local state screens.
4. Restore the same HTTP resource. Save a recognizable setting and a disposable
   bookmark or game save, wait for successful completion, then power-cycle
   normally and reload from HTTP. Check those local values survived. Repeat
   with an update and deletion to catch stale persistent state. Asset downloads
   after a power cycle are expected; retained resource data is session-only.
   Before the first run, confirm slot 0 holds no `APP.OVL`/`APP.DAT` from an
   earlier installation: a retained open that runs after a slot-0 operation
   resolves on slot 0 and would load the stale local copy without error.
5. Repeat direct launch over the intended HTTPS endpoint and exercise failure
   recovery and installed-launch compatibility. Follow the hardware procedure
   in [toolchain](toolchain.md#hardware-safety); record only observed results.

### Multi-file applications (TAP + OVL + DAT)

A multi-file product may ship a loader, overlay atlas and data files. Delivery
is independent of those project-specific names and sizes: declared inputs are
packaged by the generic installer, while the selected mount determines where
they live at run time.

| Model | Where OVL/DAT live | Cost |
| --- | --- | --- |
| Reopening remote assets | On the selected network mount | Each physical HTTP(S) OPEN downloads again; expensive when repeated for every overlay |
| Direct launch with retained assets | HTTP(S), inherited launch mount | Download once per asset at startup; keep descriptors for READ/SEEK, writable state on slot 0. Requires controller memory and handle budget |
| Standalone | Committed to XFS flash, slot 0 | Local opens, no host, no network. What the SD card does today |

Installing to flash without USB: paths carry no slot prefix and `%cp` is
not documented across slots. Do not alternate a network-backed source handle
and an XFS destination handle: hardware stalled inside the cart before the
next TNFS request after several successful `READ`/`WRITE` pairs. Closing the
TNFS handle before writing one XFS file was not sufficient either: the next
TNFS `OPEN` timed out before any request reached the server.

An automatic installer therefore uses two strict phases and never returns to
the network after its first XFS operation:

1. open the package on the resource mount, reserve one cartridge SRAM page
   per started 4 KiB of it from the ROM allocator, read it whole into those
   pages and close it;
2. compute the package CRC in place, one mapped SRAM page at a time (Page A
   is mapped during these CRC passes), so a page that did not keep its bytes
   fails here, then check the header, every table record and every block
   header, all before any XFS call;
3. expand each entry block by block, appending each block to a distinct
   reserved replace temporary (`SPXI.TMP`), then close, commit that
   temporary once, and verify its exact size (`LSEEK_END` DEHL) plus CRC
   **before** `RENAME` over the final path (existing destination included;
   Q13). Do not `O_TRUNC` the final path and never probe EOF with an extra
   `READ` (carry on hardware, Q11). `SPXI.TMP` is reserved and must not
   appear as a package entry. The installer first probes it with `OPEN`
   `O_RDONLY`. On `ENOENT` it creates it with `OPEN $0302` and one `CHMOD`;
   any other `OPEN` error fails. An existing `SPXI.TMP` is closed and
   `UNLINK`ed; success also leads to `OPEN $0302` and one `CHMOD`. Any carry
   from that `UNLINK` means a committed leftover, since its byte is the
   caller's page A, not an errno (`storage.md`): `OPEN` it with
   `O_WRONLY|O_TRUNC` (`$0202`), skip the second `CHMOD`, verify, and
   `RENAME`. Cleanup `UNLINK` of a committed replace temporary also fails and
   leaves the leftover for this retry path. After `RENAME` one `CHMOD`
   commits the published name and any carry from it is accepted: a name that
   replaced a flash-backed entry is already durable, and its bytes were
   verified before `RENAME`;
4. release every SRAM page on success and on failure.

In the default build no copy of the package is ever written to XFS, so the
only local writes are the installed files themselves. SPXI v1 staged the
package in high RAM, wrote it to a product temporary on XFS and read each
entry back; that capped both the package (48,128 bytes) and each expanded file
(37,470 bytes) and doubled the flash traffic.

The opt-in `--controller-fetch` build of `tools/build_installer.py` (firmware
1.4, not hardware-proven) replaces the Z80 network reads of step 1. It
reserves the pages, has the controller `cp` the package from the resource
mount to `/SPXI.PKG` on its RAM XFS, loads that copy with one operation 8 per
page, then `rm`s it whether or not the load succeeded, and continues with
step 2. That temporary is the one package copy on XFS; it is removed before
any installed file is written.

The raw TAP/OVL/DAT set may exceed the Spectrum RAM left above the installer.
Each entry is therefore stored as independently compressed ZX0 blocks of at
most 32 KiB, the reach of a ZX0 offset, so splitting costs no compression. The
installer RAM map is fixed:

| Range | Use |
| --- | --- |
| `$6000..$6FFF` | installer image (code and data) |
| `$7000..$71FF` | header and table copy |
| `$7200..$73FF` | CRC-16 lookup table, built at start |
| `$7400..$FFFF` | 1 KiB network bounce buffer, then the block output window |

A block's packed bytes are copied from SRAM so that they end at `$FFFF` and
expand in place to `$7400`; the builder replays that expansion byte for byte
and the runtime rejects any block whose raw size plus in-place delta exceeds
the 35,840-byte window. Files and the package use 24-bit sizes. The package is
limited only by staging: 23 pages (94,208 bytes), all of the developer SRAM
the allocator manages. The runtime obtains pages with `RESERVEPAGE` under a
non-zero owner tag and never assumes that developer pages are free,
contiguous or tagged by someone else; if the allocator cannot supply every
page, the installer closes the package and stops with `ERROR P FD`. Page A is
mapped only for bounded copies and the in-place CRC passes, each between a
matched `PUSHPAGEA`/`POPPAGEA` pair in one stack frame (`memory.md`). ROM file I/O still uses Spectrum RAM as
required by the VFS ABI. Package bytes never enter `$4000..$5AFF`, so the
supplied 6912-byte SCR remains visible and unchanged except for the configured
two-row status panel. No compressed screen copy is embedded in `.INS`. A
manual one-file transfer can still stage bytes directly through RAM:

```
%fs 3
%aload "APP.OVL" CODE 24576
%fs 0
%asave "APP.OVL" CODE 24576,16384
%chmod "APP.OVL", 32768
```

Failures render `ERROR <stage> <code>`. Stage `P` is download and package
validation, `V` the check of an existing installation and `I` the local
transaction. Codes below `$24` are Spectranet ROM errno bytes, `FE` a failed
integrity or structure check, `FD` too few free SRAM pages and `01` a file that
failed its post-write verification. A failed `RENAME` or temporary-commit
`CHMOD` in stage `I` shows the caller's page-A number, not an errno
(`storage.md`). In the
`--controller-fetch` build `P 03` means a `cp`, operation 8 or `rm` failure,
and a short controller copy is `P FE`. Before its first ROM call the installer
disarms the programmable trap (`DISABLETRAP`, `$3E7B`), which an earlier `%tapein` in the
same session leaves armed (`memory.md`); the product's own `%tapein` launch
arms it again.

The installer exposes user work, not ROM calls. Its initial status is the exact
uppercase `<STEM> <VERSION>` identity generated from the manifest; it remains
visible through package download and validation instead of a generic
`PREPARING` message, while the bar advances with each staged SRAM page up to
two fifths of its span, also in the `--controller-fetch` build. `INSTALLING` advances by cumulative raw bytes published
and verified; `READY` is rendered only after the SRAM pages are released, with
a full bar held briefly before launch. Internal `OPEN`, `CHMOD`, `RENAME` and cleanup calls never create
transient status messages. The product cannot launch unless all final entries
pass their post-write size/integrity checks.
The generated SPXV marker remains the final entry, so a stale TAP, overlay atlas
or data file stops the transaction before its completion receipt is written.

## Delivery

Use the [delivery guide](delivery.md) to build an SPXI package, publish an
HTTPS resource or prepare a USB installation. Use the [direct launch
recipe](#direct-https-launch-without-installation) when the application
loads its assets from the server at startup.

## Readiness checklist

A tree is ready for a Spectranext build when all of these are true:

- [ ] Classic 48K build exists and fits without 128K banks
- [ ] Resident image and all buffers live at `$4000+`
- [ ] Network calls go through one seam (a header, not scattered calls)
      so a backend can replace it whole
- [ ] The protocol tolerates short sends and byte-at-a-time arrival
- [ ] File I/O is behind one seam and the read-only / writable split
      is known
- [ ] The compatibility adapter's 256-byte directory scratch is disjoint from
      live state, or its linked preserve range and backup are checked against
      the consumer memory map; both `esx_readdir()` and `esx_freplace()` are
      covered
- [ ] Published `boot.zx` remains remote; the slot-0 loader is product-named
- [ ] Resource staging generates `index.txt` and a versioned, hashed
      `package.json` from the exact hardware-tested artifacts
- [ ] The published HTTPS root itself returns HTTP 200, serves `boot.zx`,
      `index.txt` and `package.json`, then is submitted through the official
      Resource Index form (canonical URL, not a typing alias)
- [ ] Resource and USB installs produce the same slot-0 layout and preserve
      `/CFG/APP.CFG` during updates
- [ ] No absolute-time requirement, or a fallback exists
- [ ] No own NMI handler, no ISR-time network or file calls
- [ ] Plaintext port on the peer side, or explicit hostname-based TLS on 443

## Consumer-tree boundary

Consumer seams are product-family specific; reusable network, UDP, time and
native VFS mechanisms stay in this repository. Assess each tree's actual seam
before integration: do not assume a compatibility adapter, memory map, or
Next artifact applies to another product. Integration order and the strict
limits on edits inside a consumer tree are normative in `driver.md`; no tree
gets its own copy of `spxn_*`.

## Closed binding measurements

The 2026-08-18 Windows-hosted register proof answered the inbound register
question. During one real handshake, the listener's bank changed from
`MR=21 IR=00 SR=14` to `MR=21 IR=01 SR=17`; the fd map remained
`14 20 15 80 80`. The transition is not missing and there is no invisible
child socket in that run. The subsequent clean Q→R proof recorded listener fd
`$16`, accepted fd `$17`, POLLIN, RECV `Q`, and SEND `R`; ROM `ACCEPT` and the
accepted data path are supported.

## Open questions

Close these before a port depends on them. Each one is a hardware
measurement or an SDK read, not a guess.

| # | Question | Blocks |
| --- | --- | --- |
| 1 | `VPOLL` registers | Asynchronous file polling |
| 2 | Does `STAT` report a real `STAT_MTIME` on a file the cart just created? (probe: create on XFS RAM, `stat`, compare) | Whether wall-clock time is readable without a socket. **Answered so far:** no syscall, no `%` command, no port, no jump-table entry reports time; the portable fallback is `spxtime_sntp()` over UDP/123. TLS CA checking implies the controller itself has a clock |
| 3 | `SEND` / `RECV` throughput, latency, and max bytes per call | Game loop budget, scroll rate, chunk sizes |
| 4 | Does host `$7FFD` banking work after cart init? (`memory.md`) | Whether a port may exceed 48K |
| 5 | What Magic / NMI restores on return (registers, screen, paging) | Whether a paused app resumes correctly |
| 6 | Exact concurrent socket count | Listener + connection, or MQTT + direct |
| 7 | Closed 2026-08-19: `spectranext_enginecall()` is `$3EF0` op 6, `HL`/`DE` = input/output **paths**, `BC` = argv string (`cart.md`) | JSON work can move off the Z80, at the cost of a VFS round trip |
| 8 | Closed: `OPEN` receives full flags in `DE` and mode in `BC` (`storage.md`) | Creating files is bound |
| 9 | Closed 2026-08-21: directory commit persists a directory created by `MKDIR`; committing a new child also persists its new parent | Durable `/CFG` for packaged applications is hardware-proven |

`RENAME` is closed: `spxf_rename()` is public in driver 0.7.0 and passes on the
platform-minimum firmware `0.9-6fc153a3`. Stable 0.8 is outside the support
matrix rather than a compatibility branch.
