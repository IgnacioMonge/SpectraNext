# SpectraNext

Spectranext is a Wi-Fi cartridge for the classic ZX Spectrum. A Spectrum in
48K mode can load software from a web server, join an IRC channel or play a
game with another Spectrum. Settings and saved games can live in the
cartridge's own flash filesystem (XFS).

This repository contains the C and Z80 assembly drivers behind the applications
below, programming guides, firmware compatibility notes and results from tests
on physical hardware.

[Official cartridge manual](https://docs.spectranext.net/) · [Project documentation](docs/README.md) · [Arquitectura en español](docs/corpus.md)

## Find the right guide

| What would you like to do? | Where to start |
| --- | --- |
| Set up a cartridge | [Supported Spectrum models](docs/identity.md#host) · [First boot](https://docs.spectranext.net/tutorials/getting-started) · [Connect to Wi-Fi](https://docs.spectranext.net/tutorials/connecting-wifi) |
| Find software to run | [Games, IRC and instant messaging](#applications-using-spectranext) · [Browse the Resource Index](https://docs.spectranext.net/tutorials/navigating-resources) |
| Load or save files | [Mount a computer or web server](https://docs.spectranext.net/tutorials/setting-up-mounts) · [How XFS stores files](docs/storage.md) |
| Check a firmware feature | [SDK and firmware 2.1](docs/firmware-2.1.md) · [Cartridge test results](docs/status.md) · [Changelog](CHANGELOG.md) |
| Write or port a program | [Build your first TAP](docs/driver.md#build-your-first-tap) · [Examples](examples/README.md) · [C API](docs/api.md) · [Port an existing application](docs/porting.md) |

## Applications using Spectranext

Open **Resource Index** in the cartridge launcher to browse published software
on the Spectrum. The project pages below describe how to run each application.

<table>
<tr>
<td width="50%" valign="top">
<a href="https://github.com/IgnacioMonge/shatranj"><img src="docs/assets/apps/shatranj.png" alt="Chess match in progress in Shatranj" width="100%"></a><br>
<b><a href="https://github.com/IgnacioMonge/shatranj">Shatranj</a></b><br>
Online chess with cartridge matchmaking.
</td>
<td width="50%" valign="top">
<a href="https://github.com/IgnacioMonge/spectalkzx"><img src="docs/assets/apps/spectalkzx.png" alt="SpecTalkZX connected to the Libera Chat IRC network" width="100%"></a><br>
<b><a href="https://github.com/IgnacioMonge/spectalkzx">SpecTalkZX</a></b><br>
IRC client with bookmarks stored in local XFS.
</td>
</tr>
<tr>
<td width="50%" valign="top">
<a href="https://github.com/IgnacioMonge/MirrorShift"><img src="docs/assets/apps/mirrorshift.png" alt="Reversi match in progress in Mirror Shift" width="100%"></a><br>
<b><a href="https://github.com/IgnacioMonge/MirrorShift">Mirror Shift</a></b><br>
Networked Reversi over direct TCP or MQTT.
</td>
<td width="50%" valign="top">
<a href="https://github.com/IgnacioMonge/ouija"><img src="docs/assets/apps/ouija.png" alt="OUIJA! showing a private chat beside its contact list" width="100%"></a><br>
<b><a href="https://github.com/IgnacioMonge/ouija">OUIJA!</a></b><br>
Instant messaging with a public lobby and private peer-to-peer chats.
</td>
</tr>
</table>

## Requirements

These drivers target 48K mode on the ZX Spectrum 48K, 128K, +2 and +3.
Check the cartridge switch position for your model. Power off the Spectrum
before inserting or removing the cartridge or connecting its USB-C cable.
Use a 2.4 GHz Wi-Fi network and the Stable firmware channel for everyday use.
[Switch positions](docs/identity.md#host) · [Firmware updates](https://docs.spectranext.net/tutorials/updating-software).

### SDK and firmware 2.1

Spectranext Vault lets a program save an access token and ask for approval
when it needs to read it again. A QR code lets you enter the token on a phone.
An HTTPS mount can use the approved token to read private files. Driver API
0.19.0 exposes all five Vault operations. [SDK 2.1 review](docs/firmware-2.1.md) · [Buildable Vault example](examples/vault/vault.c).

### Features introduced in firmware 2.0

Starting with the reviewed 2.0 builds, programs can ping an IPv4 host, submit up to 511 input
bytes on either asynchronous engine channel, and query total and free space
on an XFS mount. Firmware 2.0 also exposes extra Kempston buttons and I/O
expander firmware updates. USB gamepad status and per-app settings work on
stable 1.5 as well. [Firmware 2.0 guide](docs/firmware-2.0.md) · [Build and run the ping TAP](driver/icmp_proof/README.md) · [Ping from C](docs/api.md#ping-and-input-on-firmware-20-and-later).

### Hardware evidence

The hardware log covers TCP connections in both directions, files reopened
after a Spectrum power cycle, and asynchronous controller requests. On beta
2.0 the native ping test verified an ICMP Echo Reply from a LAN router. The
log records the test conditions and the cases still awaiting a cartridge run.
[Hardware test log](docs/status.md) · [Firmware and SDK sources](docs/sources.md).

## What you can build

Programs can use TCP, UDP, DNS, network time and TLS. They can read assets
from an HTTPS mount and keep writable files in local XFS. The driver links
only the operations a program calls and their dependencies.
[Network connections](docs/sockets.md) · [Files and mounts](docs/storage.md) · [Controller services](docs/cart.md).

### Build and link

The first C example detects the cartridge and builds a Spectrum tape image,
`detect.tap`. The walkthrough includes the source and z88dk commands for a
classic 48K target. Further examples read the cartridge status, make an
HTTPS request, keep a file in flash and fetch network time.
[Build your first TAP](docs/driver.md#build-your-first-tap) · [Examples](examples/README.md)
· [Toolchain setup](docs/toolchain.md#sdk-and-build-prerequisites) · [Official Spectranext SDK](https://github.com/spectranext/spectranext-sdk).

### Run a TAP on hardware

Serve the TAP from your computer over Wi-Fi using TNFS, mount the server on
the Spectrum and load the tape from BASIC. For distribution, an application
can launch from an HTTPS resource or install to local XFS.
[Load the example on hardware](docs/driver.md#load-the-example-on-hardware) · [Test a build in FuseX](docs/toolchain.md#fusex) · [Package an application](docs/delivery.md).

## License

SpectraNext's original code and documentation are available under the
[MIT License](LICENSE). The installer font retains its
[third-party terms and attribution](THIRD_PARTY_NOTICES.md).
