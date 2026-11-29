# SpectraNext

C and Z80 assembly drivers for the **Spectranext network cartridge** on a classic
ZX Spectrum. Build an application that uses cartridge sockets and XFS, or bring
an existing 48K program to the cartridge.

[Build and link](#build-and-link) · [Run a TAP on hardware](#run-a-tap-on-hardware) · [Applications](#applications-using-spectranext) · [Documentation](docs/README.md)

## What you can build

| Capability | Use it for | Read more |
| --- | --- | --- |
| TCP and DNS | Connect to a server or accept an incoming connection | [TCP API](docs/api.md#tcp-api-and-state) |
| XFS storage | Open, seek, commit and replace local files. Mount HTTP(S) resources for read-only access | [XFS and VFS](docs/storage.md) |
| UDP, SNTP and TLS | Send datagrams, get UTC time or open a hostname-based TLS session | [UDP, time and TLS](docs/api.md#udp-time-and-tls) |
| Controller services | Read firmware information, manage Wi-Fi or submit an engine request | [Controller calls](docs/cart.md) |
| Application delivery | Launch directly from HTTP(S) or install a package into local XFS | [Application delivery](docs/delivery.md) |

`spectranext.lib` pulls in the operations your program calls and their
dependencies. Existing applications that need the compact `esx_*` interface
can also build `spectranext_xfs.lib` with their own memory layout.

## Firmware 2.0 beta

On a physical cartridge, the native IPv4 ping test verified an ICMP Echo Reply
from a LAN router. Applications can submit up to 511 input bytes on either
asynchronous engine channel and query total and free space on XFS mounts.
They can also read the extra Kempston buttons and USB gamepad status, and
start or monitor I/O expander firmware updates. Per-app settings work on both
beta 2.0 and stable 1.5. [Firmware 2.0 beta guide](docs/firmware-2.0.md).

## Requirements

- A classic ZX Spectrum running in 48K mode with the Spectranext cartridge.
- For normal use, install the latest stable Spectranext firmware. Follow the
  [official update guide](https://docs.spectranext.net/tutorials/updating-software)
  and select the Stable channel.
- z88dk with the `+zx` target and `sdcc_iy` ABI, GNU Make, a host C compiler
  and Python 3.9 or later. The [toolchain guide](docs/toolchain.md) covers setup
  on Windows, macOS and Linux.

Call the driver from foreground code and keep its buffers in Spectrum RAM
at `$4000` or above. See [hardware and memory](docs/identity.md) and
[the paging contract](docs/memory.md) before writing assembly or placing
overlays.

## Build and link

From the repository root, check the host tools and build the native archive.

```sh
tools/dev doctor
make -C driver library
```

In PowerShell, invoke the launcher as `tools\dev.cmd doctor`. The archive
is written to `driver/build/lib/spectranext.lib`.

Save this example as `detect.c` in the checkout root.

```c
#include <stdio.h>
#include "spxn.h"

int main(void)
{
    if (spxn_detect() == 1) {
        puts("Spectranext detected");
        return 0;
    }
    puts("Spectranext cartridge required");
    return 1;
}
```

Compile it to a TAP.

```sh
zcc +zx -clib=sdcc_iy -Idriver detect.c -Ldriver/build/lib -lspectranext -o detect -create-app
```

For a complete driver check, run `make -C driver check`. It runs offline host
tests, Z80 ABI and link checks, and the installer harness. For an existing
application, follow the [porting guide](docs/porting.md) for backend selection,
the compact adapter, and release packaging.

## Run a TAP on hardware

Power off the Spectrum before inserting or removing the cartridge or connecting
its USB-C cable. With the cartridge on your Wi-Fi network, prepare the file and
start the TNFS server on the host.

```sh
tools/dev bootstrap-tnfs
tools/dev deploy detect.tap --name detect.tap
tools/dev tnfs
```

Use the address printed by the TNFS server. On the Spectrum, mount the server
and select its slot before loading the tape.

```basic
%mount 3,"tnfs://<host-ip>/"
%fs 3
%tapein "detect.tap"
LOAD ""
```

The TAP prints `Spectranext detected` on supported hardware. The
[development guide](docs/toolchain.md#tnfs-normal-hardware-transport) covers
server setup, FuseX, and the network and storage proof TAPs.

## Applications using Spectranext

| [Shatranj](https://github.com/IgnacioMonge/shatranj) | [SpecTalkZX](https://github.com/IgnacioMonge/spectalkzx) | [Mirror Shift](https://github.com/IgnacioMonge/MirrorShift) |
| --- | --- | --- |
| ![Chess match in progress on Spectranext](https://raw.githubusercontent.com/IgnacioMonge/shatranj/main/docs/screenshots/shatranj-1.4-spectranext-match-game.png) | ![SpecTalkZX connected to IRC on Spectranext](https://raw.githubusercontent.com/IgnacioMonge/spectalkzx/main/images/snapshot-connected.png) | ![Reversi match over MQTT on Spectranext](https://raw.githubusercontent.com/IgnacioMonge/MirrorShift/main/docs/screenshots/mirrorshift-1.0-spectranext-game.png) |
| Online chess with cartridge matchmaking. | IRC client with bookmarks stored in local XFS. | Networked Reversi over direct TCP or MQTT. |

## Hardware evidence

The cartridge tests cover inbound and outbound TCP, XFS file operations,
non-blocking controller requests and mount-slot selection. In the MOUNTS
regression, reopening a replaced file returned the new bytes immediately
and after cycling the Spectrum's power. The
[hardware evidence](docs/status.md) lists what was tested on each known build
and which cases still need hardware verification.

## Find the right guide

| If you want to… | Start here |
| --- | --- |
| Call the driver from C | [C API guide](docs/api.md) |
| Choose modules, build flags or an overlay layout | [Driver integration](docs/driver.md) |
| Bring an existing application to the cartridge | [Porting](docs/porting.md) |
| Run diagnostics or serve a build over the network | [Toolchain and development](docs/toolchain.md) |
| Check ROM registers, paging or firmware differences | [Documentation index](docs/README.md) |

Source for the driver, installer and proof TAPs lives in [`driver/`](driver/).
Host commands and packaging utilities live in [`tools/`](tools/). See the
[changelog](CHANGELOG.md) for changes.

## License

SpectraNext's original code and documentation are available under the
[MIT License](LICENSE). The installer font retains its
[third-party terms and attribution](THIRD_PARTY_NOTICES.md).
