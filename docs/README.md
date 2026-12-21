# SpectraNext documentation

Use the [quick start](driver.md#build-your-first-tap) to build a TAP for a Classic
48K ZX Spectrum with the Spectranext cartridge. The guides below cover the
driver, existing applications, and the hardware contracts behind both.

## Build and deliver an application

| Guide | What it covers |
| --- | --- |
| [Examples](../examples/README.md) | Complete programs for status, HTTPS, saved files and network time |
| [C API guide](api.md) | Every public function, plus TCP, UDP, time, TLS, XFS, controller services and error codes |
| [Driver integration](driver.md) | Selective libraries, direct-source builds, memory layout and the C/ASM boundary |
| [Porting](porting.md) | Adapt an existing application's network and storage interfaces |
| [Application delivery](delivery.md) | Build an SPXI package, host an HTTPS resource or prepare USB installation |
| [Toolchain and development](toolchain.md) | Host setup, offline checks, TNFS delivery, FuseX and physical proof TAPs |

## Read the hardware reference

| Reference | What it covers |
| --- | --- |
| [Cartridge and supported machines](identity.md) | Classic 48K operation, hardware revisions and safe connection |
| [Memory and paging](memory.md) | Cartridge window, trampolines, SRAM and interrupt constraints |
| [Sockets](sockets.md) | ROM entry points, register assignments, byte order and receive polling |
| [XFS and VFS](storage.md) | Files, directories, mount slots, commit behavior and atomic replacement |
| [Controller calls](cart.md) | Device detection, mount bindings, engines and console |
| [Wi-Fi](wifi.md) | Scan, join and disconnect API, version checks and hardware procedure |
| [Firmware image](firmware-image.md) | OTA layout and reproducible firmware inspection |

## Check evidence and compatibility

- [Hardware evidence](status.md) records physical results and their test scope.
- [SDK and firmware 2.1](firmware-2.1.md) covers Vault, authenticated HTTPS, HTTP requests through files, engine compatibility and pending cartridge tests.
- [Firmware 2.0](firmware-2.0.md) covers the application APIs and peripherals added since 1.5. Its beta review also applies to stable 2.0 and 2.1.
- [Ping TAP](../driver/icmp_proof/README.md) sends an ICMP Echo to an address typed on the Spectrum.
- [Persistence tests](persistence.md) explain MOUNTS replacement and the
  three-boot Q15 procedure.
- [Firmware reviews](firmware-1.1.md) and [the 1.2 follow-up](firmware-1.2.md)
  describe version-specific behavior. [Source revisions](sources.md) identify
  the binaries, SDKs and ROM sources behind the register-level contracts.
- [Pruebas del backend](backend-implementation-plan.md) and
  [resumen de arquitectura](corpus.md) provide overviews in Spanish.

When implementing a Z80 call, use the jump-table contract for the target ROM.
Socket, file and directory handles are all bytes in register `A`, with their
own close operations. C wrapper signatures describe the C calling convention.
