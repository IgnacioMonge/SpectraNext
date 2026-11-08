# Canon

This directory is the **only** device reference for this workspace.
It exists so a session can implement a Spectranext comms layer without
confusing the cart with the Spectrum Next, or sockets with a UART.

Every device fact here is taken from the binding sources below. If a vendor
page disagrees with those sources, this canon wins.

## Files

| File | Contents |
| --- | --- |
| [corpus.md](corpus.md) | **Start here:** end-to-end backend reference: why, capabilities, internals, integration, operation, evidence, and source map. |
| [identity.md](identity.md) | What the device is. What it is not. |
| [memory.md](memory.md) | Cart window, paging, `HLCALL` / `IXCALL`. |
| [sockets.md](sockets.md) | ROM jump-table socket ABI. |
| [storage.md](storage.md) | ROM jump-table VFS ABI. Files, dirs, handles. |
| [persistence.md](persistence.md) | Three-boot Q15 persistence proof for legacy and 1.1 XFS behavior. |
| [cart.md](cart.md) | Detect, `$3EF0`, TLS/SSH ports, XFS, stdout. |
| [wifi.md](wifi.md) | Optional Wi-Fi API, legacy metadata handling and scan/join proofs. |
| [toolchain.md](toolchain.md) | SDK, `spx`, FuseX, GDB. |
| [driver.md](driver.md) | **Ours:** platform backend contract: network, VFS seam, and build composition. Not vendor text. |
| [porting.md](porting.md) | **Ours:** what a consumer tree must give up and satisfy. |
| [sources.md](sources.md) | Binding provenance. Read when validating the canon. |
| [status.md](status.md) | Hardware acceptance and proof ledger. |
| [firmware-1.1.md](firmware-1.1.md) | Versioned SDK/firmware review, required adaptations and candidate backend additions. |
| [firmware-image.md](firmware-image.md) | `SPECTRAN.EXT` format and update path, the 1.4-5217bab9 map (Z80 pages, dot commands, VFS dispatch, controller ops and mailbox commands, RP2350 and ESP32-C3 roles), the 1.4-32d4e8c5 delta, and `tools/firmware_ref.py` to fetch, unpack, disassemble and diff OTA images. Evidence, not canon. |
| [firmware-1.2.md](firmware-1.2.md) | Firmware 1.2 / SDK 0.1.4 review: controller strings (operation 21), matchmaking rules, and the 2026-10-29 recheck (FuseX 0.6–0.8, ROM source, UDP, eSXDOS layer). |

Sockets and files are both 8-bit handles in `A`, in different
namespaces. If a session touches either, it reads both `sockets.md` and
`storage.md`.

## Binding sources

Vendor documentation, Spectranet ROM sources and the published Spectranext ROM
sources bind the device facts.
Read [sources.md](sources.md) when validating or changing the canon.

## Rejected as ABI

https://docs.spectranext.net/development/socket-apis documents
BSD-shaped **assembly** registers (`fd` in `HL`). That is not the
ROM jump table. Do not use those register assignments.

Product-site copy, blog posts, and distributor pages do not bind assembly ABI.
The official release announcement may establish version availability and the
hardware feature split; verify registers against versioned sources/binaries.
