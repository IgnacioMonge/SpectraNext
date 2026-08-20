; Jump-table primitives for the Spectranext comms backend.
;
; docs/sockets.md for the ABI, docs/memory.md for the trampolines.
; The cart is paged in by HLCALL/IXCALL and paged out on return, so no
; PAGEIN/PAGEOUT appears here.
;
; With z88dk's sdcc_iy library IX is SDCC's frame pointer and IY is reserved.
; The ROM promises neither, and IXCALL also consumes IX, so preserve both.

SECTION code_user

PUBLIC _spxn_rom_hlcall
PUBLIC _spxn_rom_ixcall
PUBLIC _spxn_rom_detect
PUBLIC _spxn_rom_error
PUBLIC _spxn_rom_last_error
PUBLIC _spxn_regs

IFDEF SPXN_ROM_PROOF
PUBLIC _spxn_rom_dump
PUBLIC _spxn_rom_probe
ENDIF

defc HLCALL  = $3FFA
defc IXCALL  = $3FFD
defc PAGEIN  = $3FF9
defc PAGEOUT = $007C
defc PUSHPAGEA = $3E81
defc POPPAGEA  = $3E84
defc CTRLREG = $033B
defc REGPAGE = $40

; uint8_t spxn_rom_hlcall(uint16_t addr) __z88dk_fastcall   ; HL = entry
;
; HL carries the entry point because that is what HLCALL jumps to, so no
; ROM call reached this way can take an argument in HL. The ones that do
; (GETHOSTBYNAME) go through IXCALL below.
_spxn_rom_hlcall:
    push iy
    push ix
    ld   (target), hl

    ld   ix, _spxn_regs
    ld   a, (ix+0)
    ld   c, (ix+1)
    ld   b, (ix+2)
    ld   e, (ix+3)
    ld   d, (ix+4)

    ld   hl, (target)
    call HLCALL
    jr   store

; uint8_t spxn_rom_ixcall(uint16_t addr) __z88dk_fastcall   ; HL = entry
_spxn_rom_ixcall:
    push iy
    push ix
    ld   (target), hl

    ld   ix, _spxn_regs
    ld   a, (ix+0)
    ld   c, (ix+1)
    ld   b, (ix+2)
    ld   e, (ix+3)
    ld   d, (ix+4)
    ld   l, (ix+5)
    ld   h, (ix+6)

    push hl                 ; the argument
    ld   hl, (target)
    push hl
    pop  ix                 ; IX = entry point
    pop  hl                 ; HL = the argument again
    call IXCALL

; Common tail: save what the ROM returned, then report its flags.
; Nothing between the call and the flag test may disturb F, and neither
; LD nor SET does.
store:
    push af                 ; keep flags and A across the stores
    ld   ix, _spxn_regs
    ld   (ix+1), c
    ld   (ix+2), b
    ld   (ix+3), e
    ld   (ix+4), d
    ld   (ix+5), l
    ld   (ix+6), h
    pop  af
    ld   (ix+0), a
    jr   nc, no_rom_error
    ld   (last_error), a
no_rom_error:

    ld   l, 0
    jr   nc, no_carry
    set  0, l
no_carry:
    jr   nz, no_zero
    set  1, l
no_zero:
    ld   h, 0

    pop  ix
    pop  iy
    ret

; uint8_t spxn_rom_error(void)
_spxn_rom_error:
    ld   a, (last_error)
    ld   l, a
    ld   h, 0
    ret

; int16_t spxn_rom_detect(void)
;
; docs/cart.md: on Spectranext bit 7 of CTRLREG reads back inverted; on a
; classic Spectranet it reads back as written; with no cartridge it does
; neither. The original byte is put back either way.
_spxn_rom_detect:
    ld   bc, CTRLREG
    in   a, (c)
    ld   d, a               ; original

    and  $7F                ; write bit 7 = 0
    out  (c), a
    in   a, (c)
    and  $80
    ld   e, a               ; first readback, bit 7 only

    ld   a, d
    or   $80                ; write bit 7 = 1
    out  (c), a
    in   a, (c)
    and  $80
    ld   h, a               ; second readback

    ld   a, d               ; restore before deciding
    out  (c), a

    ld   a, e
    or   a
    jr   z, follows         ; first readback was 0
    ld   a, h               ; first was 1: Spectranext if second is 0
    or   a
    jr   nz, absent
    ld   hl, 1
    ret

follows:
    ld   a, h               ; first 0, second 1: reads back as written
    or   a
    jr   z, absent
    ld   hl, 0
    ret

absent:
    ld   hl, -1
    ret

IFDEF SPXN_ROM_PROOF
; void spxn_rom_dump(uint8_t *out) __z88dk_fastcall
;
; Proof-only diagnostic. Writes 21 bytes:
;   0..15  MR, CR, IR, SR for hardware socket banks 0..3
;   16..20 fd-to-hardware-socket map at $3F14..$3F18
;
; The cart must remain paged while its register window is visible. Preserve
; the caller's interrupt state rather than unconditionally enabling IM1 on
; return; an interrupt below $4000 while the cart is in would run cart ROM.
_spxn_rom_dump:
    push iy
    push ix
    ld   (dumpbuf), hl

    ld   a, i               ; P/V is the caller's IFF2
    di
    push af

    call PAGEIN
    ld   a, REGPAGE
    call PUSHPAGEA

    ld   de, (dumpbuf)
    ld   hl, $1400          ; socket bank 0: MR, CR, IR, SR
    ld   b, 4
dump_bank:
    push hl
    push bc
    ld   bc, 4
    ldir
    pop  bc
    pop  hl
    inc  h                  ; $1500, $1600, $1700
    djnz dump_bank

    ld   hl, $3F14          ; five public fd map entries
    ld   bc, 5
    ldir

    call POPPAGEA
    call PAGEOUT

    pop  af
    jp   po, dump_di
    ei
dump_di:
    pop  ix
    pop  iy
    ret

; uint16_t spxn_rom_probe(void)
;
; Diagnostics for detect: returns the two CTRLREG readbacks, first in L
; and second in H, as full bytes. Nothing depends on it.
_spxn_rom_probe:
    ld   bc, CTRLREG
    in   a, (c)
    ld   d, a
    and  $7F
    out  (c), a
    in   a, (c)
    ld   e, a
    ld   a, d
    or   $80
    out  (c), a
    in   a, (c)
    ld   h, a
    ld   a, d
    out  (c), a
    ld   l, e
    ret
ENDIF

SECTION bss_user

_spxn_regs:
    defs 7                  ; a, bc, de, hl
target:
    defs 2
IFDEF SPXN_ROM_PROOF
dumpbuf:
    defs 2
ENDIF
_spxn_rom_last_error:
last_error:
    defs 1
