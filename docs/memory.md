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
    call PAGEIN
.poll
    ld   a, (sockfd)
    call POLLFD
    jr   z, .poll
    call $007C
```

Spectrum ROM while the cart is in:

```asm
    ld   a, 2
    rst  CALLBAS
    defw $1601
```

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
