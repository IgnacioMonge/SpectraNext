# Identity

**Spectranext** is a network **cartridge** for a classic ZX Spectrum
(edge connector). It is Spectranet-compatible at the ROM jump table.

This folder is named `SpectraNext`. Same device. Official spelling is
Spectranext.

**Spectranet** is the original cartridge. Our socket ABI is that ROM
contract.

**ZX Spectrum Next** (TBBlue) is a **different computer**. This
workspace is not a Next target. Do not use NextRegs, Layer 2, sprites,
Next UART, or `.nex` delivery.

## What the Z80 sees

The cart contains an RP2350 (ROM, W5100 emulation, sockets, XFS, USB,
TLS) and an ESP32-C3 (Wi-Fi). They talk to each other on the cart.
The Z80 never sees AT commands, `+IPD`, or `CIPMODE`.

The Z80 talks to the cart through the **jump table** (`HLCALL` /
`IXCALL`). Do not program the emulated W5100 registers.

## Not a UART

Other sibling ZX titles reach the network through a UART byte pipe
and an ESP-AT modem. That stack does not exist here.

There is no `AT+CIPSTART`, no `AT+CIPSEND`, no `+IPD,link,len:`.
Bytes arrive with `RECV` after `POLLFD` reports `POLLIN`. Wi-Fi is
`$3EF0` or the cart’s own UI.

A comms layer in this tree sits at the jump table. Application
session, MQTT grammar, and game wire stay in each application.

## Host

After the cart initialises, the machine is in **48K** mode.

| Machine | Cart switch |
| --- | --- |
| 48K, 128K | `48k>` |
| +2, +3 | `<+3` |

Wrong switch can strain VIDEO on a 48K. Insert and remove the cart
with the Spectrum powered off.

Wi-Fi is **2.4 GHz** only. IP is via DHCP. The NMI “configure network”
menu does not apply IP settings.

The large **Magic** button is **NMI** (their menu; long press reboots).
Do not install our own NMI handler. Treat it as a hard pause.

USB-C in device mode exposes one CDC named `spectranext` (console, `spx`, GDB).
Firmware 1.1 adds USB host storage/controllers on revision C and optional
DivMMC coexistence, including an `esxdos://` VFS mount, on earlier boards too.
Those features do not change this backend's Classic 48K target or add a direct
esxDOS/SD seam. See [the versioned assessment](firmware-1.1.md). The firmware
also maps a subset of eSXDOS `RST $08` calls to VFS without DivMMC; that
compatibility layer is for existing software, not a backend seam
([recheck](firmware-1.2.md#recheck-2026-10-29)).

On revision B, configure DivMMC compatibility with DivMMC removed/disabled,
then disconnect all power before connecting both devices. The vendor warns
of a dangerous bus conflict otherwise; follow the official
[DivMMC guide](https://docs.spectranext.net/device/divmmc-compatibility) before using that setup.

Do not depend on DivMMC or an SD card.

## This workspace

This repository is standalone. It is not a compile target of
sampleboard or any other tree. Consumer trees stay untouched until the
standalone proof TAP passes on hardware and that tree is explicitly
authorized. The permitted integration surface is then only the one in
`driver.md`; backend source remains here.
