# SpectraNext

Workspace for software that talks to the **Spectranext cartridge**.
Not the ZX Spectrum Next. Not part of any other product tree.

Device canon: [docs/README.md](docs/README.md).  
Driver (ours): [docs/driver.md](docs/driver.md).  
Porting an existing ZX program: [docs/porting.md](docs/porting.md).

The comms layer is a third network backend for the existing ZX trees,
selected by build variable beside `divmmc` and `next` — not a rewrite
per application.

```
SpectraNext/
  AGENTS.md
  README.md
  docs/           cartridge contract
  driver/         backend source, host tests, and standalone proof TAP
    spxn.c         network state machine
    spxn_rom.asm   ROM jump-table bridge
    spxf.c         VFS backend
    proof/         hardware proof program
  tools/dev.py     Windows/Linux/macOS development entry point
```

Start with `tools/dev doctor` (`tools\dev doctor` on Windows). Full setup and
hardware-safe delivery: [docs/toolchain.md](docs/toolchain.md).
