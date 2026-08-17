# SpectraNext

cwd: `C:\dev\SpectraNext`

Read `docs/README.md`, then the file for the surface you touch
(`identity`, `memory`, `sockets`, `storage`, `cart`, `toolchain`,
`driver`, `porting`).

## Rules

- This tree is the Spectranext **cartridge**. It is not the Spectrum Next.
- Do not edit `C:\dev\MirrorShift` or any other product tree.
- Do not copy UART / ESP-AT / `+IPD` patterns.
- Socket assembly ABI: fd in **A**, `HLCALL` / `IXCALL`. See `docs/sockets.md`.
- File ABI: file fd also in **A**, different namespace. `VCLOSE`, not
  `CLOSE`. See `docs/storage.md`. No esxDOS, no SD.
- Porting an existing ZX program: read `docs/porting.md` first.
- Do not implement product code until the user asks to implement **here**.

Canon: `docs/`.
