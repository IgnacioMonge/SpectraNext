; Read-only socket state; page and interrupt discipline matches proof/rom_diag.asm.
SECTION code_user
PUBLIC _icmp_snapshot
PUBLIC _icmp_ticks
PUBLIC _icmp_wait
EXTERN asm_z80_push_di
EXTERN asm_z80_pop_ei

_icmp_snapshot:
    push iy
    push ix
    ld (snapshot_out), hl
    call asm_z80_push_di
    call $3FF9             ; PAGEIN
    ld a, $40
    call $3E81             ; PUSHPAGEA: W5100 register window
    ld de, (snapshot_out)
    ld hl, $1400
    ld b, 4
snapshot_bank:
    ld a, (hl)             ; MR
    ld (de), a
    inc de
    ld l, $03
    ld a, (hl)             ; SR; do not read the command register
    ld (de), a
    inc de
    ld l, $14
    ld a, (hl)             ; PROTO
    ld (de), a
    inc de
    inc h
    ld l, 0
    djnz snapshot_bank
    call $3E84             ; POPPAGEA
    call $007C             ; PAGEOUT
    call asm_z80_pop_ei
    pop ix
    pop iy
    ret

_icmp_ticks:
    ld hl, (23672)         ; low 16 bits of the ROM frame counter
    ret

_icmp_wait:
    halt
    ret

SECTION bss_user
snapshot_out:
    defs 2
