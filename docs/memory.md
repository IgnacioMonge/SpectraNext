# Memory and paging

When the cart is paged in:

```
$0000–$0FFF  Permanent flash (socket library, utilities)
$1000–$1FFF  Page A (paged)
$2000–$2FFF  Page B (paged)
$3000–$3FFF  Permanent SRAM (sysvars, jump table, workspace)
$4000–$FFFF  Spectrum RAM
```

The Spectrum ROM is **gone**. `RST 10`/`16` and `CALL` into BASIC ROM
are invalid. Use `CALLBAS`. Code that returns to the application must
leave the cart **out**.

Resident program image lives in Spectrum RAM (`$4000+`). Do not put
it in Page A and then call socket helpers from there without managing
that page.

## Enter and leave

| Address | Symbol | Role |
| --- | --- | --- |
| `$3FF9` | `PAGEIN` | Page the cart in. Must be `CALL`, not `JP` or a conditional call. |
| `$3FFA` | `HLCALL` | Page in, `jp (hl)`, return through `PAGEOUT`. |
| `$3FFD` | `IXCALL` | Page in, `jp (ix)`, return through `PAGEOUT`. |
| `$007C` | `PAGEOUT` | M1 fetch unpages. The byte is `RET`. |

On Spectranext, `call HLCALL` / `call IXCALL` in `$3FF8–$3FFF`
pages the cart in. No prior `PAGEIN` is required for those
trampolines. A raw `CALL $3E12` with the cart out still needs the ROM
mapped.

The dispatcher pushes `PAGEOUT`. After `HLCALL`/`IXCALL` the cart is
out. Do not `PAGEOUT` again unless this code called `PAGEIN` for a
burst of direct jump-table calls.

Burst (cart stays in; do not call Spectrum ROM in the loop):

```asm
    call asm_z80_push_di
    call PAGEIN
.poll
    ld   a, (sockfd)
    call POLLFD
    jr   z, .poll
    call $007C
    call asm_z80_pop_ei
```

Keep interrupts disabled for the complete outer window: from before `PAGEIN`
until after `PAGEOUT`. The helper pair restores the caller's prior IFF state.

Spectrum ROM while the cart is in:

```asm
    ld   a, 2
    rst  CALLBAS
    defw $1601
```

## The programmable trap

The cart raises **NMI** on an M1 fetch at one programmable address. Three
jump-table entries own it:

| Call | Addr | Effect |
| --- | --- | --- |
| `SETTRAP` | `$3E78` | `HL` → 7 bytes: 5 copied to `$3F09–$3F0D`, then 2 written to port `$023B` as the trap address. Also sets `CTRLREG` bit 3. |
| `DISABLETRAP` | `$3E7B` | `in a,($033B)` / `res 3,a` / `out` — disarm |
| `ENABLETRAP` | `$3E7E` | `in a,($033B)` / `or $08` / `out` — arm |

`$3F09` is a flag, `$3F0A/$3F0B` the handler, and `$3F0C/$3F0D` the return
address the NMI handler expects to find on the interrupted stack.

The trap fires **on the address alone**. It does not check whether the cart is
paged in. `HLCALL`/`IXCALL` page cart flash over `$0000–$3FFF`, so an M1 fetch
at the armed address inside the cart's *own* ROM takes an NMI. `$0066` then
runs the cart handler, the return address does not match `$3F0C/$3F0D`, and
the Spectranet menu appears instead of the call returning.

The ROM's virtual tape arms the trap at `$0562` — inside 48K `LD-BYTES` —
with expected return `$0564`, and leaves it armed for the whole session. A
program launched with `%tapein` plus `LOAD ""` therefore runs with a live
trap. Whether it collides depends only on where the firmware happens to put an
instruction boundary in its own flash:

| Firmware | `$0562` | Result |
| --- | --- | --- |
| `0.8-f15fefb8` | inside a `jr c`, never an M1 boundary | safe |
| `0.9-9b043466` | `ld e,l`, one byte, so the NMI returns to `$0563` | menu |

It moves between firmware builds for no reason a program can observe, so the
driver does not rely on the layout: `spxn_rom_detect()` clears bit 3 in the
`CTRLREG` write it already performs (`cart.md`). Nothing here arms the trap
again. A consumer that needs the ROM's virtual tape after driver init must
call `ENABLETRAP` itself and accept the hazard.

## Page selection

Use ROM helpers. Do not `OUT` to `$003B` / `$013B` to change pages.

| Call | Addr | In / out |
| --- | --- | --- |
| `SETPAGEA` | `$3E33` | `A` = page → window `$1000` |
| `SETPAGEB` | `$3E36` | `A` = page → window `$2000` |
| `PUSHPAGEA` / `POPPAGEA` | `$3E81` / `$3E84` | `PUSHPAGEA`: `A` = new page, stack old Page A; `POPPAGEA`: restore it |
| `PUSHPAGEB` / `POPPAGEB` | `$3E87` / `$3E8A` | `PUSHPAGEB`: `A` = new page, stack old Page B; `POPPAGEB`: restore it |
| `RESERVEPAGE` | `$3E9F` | `A` = owner tag **in**, page **out**; carry = none left |
| `FREEPAGE` | `$3EA2` | `A` = page to free |

`v_pga` is `$3F05`, `v_pgb` is `$3F06`. The helpers keep them in sync. Read the
current page through the helpers, never from those addresses: the shipped
`0.8-f15fefb8` image writes the live Page A/B bytes one higher, so the sysvar
offsets are not a stable contract (`sources.md`).

One exception: `spxmatch` reads `$3F06` to save page A before it maps the
controller page, then restores that page with a second `SETPAGEA`. A
disassembly of FuseX 0.4's `roms/spectranet.rom` shows `SETPAGEA`
(`$3E33` → `$0F38`) storing A there (`push bc / ld bc,$003B / ld ($3F06),a /
out (c),a / pop bc / ret`, flags untouched) and `PUSHPAGEA` (`$3E81` →
`$0F4E`) reading `($3F06)` back: the live Page A byte one higher than
`v_pga`. FuseX 0.7 and 0.8 move the targets to `$0F26` and `$0F3C` with
identical bodies (rechecked 2026-10-29). No physical OTA image was checked
([firmware 1.2](firmware-1.2.md#matchmaking-host-without-the-menu)).

| Pages | Use |
| --- | --- |
| `$00–$1F` | Flash. `$00` is fixed at `$0000`. |
| `$40` | W5100 registers. Do not program them. |
| `$44–$47` | W5100 buffers. Do not program them. |
| `$48` | Wi-Fi config page. |
| `$49` | XFS registers. |
| `$C0–$DF` | SRAM. `$C0` is fixed at `$3000`. |

Do not use SRAM `$C0` (workspace), `$C1–$C2` (NMI screen copy),
`$DC–$DF` (config flash rewrite). Developer SRAM starts at `$C3`, but programs
must still obtain temporary pages through `RESERVEPAGE` and release them with
`FREEPAGE`; a numeric page in the developer range is not proof that it is free.

`RESERVEPAGE` **consumes `A`**. The allocator scans a byte per page and treats
a zero byte as free; the tag the caller passes in `A` is what it stores in the
slot it hands back. A zero tag therefore returns a page that was never
reserved, and the next call returns the same page again. Every ROM caller loads
a non-zero tag immediately before the call. Do not infer this entry from its
name; `A` is not a spare register here.

`PUSHPAGEA`/`POPPAGEA` keep the displaced page **on the Z80 stack**: `PUSHPAGEA`
leaves one extra word below its return address and `POPPAGEA` consumes it. They
are a matched pair inside one stack frame. Reaching either by `JP`, or pushing
or popping anything across the pair, returns to the wrong address. The same
applies to Page B.

## Host 128K banking

Unverified. After cart init the machine is in 48K mode
(`identity.md`), and the Spectranet ROM only **detects** the host
paging state (`F_detectpages`, `rom/save7ffd.asm`) so it can find the
screen and RAM; no source here documents saving and restoring `$7FFD`
around a cart call.

Until this is measured on hardware, a program in this tree budgets
**48K** and does not switch host RAM banks. Open question 4 in
`porting.md`.

## I/O ports (do not use for paging)

| Port | Role |
| --- | --- |
| `$003B` | Page A (write). Use `SETPAGEA`. |
| `$013B` | Page B (write). Use `SETPAGEB`. |
| `$023B` | Trap / CPLD. |
| `$033B` | Cart control. Detect may read/write bit 7. |
| `$043B` | Host stdout (write one character). |

## z88dk libraries

- `libspectranet` — each helper pages in and out.
- `libspectranet_np` — caller pages in and leaves the cart in.

There is no memory-mapped controller page. Cart extras go through
`$3EF0` (`cart.md`).
