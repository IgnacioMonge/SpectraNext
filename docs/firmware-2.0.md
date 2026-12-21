# Firmware 2.0 beta on Classic 48K

These features later reached stable 2.0 and 2.1. The driver enables them on
the [reviewed builds](sources.md#ota-review-2026-12-21). The rest of this
page records the beta review.

Reviewed on 2026-11-29. The production OTA was `1.5-540277fd` and beta
was `2.0-79607872`. The latest SDK commit was `f62819b1`. The controller
in the earlier `1.6-5fa04408` OTA reports **`1.5-64bb0624`** from operation
15. Capability checks for XFS and the async engine therefore inspect the
live ABI. The reviewed 2.0 image reports its own tag. [Image hashes and SDK](sources.md#ota-and-sdk-review-2026-11-29).

| Application feature | Stable 1.5 | Beta 2.0 |
| --- | --- | --- |
| Engine input, excluding NUL | 127 bytes, operation 6 | 511 bytes, operation 22 |
| Output path / engine arguments | 127 / 255 bytes | 127 / 255 bytes |
| Asynchronous engine | Channels 0 and 1, legacy layout | Both channels, extended layout |
| XFS directory cursor | Four-byte opaque position | Same |
| XFS size/free by mount slot | `SPXN_ENOTSUP` | 32-bit KiB, including zero |
| IPv4 ICMP Echo | `SPXN_ENOTSUP` | One validated exchange to a unicast address |
| Controller input | HID state, five Kempston bits | Eight Kempston bits, USB keyboards and joystick profiles |
| I/O expander updater | `SPXN_ENOTSUP` | Explicit request or read-only status/progress |
| Persistent configuration | Copy, find/create section, read/write string, commit/abandon | Same |

## Engine, URLs and storage

Operation 22 takes HL=input, DE=output and BC=arguments. Its mailbox fields
start at offsets `$000`, `$200` and `$280`, with the error at `$380`. The
legacy error is at `$200`. Each channel keeps its own outstanding request.
Use channel 1 when the program also needs the normal channel-0 controller
services. The SDK documents the latest layout under “1.6 or newer”. The
extracted 1.6 image only implements operation 6. [SDK header](https://github.com/spectranext/spectranext-sdk/blob/f62819b160892d6bc02db821fe84814d7e1b33d5/include/spectranext.h) · [ROM marshalling](https://github.com/spectranext/rom/blob/b40d093e4381649feb097a81ef303612703b2c39/rom/spxcontroller.asm#L318).

Beta 2.0 dispatches `jsonpath` / `json`, `xpath`, `cp`, `rm`, `lz4`, `zip`
and `image`. Applications can use an HTTPS mount, process a downloaded
catalog or page, extract a ZIP member, or convert PNG/JPEG into a Spectrum
screen. The OTA notes also announce itch.io support. The SDK and engine
dispatch table expose the general HTTPS and file operations for this work.
A full itch.io download has separate service-side requirements and awaits
an end-to-end test. [HTTP filesystem](https://docs.spectranext.net/filesystem/https-fs) · [Engine API](https://docs.spectranext.net/api/enginecall).

The HTTP provider builds the final URL in a 512-byte field and its mount
base in 256 bytes. The final URL includes scheme, host and path. A longer
engine input does not enlarge ordinary XFS OPEN or RENAME fields, which
still allow 127 name bytes. To read a longer signed URL, mount its host and use
[`spxf_open_long()`](storage.md#long-paths-and-signed-urls). `spxengine_call()`
with `cp` copies the file to local XFS instead. The 1.6 and 2.0 XFS module pages are identical
(SHA-256 `79956165c831f7a7a24ab6d8911dc923525242cfa2ea435e3c40fecdbcbdfa67`).
The public SIZE/FREE dispatcher moved from `$0D68` to `$0D8A`. The native
guard checks both the CALL target and the slot-indexing code. [Storage ABI](storage.md).

## Input and accessory control

Read `spxinput_kempston()` in a game loop. Bits 0 through 7 are Right,
Left, Down, Up, Fire 1, Fire 2, Fire 3 and Start. The RP2350 action lookup at
`0x103208E0` maps the same actions as the bundled joystick configuration UI.
Profiles are configured in the cartridge web tools. Connected pads combine
into one logical byte. Programs that already read Spectrum keys also receive
supported boot-keyboard input through the usual matrix. [Controller profiles](https://docs.spectranext.net/device/joystick) · [USB keyboards](https://docs.spectranext.net/device/usb-keyboard).

Operation 14 returns eight bytes at HL. They include HID state, enabled
flag, Kempston byte and little-endian USB VID/PID at offsets 4 and 6.
Operation 23 reads one action byte at HL and returns two bytes in place.
Action 0 polls. Action 1 requests the accessory firmware update. The
boot module starts once at `$2112` and polls via `$2116` while state is 3.
The RP2350 handler at `0x1008104C` returns state and progress. The public
API exposes both actions. The test TAP uses only action 0. [I/O expander](https://docs.spectranext.net/device/io-expander).

## Configuration

The SDK exposes module FE configuration transactions. Page 08 is identical
in all three reviewed OTAs (SHA-256 `1499a624543ba24fe03dc0e1a7dcd961a8c7b3f4cf7b52d972856697c5484fb6`).
The driver admits the distinct 1.5 stable and 2.0 build identities. Its getter
bounds reads and verifies the enclosing section and terminator before copying
into Spectrum RAM. Tests operate on a RAM fixture. [Program settings](api.md#persistent-program-settings).

## Reproduce

From the project root with z88dk on PATH, fetch and unpack the official OTA.
Pass the resulting directories to the CPU tests. On Windows, substitute the
installed Python 3 executable for `python3`.

```sh
python3 tools/firmware_ref.py fetch beta
python3 tools/firmware_ref.py build build/firmware/downloads/beta-2.0-79607872-SPECTRAN.EXT
python3 driver/tests/test_input_ota.py build/firmware/2.0-79607872
python3 driver/tests/test_spxf_space_rom.py --beta2-flash build/firmware/2.0-79607872/z80/flash.bin
python3 driver/tests/test_spxcfg_rom.py
make -C driver check beta2-proof cursor-space-proof
```

On the cartridge, load `driver/build/beta2-proof.tap` with Wi-Fi connected.
It reports firmware, controller and expander status, then pings the configured
gateway. If the ROM supplies no usable gateway (for example `255.255.255.255`),
the TAP displays `Target IPv4:`. Type the router address and press ENTER.
`PASS BETA2 NATIVE ICMP` requires a valid reply and a successful close.
With the stable ROM it checks the unsupported paths. On the physical beta
cartridge, the operator entered `192.168.0.1` at the prompt and the native
TAP verified the router's Echo Reply in one frame. The separate SDK diagnostic
also passed against that router. [Cartridge results](status.md#icmp-echo-to-the-lan-router-2026-11-29).

Verification on 2026-11-29 included all 102 isolated API links, the six
library footprint checks, the real OTA identity and peripheral handlers,
and SIZE/FREE dispatch from each of the three official flash images.
FuseX 1.10.1-fusex-0.3 on Classic 48K reported `1.5-540277fd` and
`PASS BETA2 STABLE FALLBACK`. CPU tests model the RP2350 response and
paging hardware. A Z80 replay of the served TAP supplied a broadcast gateway,
rejected a typed broadcast, and accepted the router address from the terminal.
