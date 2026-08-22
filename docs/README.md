# Canon

This directory is the **only** device reference for this workspace.
It exists so a session can implement a Spectranext comms layer without
confusing the cart with the Spectrum Next, or sockets with a UART.

Every fact here is taken from the binding sources below. If a vendor
page disagrees with those sources, this canon wins.

## Files

| File | Contents |
| --- | --- |
| [identity.md](identity.md) | What the device is. What it is not. |
| [memory.md](memory.md) | Cart window, paging, `HLCALL` / `IXCALL`. |
| [sockets.md](sockets.md) | ROM jump-table socket ABI. |
| [storage.md](storage.md) | ROM jump-table VFS ABI. Files, dirs, handles. |
| [cart.md](cart.md) | Detect, `$3EF0`, TLS/SSH ports, XFS, stdout. |
| [toolchain.md](toolchain.md) | SDK, `spx`, FuseX, GDB. |
| [driver.md](driver.md) | **Ours:** comms backend contract, seam, and build variables. Not vendor text. |
| [porting.md](porting.md) | **Ours:** what a consumer tree must give up and satisfy. |
| [status.md](status.md) | Last hardware session. |
| [audits/2026-08-22-backend-remediation.md](audits/2026-08-22-backend-remediation.md) | Audited baseline, remediation decisions, host evidence and residual risks. |

Sockets and files are both 8-bit handles in `A`, in different
namespaces. If a session touches either, it reads both `sockets.md` and
`storage.md`.

## Binding sources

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

3. Spectranet ROM sources — the jump table itself. Binding for
   addresses, register conventions, and constants when a wiki page is
   missing or a vendor page is vaguer:
   https://github.com/spectrumero/spectranet
   `include/spectranet.inc` (all entry addresses),
   `rom/vfsinterface.txt` (VFS registers),
   `include/fcntl.inc` (`OPEN` flags), `include/stat.inc` (`STAT`,
   file modes), `rom/save7ffd.asm` (host paging detection).

   Checked 2026-08-17: `spectranet.inc` agrees with the socket and
   paging tables here. It puts `READDIR` at `$3ED8` and `CLOSEDIR` at
   `$3EDB`; a vendor summary listing `READDIR` at `$3EDB` is wrong.

## Rejected as ABI

https://docs.spectranext.net/development/socket-apis documents
BSD-shaped **assembly** registers (`fd` in `HL`). That is not the
ROM jump table. Do not use those register assignments.

Product-site copy, blog posts, and distributor pages are not sources.
