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
