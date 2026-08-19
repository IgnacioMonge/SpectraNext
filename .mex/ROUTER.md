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
`DAT?`; MQTT against the Qt client, DIRECT host and guest, About/OVL, UTC SNTP,
`/tz`, SAVE, LOAD and configuration persistence pass. Temporary CLOCK startup
diagnostics are absent.

**Pending:** physical-cart product validation and one real power-cycle proving
that a newly created `/CFG` plus its committed child survive. FuseX restart is
not flash-durability evidence.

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
- Never rewrite the consumer tree's size or ABI baseline merely to clear a
  failure. TIME and CONFIG are now intentional baseline entries; any later
  delta needs its own linked-size evidence.
- The backend stays product-neutral. Family adapters live in
  `driver/adapters/`; nothing NetChessZX-specific belongs in `spxn*`/`spxf*`.
- Hardware delivery is Wi-Fi pull. Never suggest pulling the cart or plugging
  USB-C into it while the Spectrum is powered.
