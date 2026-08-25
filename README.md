# SpectraNext

Workspace for software that talks to the **Spectranext cartridge**.
Not the ZX Spectrum Next. Not part of any other product tree.

Backend corpus: [docs/corpus.md](docs/corpus.md).

Device canon: [docs/README.md](docs/README.md).  
Driver (ours): [docs/driver.md](docs/driver.md).  
Porting an existing ZX program: [docs/porting.md](docs/porting.md).

The platform layer supplies a third network backend plus its XFS VFS surface
for existing ZX trees. A product target selects both — not a rewrite per
application and not a copy of the driver into each consumer.

```
SpectraNext/
  AGENTS.md
  README.md
  docs/           cartridge contract
  driver/         backend source, host tests, and standalone proof TAP
    spxn.c         network state machine
    spxresolve.c   standalone DNS resolver
    spxn_stream.c  bounded TCP send completion
    spxudp.c       caller-owned UDP transport
    spxtime.c      SNTP-to-UTC service (no TCP dependency)
    spxn_rom.asm   ROM jump-table bridge
    spxf.c         VFS backend
    spxmount.c     optional XFS/HTTP(S)/TNFS mount management
    spxmount_rom.asm  special IX-argument MOUNT bridge
    spxinfo.c      optional controller identity/debug information
    spxtls.c       optional hostname-safe TLS 1.2 client on port 443
    spxengine.c    optional controller engine calls (JSONPath, XPath)
    adapters/      driver-owned compatibility seams
    proof/         hardware proof program
  tools/dev.py     Windows/Linux/macOS development entry point
  tools/port_pipeline.py  fail-closed consumer port orchestration
  tools/package_resource.py  deterministic HTTPS resource staging
```

Start with `tools/dev doctor` (`tools\dev doctor` on Windows). Full setup and
hardware-safe delivery: [docs/toolchain.md](docs/toolchain.md).

Application ports are run from the consumer repository, which owns every
product manifest, input, output, report and commit. Copy
`docs/port-manifest.example.json` there, fill its seams and commands, then call
this repository's `tools/dev port request` by absolute path. That single gate
routes missing manifests to intake and valid manifests into the checked
pipeline. SpectraNext executes
the generic orchestration but does not become the product workspace or retain
product artifacts. The complete pipeline is binding in
[docs/porting.md](docs/porting.md#canonical-port-pipeline).
