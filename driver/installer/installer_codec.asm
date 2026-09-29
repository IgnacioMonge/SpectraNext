; CRC-16/CCITT-FALSE and classic ZX0 decoder.

; Build the byte-wise CRC lookup: CRC_TABLE holds the high bytes and the next
; page the low bytes of the CRC of each index shifted in from zero.
crc_table_init:
    ld hl,CRC_TABLE
    ld c,0
crc_init_entry:
    ld d,c
    ld e,0
    ld b,8
crc_init_bit:
    sla e
    rl d
    jr nc,crc_init_next
    ld a,d
    xor $10
    ld d,a
    ld a,e
    xor $21
    ld e,a
crc_init_next:
    djnz crc_init_bit
    ld l,c
    ld (hl),d
    inc h
    ld (hl),e
    dec h
    inc c
    jr nz,crc_init_entry
    ret

; HL = data, BC = count, DE = running CRC. Returns the updated CRC in DE.
crc16_ccitt_continue:
    ld a,b
    or c
    ret z
crc_byte:
    ld a,(hl)
    inc hl
    xor d
    push hl
    ld l,a
    ld h,CRC_TABLE/256
    ld a,(hl)
    xor e
    ld d,a
    inc h
    ld e,(hl)
    pop hl
    dec bc
    ld a,b
    or c
    jr nz,crc_byte
    ret

dzx0_standard:
    ld bc,$FFFF
    push bc
    inc bc
    ld a,$80
dz_literals:
    call dz_elias
    ldir
    add a,a
    jr c,dz_new_offset
    call dz_elias
dz_copy:
    ex (sp),hl
    push hl
    add hl,de
    ldir
    pop hl
    ex (sp),hl
    add a,a
    jr nc,dz_literals
dz_new_offset:
    call dz_elias
    ex af,af'
    pop af
    xor a
    sub c
    ret z
    ld b,a
    ex af,af'
    ld c,(hl)
    inc hl
    rr b
    rr c
    push bc
    ld bc,1
    call nc,dz_backtrack
    inc bc
    jr dz_copy
dz_elias:
    inc c
dz_elias_loop:
    add a,a
    jr nz,dz_elias_skip
    ld a,(hl)
    inc hl
    rla
dz_elias_skip:
    ret c
dz_backtrack:
    add a,a
    rl c
    rl b
    jr dz_elias_loop
