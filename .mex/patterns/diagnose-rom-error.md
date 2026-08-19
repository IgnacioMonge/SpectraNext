---
name: diagnose-rom-error
description: Turn a ROM carry-and-code into a proven cause by reading the local ROM image.
last_updated: 2026-08-19
---

# Diagnose a ROM error without guessing

Everything here is offline, on `C:\Program Files (x86)\FuseX\roms\spectranet.rom`
(131,072 bytes, no container header). This is how the `DAT?` root cause was
found on 2026-08-19; it took one pass and no hardware.

## Decode the error number

The error strings are a flat table in flash page 6, starting at file offset
`0x6041` with `Success` = 0. Count NUL-terminated strings to the index. `$23` is
entry 35, `Filesystem not mounted`.

```python
import re
d = open(rom, 'rb').read()
for m in re.finditer(rb'[ -~]{4,}', d[0x6000:0x7000]):
    print(hex(0x6000 + m.start()), m.group())
```

## Find the code that returns it

Search for `3E <code>` followed by `37 C9` (`ld a,n / scf / ret`). Page 0 is
permanently mapped at `$0000-$0FFF`, so a hit there is directly addressable.

## Resolve a jump-table entry

The `$3E00` table is **copied at boot**, so it is not in the image at `$3E00`.
`$016E` in page 0 does `ld hl,$1F00 / ld de,$3E00 / ld bc,$00F8 / ldir` — the
image is flash page 3 at offset `$F00`, i.e. file offset `0x3F00`, 248 bytes.
Entry for address `$3Exx` is at `0x3F00 + xx`.

Watch the opcode: VFS path calls are `CD` (`CALL`), not `C3`. They all land on
one dispatcher and use the **return address** as the operation selector.

## Disassemble

`z88dk-dis` is on PATH. Slice the region in Python and pass the right origin —
disassembling from the wrong offset silently produces plausible nonsense.

```
z88dk-dis -o 0x0B00 slice.bin
```

Module code is mapped at `$1000` (page A) or `$2000` (page B); the Launcher
copies itself to `$F000`, so use that origin for page `$D` offsets `0x077+`.

## Read live state

FuseX **Machine → Memory Browser** shows the Z80 view with the cart mapped. That
is how `$3F97 = $0C` (slot 0 mounted) and `$3F98..$3F9A = 00` were confirmed.
The GDB server on 1337 did not answer a raw handshake.

## Useful SRAM addresses

| Address | Holds |
| --- | --- |
| `$3F6F` | current mount slot (`SETMOUNTPOINT` writes only this) |
| `$3F97..$3F9A` | per-slot filesystem driver page; `00` means unmounted |
| `$3F14..$3F18` | public fd → hardware socket map |
| `$3FB4..` | module id table, in page order |
| flash page `$1F` offset 0 | boot automount config; stock holds one entry, slot 0 = `xfs://ram/` |
