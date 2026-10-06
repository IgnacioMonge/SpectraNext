# Binding sources

Binding provenance for the device canon. Read this file when validating or
changing device facts; normal implementation work uses the relevant surface
document instead.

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
   fixes LSEEK on a retained HTTPS descriptor; that needs cartridge evidence.

   No `0.9-6fc153a3` image is available in this workspace, so the register
   conventions above are the 0.8 evidence for entries whose names alone are
   ambiguous. Anything that depends on a 0.9-only behaviour must say so.
