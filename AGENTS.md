# SpectraNext

cwd: `C:\dev\SpectraNext`

Read `docs/README.md`, then the file for the surface you touch
(`identity`, `memory`, `sockets`, `storage`, `cart`, `toolchain`,
`driver`, `porting`).

## Rules

- This tree is the Spectranext **cartridge**. It is not the Spectrum Next.
- The comms layer is a **third backend** for the existing trees, selected
  by build variables, not a per-application rewrite. See `docs/driver.md`.
- This tree owns the backend source. A product tree
  (`C:\dev\MirrorShift`, `NetChessZX`, `SpecTalkZX dev`, …) is edited only
  after the proof TAP passes on hardware, only with explicit
  authorization for that tree, and only in: build variables, source
  lists, storage backend files, `#ifdef` guards at the seam. Rules, UI,
  session, and protocol code do not change.
- Do not copy UART / ESP-AT / `+IPD` patterns into the backend.
- Socket assembly ABI: fd in **A**, `HLCALL` / `IXCALL`. See `docs/sockets.md`.
- File ABI: file fd also in **A**, different namespace. `VCLOSE`, not
  `CLOSE`. See `docs/storage.md`. No esxDOS, no SD.
- Porting an existing ZX program: read `docs/porting.md` first.
- Do not implement product code until the user asks to implement **here**.

Canon: `docs/`.
