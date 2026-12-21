# ICMP echo with the official SDK

This standalone 48K TAP uses the official SDK's `socket(AF_INET, SOCK_RAW,
IPPROTO_ICMP)`, `sendto`, `poll_fd`, `recvfrom` and `sockclose`. The
hardware test targets firmware `2.0-79607872` with SDK
[`f62819b1`](https://github.com/spectranext/spectranext-sdk/commit/f62819b160892d6bc02db821fe84814d7e1b33d5).
Current builds use the paged classic sccz80 libraries from SDK 2.1. The
standalone probe accepts firmware 2.0 and 2.1.

## Run on the cartridge

[Build the TAP](#rebuild-and-check) and serve it from your computer. In
PowerShell, use `tools\dev.cmd` instead of `tools/dev`.

```sh
tools/dev bootstrap-tnfs
tools/dev deploy driver/build/icmp-proof.tap --name PING20.tap
tools/dev tnfs
```

With the cartridge connected to Wi-Fi, load it from BASIC. Replace `<host-ip>`
with the address printed by `tools/dev tnfs`.

```basic
%mount 3,"tnfs://<host-ip>/"
%fs 3
%tapein "PING20.tap"
LOAD ""
```

The screen prints the firmware build. Enter the IPv4 address of a LAN machine
that answers ping, or press ENTER to use the displayed gateway. The TAP sends
one 16-byte Echo Request and polls for up to 250 frames (about five seconds
at 50 Hz). A synchronous firmware call can extend that time.

**`ICMP ECHO VERIFIED`** means the socket closed successfully after a matching
Echo Reply. The TAP checks the source reported by `recvfrom`, ICMP checksum,
identifier, sequence and payload. If an IPv4 header is present it also checks
its bounds, checksum, protocol and addresses. Other packets are skipped
until timeout. The screen gives the reply address, length and round-trip time
in Spectrum frames. Keep the complete screen for the hardware report. A
timeout is inconclusive. Older firmware exits before opening a socket.

## Rebuild and check

From the repository root, with z88dk and the host C compiler available:

```sh
git clone --branch 2.1 https://github.com/spectranext/spectranext-sdk.git driver/build/icmp-sdk
make -C driver icmp-proof
```

The target runs the packet and probe host checks and generates
`driver/build/icmp-proof.tap`. To use another checkout of the same SDK,
set `ICMP_SDK` to its path; the default also honors `SPECTRANEXT_SDK_PATH`.
Host tests exercise the SDK success and error contracts and the 16-bit
frame-counter wrap. On 2026-11-29 the physical cartridge reported
`ICMP ECHO VERIFIED` against the LAN router. [Hardware record](../../docs/status.md#icmp-echo-to-the-lan-router-2026-11-29).

## Earlier register-based probe on the cartridge — 2026-10-02

The physical probe opened descriptor `15` with `CF=0` and recorded these
hexadecimal register values:

| Bank | Before MR/SR/PROTO | After MR/SR/PROTO |
| --- | --- | --- |
| 0 | `02 22 00` | `02 22 00` |
| 1 | `00 00 00` | `03 13 00` |
| 2 | `00 00 00` | `00 00 00` |
| 3 | `00 00 00` | `00 00 00` |

It printed `ICMP MODE NOT CONFIRMED`, `NO PACKET SENT`, closed with
`CF=0 A=13`, printed `ICMPPROBE DONE` and returned to BASIC. That run
confirmed the older probe's no-send path.

The selected bank advertises mode `03`, but status `13` is the W5100 TCP INIT
code rather than IPRAW `32`, and protocol remains `00` rather than ICMP `01`.
These registers did not establish ICMP mode on the firmware used in October.

Source commit: `1c740b52d6fa8f464f6865f922a6ef37db76dd23`.
TAP SHA-256:
`77b59cf8eebdbfdf6fb5d7b1e178f67f2e81e1e18f99df238bc0a255304a0273`.
User-supplied evidence image SHA-256:
`acb256bc1524a98323e5ead27c1cea104e0b39062928098b9d5fc7a21919bede`.

Sources: [original socket allocation](https://github.com/spectrumero/spectranet/blob/12c167d99e1fd5bfd04f50da6cf4a062285e138b/rom/w5100_sockalloc.asm),
[original send/receive](https://github.com/spectrumero/spectranet/blob/12c167d99e1fd5bfd04f50da6cf4a062285e138b/rom/w5100_rxtx.asm),
[WIZnet IPRAW framing](https://github.com/Wiznet/ioLibrary_Driver/blob/master/Ethernet/socket.c),
[WIZnet socket states and protocol identifiers](https://github.com/Wiznet/ioLibrary_Driver/blob/master/Ethernet/W5100/w5100.h),
[ICMP Echo](https://www.rfc-editor.org/rfc/rfc792).
