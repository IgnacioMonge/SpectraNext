# Firmware image reference

`tools/firmware_ref.py` unpacks a vendor `SPECTRAN.EXT` and disassembles every
component, so programs can be checked against the code the cartridge runs.
Its output is reference material, not canon. A fact read from it binds only
under item 4 of [sources.md](sources.md): for one entry, with the build ID
recorded beside the claim. The surface documents (`cart.md`, `memory.md`,
`sockets.md`, `storage.md`, `wifi.md`) are not changed by this page.

## Use

```bash
python tools/firmware_ref.py fetch stable
python tools/firmware_ref.py build build/firmware/downloads/1.5-540277fd-SPECTRAN.EXT
python tools/firmware_ref.py diff build/firmware/1.4-32d4e8c5 build/firmware/1.5-540277fd
python tools/firmware_ref.py check build/firmware/1.5-540277fd
```

- `fetch stable|beta` reads the OTA manifest the firmware itself polls
  (`ota-updates` or `ota-updates-beta`, JSON `{"file", "timestamp"}`),
  downloads the image to `build/firmware/downloads/` and rejects it unless its
  header digest matches.
- `build` writes `build/firmware/<version>/`. It needs `z88dk-dis` (z88dk)
  and the `capstone` Python package. It replaces an earlier build of the same
  version, and refuses to empty any other directory. A build takes about
  10 s and writes about 64 MB.
- `diff` compares two builds' `manifest.json`: changed components, Z80 pages,
  jump-table targets, new controller operations and extracted files.
- `check BUILD [--accept]` extracts the facts the driver depends on (the
  `SPECTRANEXT`, `SETPAGEA`, `HLCALL` and `IXCALL` code, the channel-0 submit
  helper, controller
  operations with their handler hashes and copy sizes, the matchmaking layout
  and the RP2350 dispatch cap, and whether each XFS path handler stores the
  mount slot), as hashes and shapes without vendor bytes. It
  compares them with the baseline `tools/firmware_facts.json`
  (`1.5-540277fd`) and exits 1 when a fact changes or the baseline is missing.
  `--accept` rewrites the baseline from the build.

On a new OTA release: `fetch`, `build`, `diff` against the previous build and
`check` against the baseline, then review the changed Z80 pages, controller
operations and mailbox commands against the surface documents. Record behavioural findings in a versioned
review such as [firmware-1.2.md](firmware-1.2.md).

`build/` is ignored by Git. The vendor declares no licence for the firmware,
so images and listings stay local and are not redistributed. The image also
embeds a crash-reporting key; do not copy it out of `strings.txt`.

## Output

| Path | Contents |
| --- | --- |
| `README.md`, `manifest.json` | Component map, hashes, module table, jump-table targets, controller operations, RP2350 console commands, file list |
| `z80/flash.bin`, `z80/pageNN_*.asm` | The 32 flash pages; each non-empty page disassembled at its mapped address, with jump-table names |
| `z80/controller_page48.asm` | Controller page `$48` at `$2000`, handlers labelled `op_NN` |
| `romfs/` | Embedded `/bin` and `/sys` files; dot commands and every TAP block disassembled, BASIC detokenised |
| `rp2350/` | Application and bootloader images; Thumb-2 listings of code and RAM-copied sections |
| `rp2350/selftest/z80/` | The 52 Z80 self-test programs, disassembled at `$8000` |
| `rp2350/selftest/basic/` | The 19 BASIC self-test programs as TAP files and listings |
| `esp32c3/` | Bootloader and application images, RV32IMC listings per code segment, web UI files (`web/`, also gunzipped) |
| `strings.txt` | Printable runs of 6 or more bytes with their container offset |

ARM and RISC-V listings are linear sweeps without symbols. Call targets get
`sub_<address>` labels, and loads of string addresses are annotated with the
text. Data inside code ranges also decodes as instructions.

The self-test programs exercise the cartridge API from Z80 code and BASIC:
detection, controller status, Wi-Fi scan, name resolution, XFS, HTTPS, TLS
and SSH sockets, SFTP, the JSON and XPath engines, DivMMC and esxDOS
compatibility. They are worked examples of the calls our programs make. They
report `TEST_RESULT` text to the RP2350 through `out ($043B)`, the cartridge
stdout port (for example `channels.asm` `$80D0`–`$80DA`).

## Container format

Verified on `beta-1.4-5217bab9` (SHA-256
`5a8f5f415e7701220adda1213fb9c0d6f3aa78f33e8a31b478ba00f949b7e42e`) against
the RP2350 validator (`0x1007EDA0`) and the bootloader installer. The
container is a flash image: file offset `f` is installed at RP2350 flash
offset `$20000 + f` (XIP `0x10020000 + f`).

| Offset | Size | Field |
| --- | --- | --- |
| `0x00` | 4 | `MXNS` |
| `0x04` | 2 | Format; must be 1 |
| `0x06` | 32 | SHA-256 of everything from `0x21000` to the end |
| `0x26` | 4 | Length of that region; 1 to `0x3BF000`, and file size = length + `0x21000` |
| `0x2A` | 4 | Flags. Bit 0, "protected-settings support", is required by the validator and the bootloader |
| `0x2E` | 4 | Build timestamp. The OTA manifest `timestamp` is this value (1793666049, 2026-11-03 00:34:09 UTC) |
| `0x32` | 4 | Wi-Fi build timestamp (2026-11-02 23:40:31 UTC); equals the ESP32-C3 metadata timestamp |
| `0x36` | 64 | Version, NUL-terminated (`1.4-5217bab9`); sent as `fw=` in the OTA query |
| `0x76` | — | Release note, NUL-terminated |
| `0x1000` | `0x20000` | Z80 Spectranet flash, 32 pages of 4 KiB |
| `0x21000` | to end | RP2350 application; the other images are data inside it |

The digest covers only the RP2350 region. The header and the Z80 flash are
not hashed, although the bootloader installs them too.

### Update path

1. The application polls the manifest and compares its `timestamp` with
   field `0x2E` of the installed container (XIP `0x10020000`). An older
   remote is ignored and an identical one skipped.
2. It downloads `/OTA/SPECTRAN.EXT` and validates it. On success it posts the
   Z80 message "Update is ready, do .spx upgrade to install".
3. `.spx upgrade` reaches mailbox command 12 (controller op `$0C`). It needs
   bootloader version 7 or later, and leaves an `RDPU` record in PSRAM.
4. The bootloader validates the file again. It then copies it to flash
   `$20000 + f`, writing only changed 256-byte pages. It skips the 4 KiB at
   flash `$40000` (container `0x20000`, Z80 page `$1F`) unless that sector
   is erased, so the configuration survives updates. Finally it checks the
   SHA-256 and deletes the file.

The application updates the bootloader itself from its embedded copy, and
reflashes the ESP32-C3 when the ESP's `MFIW` metadata timestamp differs from
field `0x32` (`0x6AE91F6F` in `1.4-5217bab9`, `0x6AF06191` in `1.4-32d4e8c5`).
It uses esp-serial-flasher over UART0 at
115200 baud. While it does so, controller status byte B is 1 and the Z80
shows "Wi-Fi module is being updated".

## Build 1.4-5217bab9

| Component | Offset | Size | SHA-256 (prefix) | Identification |
| --- | --- | --- | --- | --- |
| Z80 flash | `0x1000` | 131072 | `28b86356` | Module headers |
| RP2350 application | `0x21000` | 3537324 | `46767856` | Pico SDK 2.2.0 binary info: `spectranext`, board `spectranext_pga2350`, `Oct 25 2026` |
| RP2350 bootloader copy | `0x120D00` | 54244 | `8453b0d5` | `spectranext-bootloader`, linked at `0x10000000`, `Oct 15 2026`; version 9 at `+0xFFC0` |
| ESP32-C3 bootloader | `0x130D00` | 21104 | `dc6850ab` | Flashed at ESP offset `0x0` |
| ESP32-C3 partition table | `0x135F70` | 3072 | — | Flashed at `0x8000`: `metadata`, `nvs`, `phy_init`, `factory` (2 MiB), `coredump`, `ssh_nvs`, `web` (SPIFFS, 256 KiB) |
| ESP32-C3 application | `0x136B70` | 1409840 | `700bc6d8` | Flashed at `0x10000`; `spectranetng-wifi`, version `fb88b532-dirty`, Oct 28 2026 |
| ESP32-C3 web partition | `0x28EEA0` | 262144 | — | Flashed at `0x230000`; SPIFFS with the gzipped web UI |
| ESP32-C3 metadata | `0x2CEEA0` | 512 | — | Flashed at `0x9000`; magic `MFIW`, timestamp at `+8` |
| Embedded file table | `0x2CF0B4` | — | — | `/bin` (13 dot commands), `/sys/SPXBR128.TAP`, `/sys/SPXBR48.TAP`, `/sys/index.tap`, `/sys/authors.txt` |
| Self-test programs | `0x2EE698` | — | — | 52 Z80 programs and 19 BASIC TAPs, run by the console `self-test` |
| Controller page `$48` | `0x37E1C0` | 895 | `9cefc599` | Initial image of RAM `0x2002C4DC` |

The RP2350 code ends with a veneer block at `0x10133148`–`0x101331EF`. An
init table, a GNU build-ID note and a 256-byte BOOTRAM routine
(`0x10133260`, copied to `0x400E0000`) follow. Read-only data starts at
`0x10133400`.

## Build 1.4-32d4e8c5

Beta of 2026-11-08: SHA-256
`b606b605e42180b73fe6a13eeefc51148776dd45e10bdbd8dc0ad48e34ec7d97`, 3672876
bytes, with the same release note as `1.4-5217bab9`. `firmware_ref.py check`
reports no driver fact changed. In a byte comparison with `1.4-5217bab9`, only
the ESP32-C3 application and its web files change behaviour. The rest of this
page applies to both builds. Its addresses are from `1.4-5217bab9`, and
everything after the ESP32-C3 application sits `0x180` bytes later in the
container.

| Component | Difference from `1.4-5217bab9` |
| --- | --- |
| Z80 flash | Only the build hash in page `$03` at `$2B5E` (tag at `$2B5A`) |
| Controller page `$48` | Only the build hash at `$2377` (tag at `$2373`); the tag now equals the OTA tag. The page is at container `0x37E340` |
| RP2350 application | Same instructions. Words pointing past the ESP image move by `0x180`; the three Wi-Fi timestamp words and the 20-byte build ID change |
| RP2350 bootloader | Only the build date (`Nov  8 2026`) |
| ESP32-C3 application | Version `cf9f4fa9-dirty`, 1410224 bytes, Nov 8 2026: the Wi-Fi reporting below |
| ESP32-C3 web files | `relay.js` is new; `admin.html`, `admin.js`, `cdc.js`, `index.html` and `spectranext.js` change: the remote tools below |

The ESP32-C3 bootloader and partition table, the embedded `/bin` and `/sys`
files and the self-test programs are unchanged.

### Wi-Fi reporting

The ESP32-C3 disconnect handler (`0x4200DC70`–`0x4200DD54`) no longer reports
every disconnect to the RP2350. It stays silent and calls `esp_wifi_connect`
once when the host did not ask for the disconnect, no retry is outstanding and
a stored SSID exists. The next disconnect, or a retry that cannot start, is
reported. Got-IP, a host connect and the automatic reconnection clear the retry
count. A host `wifi_disconnect` (op `$04`) skips the retry and stops automatic
reconnection until the next `wifi_connect` (op `$03`).

Controller status byte C therefore keeps its old value during the retry. After
an established link drops, it stays at 3 with the old IPv4, then goes to 2 and
3 if the retry succeeds, or to 0 if it fails. A failing host join stays at 1
through the second attempt. This comes from the listing and has not been
observed on FuseX or the cartridge.

### Remote device tools

The web tools' share button used to relay terminal text. It now bridges the
whole binary debugger stream (`relay.js`, WebSocket subprotocol `spx-rsp-v1`)
to `wss://relay.spectranext.net` after one browser confirmation. The paired
operator can read and change files and memory, run commands, view the screen,
send keys and reset the Spectrum. `?relay=`, `SPECTRANEXT_RELAY_URL` or
`localStorage` can override the relay address. `admin.html` now redirects to
`index.html?remote=1`. The tools disable screen and keyboard unless
`monitor metadata` reports firmware 1.4 or newer.

## Z80 side

### Flash pages

| Page | Module | Mapped at | Role |
| --- | --- | --- | --- |
| `$00` | Core | `$0000` | Fixed page |
| `$01` | — | `$1000` (page A) | Keyboard scan and decode (`$1000`–`$1056`), 42-column print with its font (`$109C`, font `$1257`). Paged by GETKEY, KEYUP and PUTCHAR42 |
| `$02`–`$0F` | `01` utility ROM, `FA` TNFS, `FD` VFS BASIC extensions, `F9` esxDOS shim, `02` Streams, `FC` string table, `FE` Configuration, `FB` snapshot manager, `D7` Spectranext Module, `3D` XFS, `D8` Launcher, `3C` native esxDOS filesystem, `D9` settings, `F0` matchmaking | `$2000` (page B) | Modules |
| `$10`–`$1D` | — | — | Erased |
| `$1E` | — | `$0000`, through port `$053B` | Dot-command runtime |
| `$1F` | — | Page A, or its RAM copy `$DF` | Configuration |

At reset, core `$01AB`–`$01C4` maps page 3 into page A and copies `$1F00` to
`$3E00` (`$F8` bytes) and `$1FF8` to `$3FF8` (8 bytes). In this build
`SPECTRANEXT` (`$3EF0`) jumps to `$0F29`, `HLCALL` to `$0F8C` and `IXCALL`
to `$0F97`.

### Dot commands

`/bin` files are dot commands. `.name args` reaches the esxDOS shim
(page 5 `$20B1`) when no `%` keyword matches. The shim loads
`/bin/<name>` through controller op 8 into RAM pages `$D8`/`$D9`, up to
7680 bytes. It copies the statement to `$D9:$E00` and maps page `$1E` at
`$0000` with `out ($053B),$1E` (page 5 `$20D7`).

Page `$1E` RST 0 then calls `$2000` with HL = the argument text, or 0 for
none. Every command starts `ld a,h / or l`; the bytes `7C B5` are code, not a
magic number. During the call `$1000` is RAM `$C0` and `$3E00` holds the
command line. Page `$1E` also serves RST 8 (an esxDOS API that forwards to
the shim through a bounce buffer, with paths of up to 224 bytes) and RST $10
(print). A missing file reports "No such file"; any other carry reports
"Dot command failed".

Port `$063B` appears to select the page at `$3000`–`$3FFF`; this is inferred
from its use, not documented.

### Configuration page

Page `$1F` at offset `$F00` holds the network settings: gateway `+00`,
netmask `+04`, MAC `+08`, IP `+0E`, flags `+12`, hostname `+13`, DNS
`+24` and `+28`. Configuration module `FE` rewrites the sector. Page 3 copies
it to `$3000` to configure the interface at startup, and the Launcher reads
`+12` bit 3. The start of the page appears to hold a store of
{id, length, items} sections (inferred). Section `$01FF` item 0 is the
default mount, `xfs://ram/`.

### VFS dispatch

The VFS jump-table entries from `UMOUNT` to `RENAME` call
`$0D52`/`$0D68`/`$0D6E`/`$0D81`. The dispatcher takes the function index
from the low byte of the return address minus `$9B` and patches a
`jp $20xx` at `$3FB1`. It then calls the owner module in page B and
restores page B. The owner is found as follows:

- Paths: from an `N:` prefix or `$3F6F`, through `$3F97 + slot`.
- File descriptors: from `$3F9B + fd - $14`.
- Directory handles: from `$3F00 + handle`.

A file descriptor with no owner falls back to sockets: READ to RECV, WRITE
to SEND, VPOLL to POLLFD. `VCLOSE` on a socket descriptor never reaches
CLOSE: `$0DCA` is `ld a,$d5 / jr nz` with no `cp l`. Close sockets with
`CLOSE` (`$3E03`).

### Controller page `$48`

`$0F29` maps page `$48` into page B and calls `$2000` with the operation in
A. An unknown operation returns carry with A = 1. Most operations post a
mailbox command with the same number: `($2FFF) = $FF`, `($2FFE) = op`. They
then spin while `($2FFF) = $FF`, **with no timeout**. The payload is at
`$2800`.

The RP2350 runs two channels on this page. Channel 0 uses command `$FFE`,
status `$FFF` and workspace `$800`. Channel 1 uses `$FFC`, `$FFD` and
`$C00`; only the self-tests use it. Status `$FF` means busy, 0 OK and
1 failed. The RP2350 ignores Z80 writes below offset `$800` of page `$48`.
Page `$49` is a fully writable RAM page.

| Op / cmd | Name | Z80 registers | Notes |
| --- | --- | --- | --- |
| `$00` | get_controller_status | DE → 4 bytes | B = controller (0 not ready, 1 updating Wi-Fi, 2 ready); C = Wi-Fi (0 disconnected, 1 connecting, 2 connected, 3 IP obtained). Only a host connect request (op `$03`, console `wifi-connect`) sets 1; the ESP's automatic reconnection goes from 0 straight to 2; `1.4-32d4e8c5` holds C during one silent retry ([Wi-Fi reporting](#wi-fi-reporting)); IPv4 to (DE) |
| `$01` | wifi_scan | — | A = count (at most 64); waits up to 10 s |
| `$02` | wifi_get_ap | C = index, DE → 71 bytes | SSID, BSSID at +64, RSSI at +70 |
| `$03` | wifi_connect | HL SSID, DE password, BC BSSID or 0 | |
| `$04` | wifi_disconnect | — | The ESP also clears the stored credentials |
| `$05` | dns_gethostbyname | HL host, DE → 4 bytes | 5 s timeout, 3 tries |
| `$06` | enginecall | HL input path, DE output path, BC engine arguments | Engines `jsonpath`/`json`, `xpath` (libxml2), `cp`, `lz4`, `rm`; error in A |
| `$07` | get_message | HL → 128 bytes | Text posted by the RP2350, such as the update notice |
| `$08` | xfs_read | HL → 139-byte request | Path, offset, destination page (`$48` or `$C0`–`$DF`) and length; used by the dot-command loader |
| `$09` / `$0A` | Read / write settings record | HL buffer, BC capacity (`$0A`: exactly 16) | 16-byte record; byte 0 DivMMC owns the port, byte 1 joystick mode (inferred); rejects buffers in `$2000`–`$2FFF` |
| `$0B` | Bootloader info | HL → 10 bytes | Version, mode, upgrade capability |
| `$0C` | Stage `.spx upgrade` | — | A = 5 when the bootloader is too old |
| `$0D` | — | HL = `$8080` | Z80-only wrapper: if the BASIC text at `$8088` is `upgrade`, runs `$0C` |
| `$0E` | USB status | HL → 8 bytes | +0 USB HID state (1 waiting, 2 detected, 3 unsupported, 4 device mode); VID:PID at +4 and +6 |
| `$0F` | Version | HL → buffer | Z80-only: copies the tag from page `$48` itself. OTA `1.4-5217bab9` holds `1.4-82a28c20`, not its container tag; OTA `1.4-32d4e8c5` holds its own |
| 16–20 | Matchmaking | Mailbox in page A | [firmware-1.2.md](firmware-1.2.md) |
| `$15` | String by ID | B capacity, C ID, HL destination | [firmware-1.2.md](firmware-1.2.md) |

## RP2350

The application maps the Z80 pages from RAM: flash pages `$00`–`$1F`, RAM
pages `$C0`–`$DF`, the W5100 emulation at `$40`, pages `$44`–`$47`, and the
controller pages `$48` and `$49`. It also provides:

- A USB console with 61 commands, listed in the generated `README.md`.
  Examples: Wi-Fi control, `peek`/`poke`/`dump-mem`, `memory-map`, filesystem
  maintenance, `ota-check`, `bootloader-upgrade`, `wifi-flash`,
  `self-test` and `match-config`.
- A GDB remote stub for the Z80 (target `org.gnu.gdb.z80.cpu`), with hardware
  and software breakpoints. The ESP32-C3 bridges it to TCP or WebSocket.
- Crash records kept in PSRAM and posted as Sentry events to
  `ingest.de.sentry.io` (inferred from strings).

## ESP32-C3

The ESP application (`./main`) is the network back end:

- **Link:** an SPI bus to the RP2350, with the ESP as master and framed
  messages. It carries Wi-Fi, socket and USB-role traffic.
- **Sockets:** TCP and UDP sockets terminate on the ESP. TLS uses mbedTLS
  with the ESP-IDF certificate bundle. SSH uses libssh2, with one session at
  a time; its identity key and known hosts are kept in `ssh_nvs`.
- **Web:** an HTTP server on port 80 serves the device web tools
  (`/www<path>.gz` from the `web` SPIFFS partition).
- **Debugger:** the RSP debugger bridge, on raw TCP or WebSocket.
  `tools/rsp.py HOST monitor|read` is our diagnostics-only client for it and
  for FuseX: console commands through `qRcmd` and memory reads through `m`.
  It is unauthenticated on the LAN and refuses `wifi-connect`
  ([toolchain](toolchain.md#firmware-and-rsp-diagnostics)). From
  `1.4-32d4e8c5` the web tools can also share this stream through an internet
  relay ([remote device tools](#remote-device-tools)).
- **USB-C:** the role is managed through a TUSB320 over I2C.

Both chips log the Wi-Fi password in clear when connecting: the RP2350 to
its USB console, the ESP32-C3 to its UART.

## Not established

- The helper that page 2 `$2293` copies to `$3000` (`$077A` bytes).
- The role of port `$073B` bits 0–1 (page 4 `$2B6A`, tape traps), and the
  exact meaning of port `$063B`.
- The fields of mailbox commands 11 and 14 beyond those listed above.
- The pin roles of the ESP32-C3 reset/boot lines, and the RSP listening port.
- The purpose of the ESP strings `gre-tcp`, `macraw` and `10.254.0.2`.
