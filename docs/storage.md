# Storage (VFS)

Sockets are `sockets.md`. This is the file side of the same jump table.
This backend uses Spectranext VFS for persistence; it does not directly call
esxDOS or require an SD card (`identity.md`). Firmware 1.1 can expose optional
USB storage and a DivMMC SD card through VFS. XFS layers and mount slots are
`cart.md`; the ROM calls are here.

**Version boundary:** the persistence recipes below retain their recorded
0.9/1.0 acceptance. The current 1.1 overlay documentation specifies
USB > RAM > flash > ROMFS and writes replacements into USB/RAM. In particular,
an existing committed name no longer proves that its next write reaches flash.
Revalidate overwrite/commit/rename and power-cycle cases before claiming 1.1
durability; [details and required cases](firmware-1.1.md#storage-requires-renewed-acceptance).
The [Q15 three-boot proof](persistence.md) prepares those no-USB cases using
separate immutable markers, without changing production commit policy.

## Trap: three handle namespaces, all 8-bit in A

| Handle | Opened by | Closed by |
| --- | --- | --- |
| socket fd | `SOCKET` `$3E00` | `CLOSE` `$3E03` |
| file fd | `OPEN` `$3EB1` | `VCLOSE` `$3ED2` |
| dir handle | `OPENDIR` `$3EAE` | `CLOSEDIR` `$3EDB` |

Same register, same width, different namespace. `CLOSE` on a file fd or
`VCLOSE` on a socket fd is a bug the ROM cannot catch. A port that
mixes UART code and esxDOS code into one driver must keep the two
handle stores separate. Namespace is part of identity: a file fd and a
directory handle may carry the same byte and must still be tracked as distinct
`(handle, kind)` pairs.

## Calls

Addresses from `spectranet.inc`. Registers from `rom/vfsinterface.txt`.
Carry set = error, code in `A`. Invoke through `HLCALL` (`$3FFA`), or
`IXCALL` (`$3FFD`) for the `IX`-argument calls, as in `sockets.md`.

Relevant `include/errno.inc` values are `$02` `ENOENT`, `$0B` `EEXIST`, `$15`
`ENAMETOOLONG`, `$21` end-of-directory and `$23` filesystem not mounted. These
are Spectranet ROM values, not the host C library's errno numbers. A diagnostic
must snapshot the byte from the call being diagnosed; an older carry byte is
not evidence about a later call. On firmware `0.9-6fc153a3`, `UNLINK` of a
missing `/`-absolute path returns carry with `$03`, not `ENOENT` `$02`; `OPEN`
of that same missing path is still `ENOENT`. A flash-backed existing path also
rejects `UNLINK` with `$03`. That byte was recorded as `EIO`. In
`1.4-5217bab9` a failed `UNLINK`, `MKDIR`, `RMDIR`, `RENAME`, `CHMOD`, `CHDIR`
or `GETCWD` leaves through page `$0B` `$20BE`, which reloads the caller's
page-A number into `A` instead of an errno; page 3 is in page A after reset,
so the `$03` observed on `0.9-6fc153a3` is consistent with that mechanism,
although that build was not disassembled. Decide those seven calls by carry
alone. `OPEN`, `READ`, `WRITE`, `STAT` and
`MOUNT` translate a real errno. `spxf_replace_atomic()` treats any carry from
its initial `UNLINK` as “temp absent” and lets the following `OPEN` report the
real error. It clears `spxn_rom_error()` after that `UNLINK`, so a successful
replace leaves 0 and a ROM failure leaves the failing step's byte across
cleanup. A locally rejected argument returns `SPXN_EINVAL` before dispatch
and leaves the previous ROM diagnostic in place.

| Call | Addr | In | Out (carry clear) |
| --- | --- | --- | --- |
| `MOUNT` | `$3EA8` | `IX` → 10-byte mount struct, `A` = slot 0–3 | Z and C reset. Z set, C reset = protocol unknown |
| `UMOUNT` | `$3EAB` | `A` = slot | — |
| `OPENDIR` | `$3EAE` | `HL` = path | `A` = dir handle |
| `OPEN` | `$3EB1` | `HL` = path, `DE` = flags, `BC` = mode | `A` = file fd |
| `UNLINK` | `$3EB4` | `HL` = path | — |
| `MKDIR` | `$3EB7` | `HL` = path | — |
| `RMDIR` | `$3EBA` | `HL` = path | — |
| `SIZE` | `$3EBD` | `A` = mount slot on reviewed 1.6 and 2.0 ABIs | total KiB in DEHL |
| `FREE` | `$3EC0` | `A` = mount slot on reviewed 1.6 and 2.0 ABIs | free KiB in DEHL |
| `STAT` | `$3EC3` | `HL` = path, `DE` = result buffer | struct at `(DE)`; fixed fields end at offset 22 and strings follow |
| `CHMOD` | `$3EC6` | `HL` = path, `DE` = file mode | — |
| `READ` | `$3EC9` | `A` = fd, **`DE`** = buffer, `BC` = max | `BC` = bytes read |
| `WRITE` | `$3ECC` | `A` = fd, **`HL`** = buffer, `BC` = len | `BC` = bytes written |
| `LSEEK` | `$3ECF` | `A` = fd, `C` = `SEEK_SET`/`CUR`/`END`, signed offset in `DEHL` | resulting position in `DEHL` |
| `VCLOSE` | `$3ED2` | `A` = fd | — |
| `VPOLL` | `$3ED5` | **unverified** | — |
| `READDIR` | `$3ED8` | `A` = dir handle, `DE` = 256-byte buffer | NUL filename at `(DE)` |
| `READDIR` cursor | `$3ED8` | `A` = dir, `DE` = 0, `HL` = four-byte cookie, `C` = 0 tell / 1 seek | carry clear on success |
| `CLOSEDIR` | `$3EDB` | `A` = dir handle | — |
| `CHDIR` | `$3EDE` | `HL` = path | — |
| `GETCWD` | `$3EE1` | `DE` = buffer | NUL path at `(DE)` |
| `RENAME` | `$3EE4` | `HL` = source, `DE` = destination | needs fixed ROM/firmware; see below |
| `SETMOUNTPOINT` | `$3EE7` | `A` = slot 0-3 | current slot stored in `$3F6F` |
| `FREEMOUNTPOINT` | `$3EEA` | — (**unverified**) | — |
| `RESALLOC` | `$3EED` | — (**unverified**) | — |

`READ` takes the buffer in `DE`; `WRITE` takes it in `HL`. Not a typo.
A shim that passes one pointer to both is wrong on one of them.

`RMDIR` is bound by the canonical ROM wrapper and the XFS command
implementation. The canonical `RENAME` ABI is also clear, and the controller
implements command 15. Stable 0.8 nevertheless misbinds its module vector:
public `$3EE4` reaches module vector `$205C`, which jumps to `$27B9`, the
previous handler's epilogue. The actual command-15 marshalling body starts at
`$27C9` and is unreachable through the public jump table. A stable-0.8 FuseX proof therefore
created, wrote and closed its source successfully, then received carry from
`RENAME`. Platform-minimum firmware `0.9-6fc153a3` fixes the public path: the physical proof
created a source, renamed it, verified the source absent and the destination
present. The portable `spxf_rename()` always uses public `$3EE4`. Stable 0.8 is
not a supported platform target; the driver never calls its private module
address.

On firmware 1.5 both capacity vectors enter the path dispatcher. On the
reviewed 1.6 beta they enter the mount dispatcher directly with the slot in A
at `$0D68`. The reviewed 2.0 and 2.1 builds use `$0D8A`.
`spxf_space()` checks the live vector and slot-dispatch instructions before
the call and returns `SPXN_ENOTSUP` for an unknown layout. Local RAM and USB
provide counters. The provider decides which backing store an overlay reports.
TNFS on those builds returns an error. No slot change is required.

`LSEEK` uses `C=0/1/2` for `SEEK_SET`/`SEEK_CUR`/`SEEK_END`. Its
32-bit signed input is `DEHL`, and platform-minimum firmware `0.9-6fc153a3`
returns the successful resulting position in `DEHL`; the hardware proof sought
to byte 2, reported `0000:0002`, then read the expected `C`. The call is also
bound by the canonical ROM image: XFS module page `$0C` vectors `$2037` to `$24F1`,
whose handler marshals those registers into `XFS_CMD_LSEEK` (`$10`). The local
XFS task/emulator implementation dispatches that command and implements all
three origins. Physical-controller execution is closed by the proof above.

`$3EF0` (`SPECTRANEXT`, `cart.md`) is the slot after `RESALLOC`. Both
tables come from the same jump table; nothing sits between them.

## `OPEN` flags and modes

`DE` = flags and `BC` = mode, both complete 16-bit POSIX-shaped words
(`fcntl.inc`). The ROM source and the hardware write proof agree on this
encoding.

```
O_RDONLY  0x0001    O_EXEC    0x0004    O_CREAT  0x0100
O_WRONLY  0x0002    O_APPEND  0x0008    O_TRUNC  0x0200
O_RDWR    0x0003    O_ACCMODE 0x0003    O_EXCL   0x0400
```

`O_CREAT` / `O_TRUNC` / `O_EXCL` therefore travel intact in `DE`. Do not use
`O_EXCL` to distinguish new from existing paths: the physical RP2350 XFS
accepted an exclusive create on an existing path on 2026-08-25. The
`1.4-5217bab9` RP2350 `OPEN` (`0x1004BA92`–`0x1004BB24`) ignores `O_EXCL`,
and `O_TRUNC` alone also creates: `$0202` behaves as `$0302`.

The compatibility seam exposes `esx_freplace`. It scans the parent directory
for the basename, rather than probing a missing child with `OPEN`. If present,
it opens the target once with `O_WRONLY|O_TRUNC` and reports existing through
`esx_result=1`. If absent below a non-root parent, it closes the scan and issues
`MKDIR` on that already-valid parent before opening the child once with
`O_WRONLY|O_CREAT|O_TRUNC`; `esx_result=0` reports new. Reissuing `MKDIR`
materializes the writable RAM view of a directory that was visible only from
flash. `EEXIST` is harmless when the RAM view already exists; the following
child `OPEN` is authoritative. That path truncates `OLD` before `NEW` is
complete. Native consumers that must keep `OLD` until `NEW` is closed and
committed call `spxf_replace_atomic()` instead. The compact adapter has no
`_esx_replace_atomic`: its fastcall ABI carries one path in `HL`, owns one
handle, and has no caller-owned temp slot without new globals.
For a slash-free relative path, the adapter obtains `GETCWD` and scans that
directory; the subsequent relative `OPEN` therefore resolves against the same
base. It also uses that cwd when a committed-only parent must be materialized.
Absolute paths retain their existing root/parent handling.
The adapter selects slot 0 once after checking the path length. If this first
`GETCWD` fails with a file or directory already active, it hides the old handle
and blocks reads, writes, seeks and directory iteration on it. The private
descriptor can still be closed or detached according to its original kind.

The seam clears its shared ROM diagnostic immediately before each path/file
operation after selecting slot 0, so a reported error belongs to that
operation. `spxn_rom_error_clear()` exposes
the same bounded diagnostic primitive to proof code.

## `STAT` buffer and file mode

`stat.inc`:

```
STAT_MODE  0x00   STAT_ATIME    0x0A
STAT_UID   0x02   STAT_MTIME    0x0E
STAT_GID   0x04   STAT_CTIME    0x12
STAT_SIZE  0x06   STAT_STRINGS  0x16
```

`STAT_SIZE` is 4 bytes. The three time fields are 4 bytes each. Nothing
in these sources says whether the cart writes a real wall-clock value
into `STAT_MTIME`, and no other surface reports time to the Z80 (checked
2026-08-17: `api/syscalls`, `api/basic`, `api/ports`, the docs index,
and `spectranet.inc`). If `STAT_MTIME` is real it is the only clock a
program can read without opening a socket. Probe it before relying on
it (`porting.md`, question 2).

`STAT_STRINGS` marks the first byte after the 22-byte numeric prefix. The
portable wrapper therefore takes caller-owned raw scratch instead of hiding a
small resident buffer: `SPXF_STAT_RAW_SIZE` leaves the prefix plus 255 bytes
and NUL for one maximum string. The wrapper clears and decodes only the fixed
prefix. The ROM call has no capacity argument and the exact maximum written by
its variable string area is not bound by the available primary sources. In
`1.4-5217bab9` the XFS module writes exactly 32 bytes (page `$0B` `$27BA`,
`ld bc,$0020`), but the TNFS module writes the reply length minus 5, which the
server controls (page `$03` `$25CA`), so no fixed bound covers every mount.
`spxf_stat()` is therefore absent from the default target API/build and exists
only when `SPXF_ENABLE_STAT` is defined for the bounded target canary. Do not
enable it in a production consumer until that canary proves the 278-byte region
is sufficient.

`STAT_MODE` uses `S_IF*` bits: `S_IFREG`
`0x8000`, `S_IFDIR` `0x4000`, `S_IFLNK` `0xA000`, `S_IFSOCK` `0xC000`,
mask `S_IFMT` `0xF000`. Permission bits are the usual `S_IRUSR`
`0x0100` … `S_IXOTH` `0x0001`.

`S_IFREG` `0x8000` is the same value as the XFS commit flag `32768` in
`cart.md`. Commit is `CHMOD` with that bit; it is not a stat result.
Read the flag from the SDK header rather than reusing `S_IFREG`.

Hardware on 2026-08-21 proved both directory paths. `CHMOD` with the commit
flag accepts and persists a directory created by `MKDIR`. Independently,
committing a newly created child file also persists its newly created parent
directory. Both cases and the child payload survived a physical power cycle;
see `status.md`.

## Limits and rules

- Before the first `spxf_*` call, the consumer must establish
  `spxn_detect() == 1`. The VFS surface assumes the supported cartridge and
  does not repeat detection on every operation.
- Four VFS handles open at once (`cart.md`). Files and directories
  share that budget.
- Four mount slots, 0–3. Slot 0 is `xfs://ram/` at boot.
- HTTP(S) mounts **cannot store files**. Overlays, atlases, and data files
  can live there; config and saved games cannot. On firmware 2.1 a read/write
  open sends [a GET or POST request](firmware-2.1.md#http-requests-through-files).
- Without USB storage, new files land in RAM and die on power-off until
  committed (`spx commit`, `fscommit()`, or `CHMOD` with the commit flag).
  Firmware 1.1 can instead direct writes to USB. An existing committed name
  does not prove that a subsequent write updates flash in place.
- Paths carry no `0:` prefix, but the ROM path parser still accepts an
  optional `n:` prefix and falls back to the current slot `$3F6F`.
  `%fs n` selects a slot, it does not mount. The dispatcher trims trailing
  spaces backwards without a lower bound (`$0E7C` in `1.4-5217bab9`), and
  `RENAME` does not prefix-parse its destination. Native `spxf_*` paths
  require a nonempty name without a trailing ASCII space. The complete input
  fits in 255 bytes plus NUL. In XFS, OPEN and both RENAME fields accept
  127 name bytes plus NUL, and CHMOD accepts 253 plus NUL. The ROM removes
  only an initial `0:`–`3:` from a source path. For a longer field, native
  OPEN, RENAME and CHMOD and compact retained reads check the owning module.
  TNFS keeps its 255-byte total. RENAME uses the source slot for both names.
  Short names require no provider lookup. Both `spxf_rename()`
  and `spxf_replace_atomic()` reject an `N:` destination with `SPXN_EINVAL`.
  Atomic replacement validates both paths before its first ROM call.
- In the reviewed 1.4 and stable 1.5 images, XFS `UNLINK`, `MKDIR`, `RMDIR`
  and `RENAME` do not store their mount slot
  (page `$0B` `$27DA`/`$2803`/`$282C`/`$2902` in `1.4-5217bab9`), so they act
  on the mount of the previous XFS-module call, which may be an HTTP(S) or
  SFTP slot. The driver, `spxf_replace_atomic()` and the compatibility adapter
  first run `OPENDIR` on the same path (`RENAME`: its source), plus `CLOSEDIR`
  if that opened, which stores the slot without writing a caller buffer.
  Beta `1.6-5fa04408` and reviewed 2.0 and 2.1 builds store the slot in all
  four handlers. The shared driver still performs this preparation for older
  firmware.
  To enable detection, compile the C storage wrapper and assemble its native
  atomic and compact adapters with `SPXF_MOUNT_PROFILE_1_6`, link
  `spxf_mount_profile.asm`, and call `spxf_mount_profile_init()` during setup.
  `SPXN_OK` enables direct mutation calls when the page-`$0B` header,
  workspace-mapping helper and the four jump-table-dispatched handler prologues
  match across `1.6`, `2.0` and `2.1` layouts. An uninitialized or unrecognized
  layout retains the preparatory calls. A build without the define does not
  link the detector.
  The detector adds 327 bytes of code and one byte of BSS. Allow 7 more
  code bytes for the native C selection, 6 for the atomic helper and 5 for
  the compact adapter, counting only the units linked. The native size
  comparison uses the same caller in `driver/tests/z80_mount_profile_check.c`.
  Initialize outside a ROM-held burst. With interrupts initially enabled,
  detection inspects the four jump-table vectors and hashes 76 bytes (88 bytes
  read in total) across six interrupt-disabled windows. The measured upper
  bound for one window in the Z80 fixture was 14,757 T-states (4.2 ms at
  3.5 MHz). The full call took 60,735 T-states and required up to 28
  driver-owned stack bytes. A held caller controls its outer interrupt and
  paging state.
- A lookup against an unmounted slot fails before it reaches the
  filesystem driver: the path dispatcher reads `($3F97 + slot)` and
  returns carry with `A = $23` (`Filesystem not mounted`) when it is
  zero. Only mounted slots have a nonzero byte there.
- `SETMOUNTPOINT` only range-checks `A < 4` and stores `$3F6F`. It
  cannot fail for a valid slot, and it does not mount anything.
- Writes go to the **current slot**. Selecting a network mount and then
  saving sends the file to that server, and an XFS commit
  (`%chmod name, 32768`) aimed at a TNFS server just times out. Select
  the target slot before writing.
- Buffers passed to `READ` / `WRITE` follow the same rule as socket
  buffers: Spectrum RAM, `$4000+`, never the cart window
  `$0000–$3FFF` (`driver.md`).
- `spxf_read` / `spxf_write` accept at most 32767 bytes per call because their
  public signed result must represent every successful byte count. Larger
  requests, NULL pointers and ROM over-counts fail before unsafe arithmetic.
  `spxf_read` returns 0 at end of file (carry with `A = $21`) and for a `max`
  of 0 without calling the ROM.
- Foreground only. Not from an ISR, not from NMI.

## Ours

`driver/spxf.c` implements the general surface: slot selection, open, read,
write, 32-bit seek, close, unlink, mkdir, rmdir, rename, commit, stat and
directory iteration, plus a
combined file/dir handle count so a fifth open is refused here rather than by
the ROM, and `spxf_close_all()` for a clean exit.
`driver/spxf_replace.asm` implements `spxf_replace_atomic()` as a standalone
unit over the shared ROM trampoline. An atomic-only consumer links
that file and `spxn_rom.asm`; it does not pull `spxf.c`, its handle state, or
any unrelated public `spxf_*` function. The guarded `sdcc_iy` composition adds
806 bytes CODE and 0 bytes BSS over the same empty ROM-bridge baseline.
It verifies the committed temp and the visible destination by length and
contents with a 64-byte stack buffer. If the destination differs after
successful rename, only an `OPEN` of the temp reporting `ENOENT` permits
one destination unlink. Success then requires another exact readback.
An I/O error during verification leaves the current view in place.
Its executable `z88dk-ticks` harness asserts the
order, paths and A/BC/DE/HL geometry through the real ROM bridge, because a shim
that passes the buffer in DE to `WRITE` compiles and looks right.

`spxf_select_slot(slot)` binds `$3EE7` for slots 0–3. Selection is global ROM
state and is never implicit: call it before each product-controlled batch of
path lookups. `spxn_rom_error()` otherwise retains the last ROM carry byte
across this surface; call `spxn_rom_error_clear()` immediately before one
diagnostic operation when attribution matters.

The compact `esx_*` adapter owns exactly one live compatibility handle. Opening
another file or directory closes the predecessor; `_esx_fclose()` closes that
owned handle and does not use a caller-assigned `esx_handle` as a descriptor.
A failed predecessor close stops the current open. XFS releases the file
descriptor on a backend `VCLOSE` error. Propagate the error and discard
the descriptor. A failed compact `CLOSEDIR` retains the active directory
for a close retry. Invalid input paths are rejected before either close.
Its fixed state and 256-byte `READDIR` scratch are consumer memory-map inputs:
define `SPXN_XFS_STATE_BASE` and `SPXN_XFS_DIR_SCRATCH` at assembly time. The
adapter deliberately has no address defaults: omitting either binding is an
assembly error. Also define `SPXN_XFS_SCRATCH_PRESERVE_SIZE=0` when the scratch
is disjoint from live state, so that this safety decision remains explicit.

`esx_freplace()` and `esx_readdir()` overwrite the full directory scratch.
Prefer a range disjoint from all live product state. If the 48K map requires an
intentional alias, define `SPXN_XFS_SCRATCH_PRESERVE_BASE`,
`SPXN_XFS_SCRATCH_PRESERVE_SIZE` and `SPXN_XFS_SCRATCH_PRESERVE_BACKUP`; the
adapter then saves that live subrange before every public scratch-using call and
restores it before returning. The backup must be disjoint from the directory
scratch and adapter state and valid for the complete call. Assembly rejects
wrapped ranges, state/scratch overlap, a preserve source outside scratch, and an
overlapping backup. A consumer gate must bind the linked
symbols to its documented map. Protecting only its file browser is insufficient:
`esx_freplace()` also scans the parent during configuration or game saves.

### Optional size gates

The adapter is one code section, so a consumer that links it into several
small overlays pays for every call in each copy. Define any of these when
assembling it to leave unused calls out.

| Define | Removes |
|---|---|
| `SPXN_XFS_NO_REPLACE` | `esx_freplace()` and its parent scan |
| `SPXN_XFS_NO_DIR` | `esx_opendir()`, `esx_readdir()` |
| `SPXN_XFS_NO_UPDATE` | `esx_fopen_update()`, `esx_fseek_end()` |
| `SPXN_XFS_NO_COMMIT` | `esx_commit()` |
| `SPXN_XFS_NO_CREATE` | `esx_fcreate()` |

`esx_freplace()` scans directories and may create, so `NO_DIR` and
`NO_CREATE` require `NO_REPLACE`; assembly fails otherwise. With all five the
adapter keeps read, write-truncate, close, seek, unlink, rename, mkdir and init
in 674 bytes (1379 in full, both without `SPXN_XFS_KEEP_HANDLES` and with a
zero preserve size). `make adapter-check` links that smallest surface and
checks which symbols remain.

### Retained read-only resources

For startup order, consumer integration, packaging and cartridge tests, see
[direct HTTP(S) launch](porting.md#direct-https-launch-without-installation).

Define `SPXN_XFS_KEEP_HANDLES` to add four optional compact-adapter calls,
without changing its 20-byte state layout or adding BSS:

```c
uint8_t spxn_xfs_open_keep(const char *path) __z88dk_fastcall;
uint8_t spxn_xfs_use_keep(uint8_t encoded) __z88dk_fastcall;
uint8_t spxn_xfs_release_keep(uint8_t encoded) __z88dk_fastcall;
uint8_t spxn_xfs_close_active(void);
```

`open_keep` opens read-only on the current mount and returns/publishes `fd+1`,
or zero on failure. The caller owns that retained descriptor; `use_keep`
borrows one caller-owned encoded handle for ordinary `esx_fread`, absolute
seek and end seek, returning 1 or zero. The ordinary close and replacement
open detach a borrow without physically closing it. WRITE rejects a borrow.
`release_keep` physically closes the supplied descriptor, returning zero or
`$FF`. Discard the token after either result. A matching borrow is detached,
including on a backend error. Encoded zero is invalid. Passing an owned active
file's own number to `use_keep` is rejected before close. `use_keep(0)`
closes or detaches the predecessor and returns failure. ROM fd `$FF` cannot
be encoded, so the adapter closes it once and reports failure.
`close_active()` returns zero when idle and otherwise delegates to ordinary
close. Closing a borrowed descriptor detaches it. The caller still owns its
retained token until release. Existing local path APIs select slot 0.

Keep the retained IDs separately; assigning `esx_handle` does not bind one.
Initialize the adapter only before opening handles: init clears private state,
it does not close descriptors. On partial startup failure release already
opened retained files, and release every retained descriptor before returning
to BASIC or unmounting its source. Count ROM-owned launch/tape descriptors too:
two retained assets plus the compact transient file/directory consume three of
the four VFS slots. Socket descriptors belong to another namespace. Hardware
must establish the post-launch budget and controller cache lifetime; this API
does not promise that any particular protocol caches files. ROM-held builds
retain the existing outer DI, paging and buffer contracts.

The executable adapter gate checks retained remote handles across local
configuration writes, descriptor seeks, detachment, failed release and fd reuse, invalid
handles and OPEN/LSEEK/predecessor-close failures in both ROM bridge modes.
The optional extension adds 248 bytes of adapter code and zero BSS. The full
adapter with retained handles occupies 1627 bytes of code. Its fixed state
occupies 20 bytes.

### Native and compact handle ownership

Native close calls reject unknown handles and wrong handle kinds locally; they
never hand an arbitrary descriptor from another owner to `VCLOSE` or
`CLOSEDIR`.

The native `spxf_*` table and compact `esx_*` adapter do not share host-side
handle accounting. A product must not keep handles from both surfaces live at
once: close the native batch with `spxf_close_all()` before entering the compact
adapter, then close its active handle and release every retained ID before
returning to native calls.
The physical ROM limit remains four combined file/directory handles.

The compact adapter exposes read-only opens, write-only create/truncate opens
and write-only update opens (`esx_fopen_update()`, ROM `DE=$0002`, `BC=0`).
The update open never creates and never truncates: the 2026-09-19 physical
proof has it appending after `LSEEK_END` with the prefix and exact size intact
on reopen, keeping a missing path absent through the common `xfs_open` path,
and invalidating the predecessor handle like any other open. It deliberately
has no `O_RDWR` compatibility mode.

`esx_fseek_end()` seeks the active file handle to end-of-file with a zero
offset and leaves the resulting position (`DE:HL`, the file size) in the
bridge registers; `L` is 0 on success or `$00FF` on failure. It is the append
and exact-length companion to the update open: `esx_fopen_update()` plus
`esx_fseek_end()` plus `esx_fwrite()` appends without truncating, and the
returned size lets a reader validate `76 + 2 * record_count` without probing a
byte past EOF. Both behaviors come from the same physical proof.
`esx_frename(old)` takes the replacement path from `esx_buf` and exposes the
same ROM RENAME transaction used by `spxf_replace_atomic`; it closes any live
compatibility handle before promoting a committed temporary.
The emulated-ROM harness models this namespace distinction and path ancestry,
plus the errno values that its injected failures need. Its 16-bit seek storage
matches this adapter and the sub-64K installer package surface, not the native
`spxf_*` 32-bit seek API or the cartridge's RAM/flash implementation.

### Long paths and signed URLs

`spxf_open_long()` opens names of up to 507 bytes on reviewed 2.0 and 2.1
builds, and returns `SPXN_ENOTSUP` on other firmware. Mount the root of the
host, then pass the absolute URL with an optional slot prefix:

```c
/* Slot 3 is mounted as https://files.example/. Keep 4 spare bytes. */
static char url[SPXF_LONG_PATH_SIZE] = "3:https://files.example/game.tap?sig=...";
int16_t fd = spxf_open_long(url, SPXF_RDONLY, 0);
```

- The URL scheme must match the mount. The controller uses an absolute URL
  unchanged. It normalizes any other name, which must fit in 255 bytes with
  its leading slash.
- `path` must be writable. The call moves its tail by four bytes and restores
  the string before returning, also after an error.
- A name longer than 127 bytes with a space returns `SPXN_EINVAL`. Encode it
  as `%20`.
- Names of up to 127 bytes and TNFS paths behave as in `spxf_open()` on any
  firmware.

The controller reads up to 508 path bytes when bit 15 of the OPEN flags is
set: 128 at mailbox `$1008`, then 380 at `$108C`, after the flags and mode
words. The manufacturer [documents this layout for FuseX](https://github.com/speccytools/fusex/blob/1.10.2-fusex-0.1/hacking/http-filesystem-post.md#long-open-paths-and-explicit-urls);
the RP2350 code in the reviewed 1.6, 2.0 and 2.1 images also implements it. The ROM OPEN
entry copies the whole string and then stores flags and mode over bytes
128–131, so the driver leaves a gap there. **This use of the ROM entry is
undocumented.** It is enabled only on the exact builds that were checked.

A program with this single call links 689 bytes more than one that calls
`spxf_open()`. Direct-source builds define `SPXF_ENABLE_LONG_OPEN` and add
`spxinfo.c`.

Build `driver/build/open-long-proof.tap` with `make -C driver open-long-proof`.
Run `driver/tests/fusex_http_fixture.py` with Python 3, then:

```sh
tools/dev fusex-test driver/build/open-long-proof.tap --exe <FuseX-1.10.2-executable> --expect "PASS LONG OPEN" --reject FAIL
```

The fixture returns the length and byte sum of each path it receives. For a
cartridge, build with `PROOF_HTTP_IP=<host-ip>` and start the fixture with
`--bind <host-ip>`.

`spxf_open_raw()` remains for proof code: it hands `DE` to the ROM untouched
and clears `BC`. Normal code uses `spxf_open()`.

`spxf_seek()` keeps the signed offset separate from the returned position. It
passes the full `DEHL` value through `IXCALL` and reports the new unsigned
position through caller-owned storage, so no valid position aliases a negative
driver error.

`spxmount.c` is an optional mount-management surface. Its caller-owned
`spxmount_spec` is the ROM's exact ten-byte sequence of protocol, host, path,
user and password pointers. `spxmount_mount()` binds it to a slot without
selecting that slot; `spxmount_unmount()` removes the binding. Empty optional
fields are empty NUL strings, not NULL pointers. Applications should use slot 3
for their HTTP(S), TNFS or other external resources and leave slot 0 as local
XFS unless they explicitly own a different layout.

`MOUNT` is the exception to the normal ROM bridge: it requires the descriptor
in IX, while `IXCALL` itself consumes IX as the entry address. The separately
linked `spxmount_rom.asm` therefore uses `PAGEIN`, calls raw `MOUNT`, preserves
carry/zero and caller IFF, then calls `PAGEOUT`. It adds no bytes unless
`spxmount.c` is linked.
Carry with `A = $2B` (no module claims the protocol) becomes `SPXN_ENOTSUP`,
carry with `A = $2A` (slot already in use) becomes `SPXMOUNT_EBUSY` (-13), and
any other carry `SPXN_EROM`; in `1.4-5217bab9` both bytes come from the core
dispatcher (`$0DF6`–`$0E3C`). Zero without carry means an unknown protocol and
becomes `SPXN_ENOTSUP`. Mounting never changes the current slot implicitly.

`spxmount_info(slot, uri128)` copies the NUL-terminated URI of a slot mounted
by the XFS module (`xfs://`, `http(s)://`, `sftp://`) into a 128-byte buffer
in Spectrum RAM outside Page B, through `MODULECALL` with `H` = `$3D` and
`L` = `$FF` (page `$0B` `$2050`, `1.4-5217bab9`). Use it, for example, to
check that slot 0 is `xfs://ram/` before writing or to find the launch mount.
Slots of other modules and empty slots return `SPXN_EROM`. `MODULECALL`
manages the cartridge mapping itself, so do not call it inside a
`SPXN_ROM_HELD` burst.

`spxload.c` is an optional bulk loader. `spxload_pages(path, offset, page,
page_offset, length, &loaded)` uses SPECTRANEXT operation 8 to copy up to
`length` bytes of a file, from `offset`, straight into cartridge SRAM from
`page_offset` in `page` on through the following pages, at most to the end of
`$DF`; pages `$C0`–`$DF` are accepted. There is no VFS handle and no Z80 copy;
`loaded` receives the count, short at end of file. `path` is an absolute
(`/...`) path of under 128 bytes on the controller's local RAM XFS
(`xfs://ram/`); operation 8 never reads HTTP(S) or TNFS mounts. The
controller does not check page ownership, so the caller must own every page
the span touches (`RESERVEPAGE`). The call blocks with interrupts disabled
until the controller finishes and uses the channel-0 mailbox, so the
[`spxmatch` exclusion](driver.md) applies. It is not yet hardware-proven.

Controller engine calls read their input through an explicit `N:path` mount
prefix, or from the current `$3F6F` slot when the input has no prefix
(`1.4-5217bab9`; the `rm` engine accepts only that form). Output uses an
unprefixed path in the local XFS overlay, independent of the current
`$3F6F` slot. Select the local XFS mount before opening the result.
SDK 2.1 specifies that new output files go to USB when available, otherwise
to temporary RAM. [Engine and authenticated mount contracts](firmware-2.1.md).

`READDIR` is not esxDOS-compatible. It copies one NUL-terminated filename
and can copy up to 255 characters. Consumers must provide 256 bytes or use a
bounded compatibility adapter that receives into its own scratch buffer.
The ROM reports end-of-directory as carry with `A=$21`
(`include/errno.inc`). `spxf_readdir()` classifies that result immediately as
`SPXF_EOF`; other carry results remain
`SPXN_EROM`. The caller therefore never depends on the transient shared
`spxn_rom_error()` to terminate iteration. On either carry result the filename
buffer is unspecified and must not be inspected.

The compatibility adapter's `esx_freplace()` accepts at most 127 name bytes
and reports ROM-style `$15` locally for a longer path. Its positive
existence scan compares the raw `READDIR` filename; the separate 14-byte name
cap applies only to the synthesized legacy dirent returned to product browsers.
Replacement uses slot 0. Its optional `0:` prefix is stripped before both
the parent scan and OPEN. A different explicit slot or an empty basename
returns failure before the predecessor is closed.

On XFS 1.5, 1.6 and 2.0, `spxf_telldir` and `spxf_seekdir` pass an opaque
four-byte position to READDIR through IXCALL. A saved position belongs to
the same open directory and assumes its entries have not changed. Other
providers need the same ABI. Cursor requests propagate ROM errors.

Build `driver/build/cursor-space-proof.tap` with `make -C driver cursor-space-proof`.
Run it on slot 0 mounted as `xfs://ram/` with `/SPX016` absent. It creates
two files, saves a cursor, advances and replays the next directory entry.
On `1.5-540277fd` it also checks fallback for capacity and the image engine.
On `1.6-5fa04408` and `2.0-79607872` it checks total/free KiB, extracts a known PNG from ZIP,
compares its bytes and asks the controller to generate a 6,912-byte SCR.
The TAP removes its test directory on success.

Build `driver/build/mount-proof.tap` with `make mount-proof`. Its bounded proof
mounts the canonical HTTPS test tree in slot 3, reads one remote file, switches
to the pre-existing local XFS in slot 0, iterates its root, unmounts slot 3 and
restores slot 0. It never unmounts or rewrites slot 0.

Build `driver/build/vfs-proof.tap` with `make vfs-proof`. It owns one temporary
directory in slot 0, creates it, removes it through `RMDIR`, verifies that it is
gone and restores slot 0.

Build `driver/build/rename-proof.tap` with `make rename-proof`. It is a
three-boot, existing-destination proof on isolated slot-0 paths
`/q13-rn-src`, `/q13-rn-dst` and `/q13-rn-ctl`. It never opens, reuses or
deletes `/q11-rn-*` or `/q12-rn-*`. The first run creates, closes and commits
`OLD` at the destination, a complete `NEW` source and a checksummed `ARMED`
phase record. Exact length is bound with `LSEEK_END` plus one `READ` of that
size; the proof never requests a byte past the expected length and does not
treat a carry from that extra byte as EOF. Power-cycle the Spectrum without
touching the cartridge or USB-C, then run the same TAP again.
It first proves both committed preconditions survived, calls public `RENAME`
with the existing destination, and requires the source to be absent and the
destination to contain exactly `NEW`. The phase record is already flash-backed,
so the proof overwrites it in place to `RENAMED` and re-reads it; it does not
issue a second `CHMOD` commit, which fails with carry on an existing flash path
(observed `A = $03`, which is not an errno; see [Calls](#calls)).
Power-cycle and run it a third time; `DURABLE PASS 3/3` plus `PASS OBSERVED`
requires those exact postconditions to survive. The proof deliberately leaves
both the success evidence and any failure state untouched.

The artifact is single-sequence evidence. A fresh acceptance must begin with
`SETUP PASS 1/3`; seeing phase 2 or 3 on the first launch means the dedicated
paths are stale and is not a new PASS. Preserve all three screens/results for
the acceptance record.

Record the installed firmware provenance separately: detection does not return
its version, and the public vector requires at least `0.9-6fc153a3`. The
accepted Q13 TAP (`11247` bytes, SHA-256
`fdb39b90c06cdfd6f6a9d1e8e8889dbb6a10bc31cc1caf30b8438d03c13cc3fd`)
reported `SETUP PASS 1/3`, then after a physical power cycle
`RENAME PASS 2/3` / `TARGET NEW EXACT` / `SOURCE ABSENT`, then after a second
cycle `DURABLE PASS 3/3` / `PASS OBSERVED` on 2026-08-27. This proof
establishes overwrite and post-return durability for the tested firmware. It
does not establish a point of linearization or behavior under a power cut
inside the firmware call; that requires a firmware fault hook or transactional
specification. Stable 0.8 remains only an unsupported negative historical
control. The dest-absent `RENAME` acceptance of 2026-08-20 remains in
`status.md`. `spxf_replace_atomic()` is the native wrapper of that overwrite
sequence: create/write/close/commit a distinct temp, then public `RENAME`
onto the existing target.

Build `driver/build/atomic-replace-proof.tap` with
`make atomic-replace-proof`. It uses isolated Q14 paths and the public
`spxf_replace_atomic()` wrapper. Run it three times with a physical power cycle
between runs: setup commits `OLD` plus its control record; phase 2 performs the
complete temp/write/close/commit/rename transaction and requires exact `NEW`
with no temp; phase 3 requires that result to remain durable. A fresh acceptance
must begin with `SETUP PASS 1/3`; the proof deliberately preserves its evidence.
The accepted Q14 TAP (`11685` bytes, SHA-256
`e8589328e98b801a5e1a08cefe44b85fedf509b4c180aa6a9d2faecfe54f93c8`)
reported `ATOMIC PASS 2/3` / `TARGET NEW EXACT` / `SOURCE ABSENT`, then after a
physical power cycle `DURABLE PASS 3/3` / `PASS OBSERVED` on 2026-08-28.

Build `driver/build/seek-proof.tap` with `make seek-proof`. It reports the
post-call `DEHL` value independently from the binding check: success requires
that seeking to byte 2 makes the following one-byte read return `C`.

Build `driver/build/commit-proof.tap` with `make commit-proof` for the two-run
directory-persistence proof. Its first run creates three isolated slot-0 cases:
a committed root control file, a directory committed directly, and a second
directory whose child is committed without committing its parent. After a real
power cycle, run the same TAP again. `PASS OBSERVED` means the control survived
and the TAP reported `DIR PERSIST`, `PARENT PERSIST`, `CHILD PERSIST`, and the
resulting `CFG DURABLE` decision. A reported `NO` is valid evidence, not a test
failure. The proof deliberately leaves `/q9-control`, `/q9-dir`, and
`/q9-parent/child` intact so the observation remains inspectable.
The accepted hardware run reported `YES` for both commit calls and all three
persistence checks, followed by `CFG DURABLE YES` and `PASS OBSERVED`.

Build `driver/build/xfs-adapter-proof.tap` with `make xfs-adapter-proof`. It
uses the actual compatibility adapter on isolated `/q10-adapter/child`. It
creates and commits the parent first, verifies that flash-backed directory,
then exercises the absent-child path: positive directory scan, re-`MKDIR` to
materialize the RAM parent, one creating `OPEN`, write, close and child commit.
It then scans the existing child and exercises one non-creating truncate. It
removes the temporary child and directory and never touches product state.
The exact TAP (`8713` bytes, SHA-256
`7aef5496a33391830b67f6fbe23aa7b30ac7cfbc38bb4a7a21b3fcd9a3fccbaa`)
reported `FLASH PARENT OK`, `DIR VERIFY OK`, `FLASH CHILD OK`,
`DIR SCAN EXIST OK`, `PASS` on the physical cartridge on 2026-08-25.

## Not files

Socket fds, `POLL` flags, and byte order are `sockets.md`. `$3EF0`
Wi-Fi and DNS are `cart.md`.
