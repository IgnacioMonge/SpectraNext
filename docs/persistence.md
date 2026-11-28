# XFS persistence tests

Use MOUNTS persistence to reproduce the replacement of `/MTS_B`. Use Q15
to compare overwrite, deletion, update and rename behavior on a specific
firmware build. Record the firmware, cartridge revision and power setup
with the result.

## MOUNTS replacement across two boots

Build the TAP from the repository root and publish it with the
[TNFS workflow](toolchain.md#tnfs-normal-hardware-transport).

```sh
make -C driver mount-persistence-proof
tools/dev deploy driver/build/mount-persistence-proof.tap --name MTSPWR.tap
```

The TAP uses local XFS slot 0 and reserves `/MTS_B`, `/MTS_PT` and
`/MTS_PWR` for the test. Start with the last two paths absent. The
preparation phase accepts an absent `/MTS_B` or an earlier test value
of `LOCAL` or `ATOM`. It replaces that value as part of the test.

1. Load `MTSPWR.tap` with `%tapein "MTSPWR.tap"` and `LOAD ""`. Press **1**.
   Require `OK /MTS_B READ 5 LOCAL` followed by `OK /MTS_B READ 4 ATOM`.
2. When the TAP prints `READY MTS PERSIST 1/2` and `POWER OFF SPECTRUM`,
   switch off. For an onboard-flash test, use the cartridge without USB
   storage and switch off any independent cartridge power supply too.
   Keep the cartridge and cables attached. Follow the
   [hardware safety instructions](toolchain.md#hardware-safety).
3. Power on, mount the TNFS source again if needed, and load the same TAP.
   Press **2**. Require `OK /MTS_B READ 4 ATOM` and
   `PASS MTS PERSIST 2/2`. This phase only reads the test files.

[Physical result and TAP hash](status.md#mounts-persistence-on-cartridge-2026-11-28)

## Q15 layered storage

Firmware 1.1 changes where writes to an existing committed name go. This proof
records behavior without choosing a production commit policy from an error byte.
Earlier hardware acceptance remains scoped to its recorded firmware.

### Build and checks

From `driver/`:

```sh
make persistence-check
make persistence-proof
```

The first target tests the proof's verdicts with explicit legacy and RAM-overlay
models: short transfers, commit failures, corrupt records, stale paths, directory
errors, over-counts and data lost between simulated boots. The second also builds
`driver/build/persistence-proof.tap` with the real `spxf.c`, standalone
`spxf_replace.asm`, ROM bridge and console output. It links neither TCP nor
experimental `STAT`. These checks validate the proof, not cartridge durability.

### Reproduce the emulator result

From the repository root, start a new FuseX process for each phase, keeping
the private XFS directory for the duration of this one command:

```sh
tools/dev fusex-test driver/build/persistence-proof.tap --expect "SETUP XFS Q15 1/3" --next-boot "OBSERVED XFS Q15 2/3" --next-boot "PASS XFS Q15 3/3"
```

On the Windows release `1.10.1-fusex-0.3` (stable ROM `1.5-540277fd`), boot
1 completed. Boot 2 read the committed setup files, overwrote and unlinked
the shadow, then reported `FAIL XFS Q15 / SHADOW VIEW ERR 2`. Its host-file
XFS did not expose the previous contents on reopening that path. The Windows
file engine returns success from `fs_chmod()` without saving another copy.
The runner stops at the failed phase. [FuseX file engine](https://github.com/speccytools/fusex/blob/1.10.1-fusex-0.3/peripherals/fs/xfs_fs.c#L736-L744).

### Physical procedure

Use local XFS in slot 0 with **USB storage ejected** and the normal `xfs://ram/`
mount. The TAP cannot identify the storage layer or verify that USB is absent.
Record board revision, exact firmware build, TAP hash and USB state separately.

The TAP owns only these root paths, preserving its evidence after every result:

```text
/q15-over     /q15-shadow   /q15-update   /q15-atomic
/q15-temp     /q15-armed    /q15-running  /q15-done
```

A fresh sequence requires all eight names absent. Partial setup or interrupted
exercise is rejected; preserve files/output for diagnosis. Building does not
run the TAP or change cartridge storage.

1. Run the TAP. Require `SETUP XFS Q15 1/3`: four `ABCDEF` files and an immutable
   armed marker were created, committed and read back with exact lengths.
2. Physically power-cycle the Spectrum, leaving the cartridge connection and
   USB-C arrangement unchanged, then run the same TAP. It requires committed
   setup data to survive and persists a separate running marker before changing
   test files. Require `OBSERVED XFS Q15 2/3` and save both observation lines.
3. Physically power-cycle again and run the same TAP. `PASS XFS Q15 3/3` requires
   intact immutable markers, a checksummed result record, exact expected bytes
   and lengths, and no temporary. This final phase only reads files.

Save all three outputs. A repeated final PASS is not a fresh acceptance. No
result proves behavior during a power cut inside a ROM call; emulator runs do
not replace physical cycles.

### Cases and interpretation

| Case | Phase 2 | Required after the next power cycle |
| --- | --- | --- |
| Overwrite committed name | `WRONLY|CREAT|TRUNC`, write complete NEW, close, attempt commit | Exact NEW, including when commit reported EIO |
| Shadow deletion | Write NEW over committed OLD, close, unlink without commit | Successful unlink reveals exact OLD; recorded EIO leaves exact NEW |
| Non-creating update | `WRONLY`, seek to 2, write `xy`, close, attempt commit | Exact `ABxyEF`; observed OPEN ENOENT/EIO must leave exact OLD |
| Native atomic replacement | `spxf_replace_atomic()` commits a new temp then renames over OLD | Exact NEW, temp absent; no destination commit masks volatile publication |

`OVER COMMIT`, `SHADOW UNLINK`, `UPDATE OPEN` and `COMMIT` report decimal ROM
errno: zero = success, 2 = ENOENT, 3 = EIO, 255 = update not opened/no commit
attempted. EIO is an observation only in these specified cases, never a generic
“already persistent” result. Phase 3 must still verify the expected bytes.
Other errors, malformed results and mismatched data fail the sequence.

The cartridge run on 2026-11-27 recorded `0 / 0 / 0 / 3`. The final
read-only phase verified `ABxyEF` after the update commit returned EIO and
printed `PASS XFS Q15 3/3`. [Hardware record and TAP hash](status.md#q15-persistence-on-cartridge-2026-11-27).

The legacy test model produces `3 / 3 / 0 / 3`; the overlay model produces
`0 / 0 / 2 / 255`. These are model outcomes, not firmware IDs or runtime layer
detection. A non-creating write need not copy a flash file into the writable
layer; the compact adapter's existing-path `O_TRUNC` needs renewed 1.1 acceptance.

## Automatic layer selection remains pending

The [official overlay documentation](https://docs.spectranext.net/filesystem/overlayed-filesystem)
defines RAM=0, flash=1, system=2 and USB=3. Internal metadata does not bind a
Z80 ABI. At pinned FuseX revision `30a3af3a`,
[`xfs_handle_stat()`](https://github.com/speccytools/fusex/blob/30a3af3a6dd158bad04a5339e6f43d0e71d5e133/peripherals/fs/xfs.c)
serializes mode/uid/gid/size/timestamps and two empty strings, discarding
`info.storage`; the directory tail also omits storage. SDK 0.1.3 exposes no
separate bounded layer query. `S_IFREG`/bit 15 is not a layer result. Enabling
experimental `spxf_stat()` cannot supply that missing distinction there.

Production commit/error behavior therefore stays unchanged. Automatic policy
needs a vendor-bound query or another physically validated contract. USB
persistence/ejection and copying USB files to onboard flash need a separate
proof; Q15 cannot certify those operations.
