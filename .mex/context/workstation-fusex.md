---
name: workstation-fusex
description: Machine-local FuseX setup — ROM images, the boot-menu patch, and how to drive the emulator unattended.
last_updated: 2026-08-19
---

# FuseX on this workstation

`docs/toolchain.md` keeps workstation paths out of the canon. They live here.

## Layout

| Path | Role |
| --- | --- |
| `C:\Program Files (x86)\FuseX\fuse.exe` | The emulator. `tools\dev.cmd fusex` launches it with the cart and the GDB server. |
| `C:\Program Files (x86)\FuseX\roms\spectranet.rom` | Factory image, 131,072 bytes, read-only reference. |
| `%USERPROFILE%\spectranet.rom` | The **live** flash image FuseX reads and rewrites. 131,088 bytes: a 16-byte `FSNROM01` container header plus the payload. The header holds no checksum, so the payload can be patched directly. |
| `%USERPROFILE%\xfs` | Backs `xfs://ram/`, i.e. VFS slot 0. `tools/dev.py` discovers it; `FUSEX_RAMFS` overrides. Deployed `SHATRANJ.tap/OVL/DAT` live here. |
| `%USERPROFILE%\fuse.cfg` | `spectranet=1`, `spectranetdisable=0`, `autoload=0`, `machine=48`. |

## ROM images and the switcher

`%USERPROFILE%\fusex-rom.ps1` takes `status`, `stock`, or `launcher`. It refuses
while `fuse.exe` runs, because FuseX rewrites the live image as it goes.

| Image | Boots into |
| --- | --- |
| `spectranet.rom.stock-valid` | Resource Index, exactly like real hardware. Use it whenever a result has to match the cart. |
| `spectranet.rom.launcher-first` | The Spectranext Launcher menu, which stays up indefinitely. Stock plus one byte at file offset `0x0D448` (`$ED` → `$C9`), turning the Launcher's Resource Index handler into a bare `ret`. Verified 2026-08-19: menu still up after 35 s with no keypress, XFS slot 0 still mounted, `48 BASIC` still reachable. |
| `spectranet.rom.index-removed-broken` | Nothing. Kept only as evidence. |
| `spectranet.rom.bak-2026-08-19`, `.index-gap`, `.experimental-disabled` | Older snapshots and failed hand edits. Keep them. |

**Never use the NMI menu's `Add and remove ROM modules` to drop a module.**
Measured 2026-08-19: deleting `[0B] SN Index` erased the whole 16 KB flash
sector `$08000-$0BFFF`, taking the Snapshot manager, the esxDOS shim and the
Spectranext module with it, and altered page 0. The module list truncates to
`[08] -- data --`. It is a sector erase, not a page erase. Reason and the safe
alternative are in `docs/driver.md`.

## Driving it without a human

`tools/fusex_shot.ps1`, `fusex_key.ps1`, `fusex_click.ps1` work, with caveats:

- Keys only reach the emulator after a **mouse click inside its window**.
  Raising the window is not enough.
- The display runs at **125 % scaling**. `SetCursorPos` takes coordinates in a
  space where `screenshot_coord × 0.8` lands on target. `fusex_click.ps1`
  passes them through, so scale before calling it or the click misses.
- `fusex_shot.ps1` parks the window at 0,0 and sizes it 720×640; `-Raw` skips
  that, which is what you want when a menu is open.
- Menu popups are separate windows. Capture the whole desktop for those.
- Fuse maps host **Shift → Caps Shift** and **Ctrl → Symbol Shift**. Cursor
  down is Caps Shift + 6, not the arrow key. `"` is Ctrl + P.
- Fuse's own shortcuts: **F5** reset (a confirm dialog follows), **F7** open
  tape, **Alt+M** the Machine menu.
- The GDB server on 1337 did not answer a raw remote-protocol handshake.
  **Machine → Memory Browser** is the working way to read Z80 memory, and it
  shows the cart mapped when it is paged in.

## Boot facts

- The Launcher, not a boot hook, starts the Resource Index. Its handler holds
  the only `ld hl,$DB00 / rst $28` in the whole ROM.
- Cold boot is slower than it looks under load; frames captured in a PowerShell
  loop lag well behind the requested interval. Do not read timing off them.
- FuseX cannot do TNFS. Tape plus the XFS RAM folder is the loop here.
