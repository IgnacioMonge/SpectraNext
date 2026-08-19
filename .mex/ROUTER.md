---
name: router
description: Session bootstrap and conditional navigation hub for durable project state.
edges:
  - target: ../docs/README.md
    condition: always — docs/ is canon for the device, the ROM ABI, and the driver contract
  - target: ../docs/storage.md
    condition: when touching files, directories, mount slots, or anything that returns a VFS error
  - target: ../docs/sockets.md
    condition: when touching sockets, poll, accept, or byte order
  - target: ../docs/driver.md
    condition: when changing the backend, the seam, build variables, or running a proof
  - target: ../docs/porting.md
    condition: when adapting a consumer tree, or checking what a port must give up
  - target: ../docs/status.md
    condition: when you need the last hardware/emulator evidence before repeating a test
  - target: context/workstation-fusex.md
    condition: when running FuseX, switching its ROM image, or driving it without a human
  - target: context/consumer-trees.md
    condition: when building, validating, or deploying NetChessZX or another consumer tree
  - target: patterns/INDEX.md
    condition: when starting a task — check the pattern index first
last_updated: 2026-08-19
---

# Session Bootstrap

`docs/` answers *what the device does*. This scaffold answers *what this
workstation is set up like* and *where the consumer trees currently stand*.
When the two disagree, `docs/` wins and the scaffold is stale.

## Current project state

**Proven on hardware** (traces in `docs/status.md`; do not repeat these):
detect, resolve/connect/send/close, rollback after a refused connect, listen
plus `POLLCON`, the raw LISTEN→ESTABLISHED transition, ROM `ACCEPT`, distinct
listener/connection fds, accepted-fd `POLLIN`→`RECV`→`SEND`, and the VFS
`OPEN`/`WRITE`/`VCLOSE`/`STAT` path.

**Proven in FuseX 2026-08-19:** NetChessZX boots from XFS slot 0 with no
`DAT?`. MQTT against the Qt client, DIRECT host and guest, and the About/OVL
overlay had already passed.

**Pending:** one combined FuseX smoke — clock visible, then a single
save → list → load → delete cycle. It needs a live session, because the file UI
hangs off the in-game menu.

**Closed the hard way, do not re-open:** the `DAT?` failure was an unbound ROM
mount point, not a driver defect and not a missing file. Root cause and the ROM
disassembly that proves it are in `docs/status.md` and `docs/storage.md`.

## Standing constraints

- **Check the vendor documentation.** `docs.spectranext.net` and
  `spectranext.net` are first-class sources, listed as binding in
  `docs/README.md`. Do not work from memory about this device, and do not
  self-impose an offline rule: a task brief that bans the web bans it for that
  task only, not for the project. Guessing an ABI here is expensive and being
  sure is cheap. `docs/` still wins when a vendor page disagrees with it.
- Prefer two independent sources for anything that reaches the ROM. The
  `$3EF0` op 6 binding (`cart.md`) came from a stock-ROM disassembly and the
  vendor library page agreeing; that is the standard to aim for.
- Never rewrite the consumer tree's size baseline to clear a failure. In the
  NetChessZX worktree the known gap is `OVL_TIME`, absent because the TIME
  overlay is new; it is left failing on purpose so the growth stays visible.
- The backend stays product-neutral. Family adapters live in
  `driver/adapters/`; nothing NetChessZX-specific belongs in `spxn*`/`spxf*`.
- Hardware delivery is Wi-Fi pull. Never suggest pulling the cart or plugging
  USB-C into it while the Spectrum is powered.
