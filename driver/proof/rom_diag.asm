; Proof-only diagnostics kept out of the production ROM bridge.

SECTION code_user

PUBLIC _spxn_rom_dump
PUBLIC _spxn_rom_probe

EXTERN asm_z80_push_di
EXTERN asm_z80_pop_ei
EXTERN spxn_ctrlreg_probe_locked

defc PAGEIN    = $3FF9
defc PAGEOUT   = $007C
defc PUSHPAGEA = $3E81
defc POPPAGEA  = $3E84
defc REGPAGE   = $40

; uint16_t spxn_rom_probe(void)
;
; Returns the two CTRLREG readbacks, first in L and second in H, masked to
; bit 7. The shared helper assumes interrupts are already disabled.
_spxn_rom_probe:
    call asm_z80_push_di
    call spxn_ctrlreg_probe_locked
    call asm_z80_pop_ei
    ret

; void spxn_rom_dump(uint8_t *out) __z88dk_fastcall
;
; Writes 21 bytes:
;   0..15  MR, CR, IR, SR for hardware socket banks 0..3
;   16..20 fd-to-hardware-socket map at $3F14..$3F18
;
; The cart must remain paged while its register window is visible. Preserve
; the caller's interrupt state: an interrupt below $4000 while the cart is in
; would run cart ROM.
_spxn_rom_dump:
    push iy
    push ix
    ld   (dumpbuf), hl

    call asm_z80_push_di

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

    call asm_z80_pop_ei
    pop  ix
    pop  iy
    ret

SECTION bss_user

dumpbuf:
    defs 2
