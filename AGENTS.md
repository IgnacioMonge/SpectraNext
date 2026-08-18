# SpectraNext

cwd: repository root (Windows, Linux, or macOS)

Read `docs/README.md`, then the file for the surface you touch
(`identity`, `memory`, `sockets`, `storage`, `cart`, `toolchain`,
`driver`, `porting`).

## Rules

### Avoid yak shaving

- Keep the blocking product objective explicit during troubleshooting. Before
  opening a diagnostic branch, state which required capability it unblocks and
  the single observation that will decide the next action.
- Defer problems that do not block the requested deliverable. Do not expand a
  local failure into timing, ordering, tooling, cleanup, or infrastructure
  investigations unless evidence makes that expansion necessary.
- After two failed fixes or invalid experiments against the same blocker, stop
  editing and reassess the reproduction, assumptions, and cheapest decisive
  check. Do not continue with cosmetic variants of the same experiment.
- Difficulty is not evidence that a blocker is optional. If a required product
  capability is blocked, either resolve it or establish the external defect
  precisely and report which products remain blocked; do not silently narrow
  the objective to the parts that already work.

- This tree is the Spectranext **cartridge**. It is not the Spectrum Next.
- The comms layer is a **third backend** for the existing trees, selected
  by build variables, not a per-application rewrite. See `docs/driver.md`.
- This tree owns the backend source. A sibling product tree
  (`MirrorShift`, `NetChessZX`, `SpecTalkZX dev`, …) is edited only
  after the proof TAP passes on hardware, only with explicit
  authorization for that tree, and only in: build variables, source
  lists, storage backend files, `#ifdef` guards at the seam. Rules, UI,
  session, and protocol code do not change.
- Do not copy UART / ESP-AT / `+IPD` patterns into the backend.
- Socket assembly ABI: fd in **A**, `HLCALL` / `IXCALL`. See `docs/sockets.md`.
- File ABI: file fd also in **A**, different namespace. `VCLOSE`, not
  `CLOSE`. See `docs/storage.md`. No esxDOS, no SD.
- Porting an existing ZX program: read `docs/porting.md` first.
- Never propose pulling the cart or plugging USB-C into it while the
  Spectrum is powered. Hardware delivery is Wi-Fi pull:
  `tools/dev tnfs` + `tools/dev deploy` (use `tools\dev` on Windows).
  Host tests first; FuseX where applicable; the binding ROM proof is on
  hardware.
  See `docs/toolchain.md`.
- Do not implement product code until the user asks to implement **here**.

Canon: `docs/`.
