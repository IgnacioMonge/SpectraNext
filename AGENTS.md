# SpectraNext

Work from the repository root. This tree is the Spectranext **cartridge**, not
the ZX Spectrum Next. General agent policy is global (`~/.codex/AGENTS.md`);
keep only SpectraNext rules here.

## Canon routing

`docs/` is binding. Read only the surface touched: `identity`, `memory`,
`sockets`, `storage`, `cart`, `toolchain`, `driver`, or `porting`. Use
`docs/README.md` when unsure, `docs/corpus.md` for cross-surface backend work,
and `docs/sources.md` when validating or changing canon. Socket or file work
requires both `sockets.md` and `storage.md`. ROM jump-table documentation binds
the ABI; reject BSD-shaped assembly register assignments.

## Execution rules

- Keep the blocking product capability explicit. Before diagnostics, name the
  single observation that decides the next action.
- Defer unrelated failures. After two failed fixes or invalid experiments on
  one blocker, stop editing and reassess reproduction and assumptions.
- Do not make a required capability optional because it is difficult. Resolve
  it or identify the external defect and affected products precisely.
- Spectranext is a third network backend plus XFS storage, selected by build
  variables. It is not a per-product rewrite. Do not copy UART, ESP-AT or
  `+IPD` machinery into it.
- Socket and file descriptors are 8-bit values in `A` but belong to different
  namespaces. Files use VFS and `VCLOSE`, not socket `CLOSE`. The firmware's
  eSXDOS `RST $08` layer is not a backend seam; never depend on DivMMC or SD.

## Consumer ports

`docs/porting.md` binds the port lifecycle, platform-change routes and gates.

- A consumer task cannot edit this checkout as part of its product seam. Gates
  consume a committed SpectraNext authority. A directly blocking generic repair
  follows the nested platform route in `docs/porting.md` without interrupting
  the user.
- Start, resume or diagnose a port from its consumer checkout with
  `<absolute-SpectraNext-path>/tools/dev port request`; follow the emitted state
  and command. Never run a consumer port from this tree.
- The consumer owns its manifest, installer inputs, reports, artifacts and Git
  history. This tree stores no consumer state.
- Edit a consumer only after the backend proof passes on hardware and with
  explicit authorization. Allowed surfaces: build variables, source lists,
  storage backend files, and seam `#ifdef`s. Rules, UI, session and protocol
  remain unchanged.
- Require `port check` before delivery and use the generic installer; never
  fork its runtime. A `port local-test` report is never valid for port
  acceptance or handoff.

## Hardware and delivery

- Never pull the cart or connect its USB-C while the Spectrum is powered.
- Hardware delivery is Wi-Fi pull: `tools/dev tnfs` plus `tools/dev deploy`
  (`tools\dev` on Windows). Run host tests first, FuseX where representative,
  and use the physical cartridge as the binding ROM proof.
- After the user reports final hardware `OK` or `PASS`, update
  `docs/status.md`, run final gates, make one semantic commit and push the
  current branch. Stop if a gate fails, unrelated changes exist, upstream is
  absent, or local and remote histories diverge; report the exact blocker.
