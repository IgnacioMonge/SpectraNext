; CRC-16/CCITT-FALSE and classic ZX0 decoder.
crc16_ccitt:
    ld de,$FFFF
crc16_ccitt_continue:
crc_byte:
    ld a,b
    or c
    ret z
    ld a,(hl)
    inc hl
    xor d
    ld d,a
    push bc
    ld b,8
crc_bit:
    sla e
    rl d
    jr nc,crc_next
    ld a,d
    xor $10
    ld d,a
    ld a,e
    xor $21
    ld e,a
crc_next:
    djnz crc_bit
    pop bc
    dec bc
    jr crc_byte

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

; Integrated RCS+ZX0 decoder. The packed stream stores bitmap bytes in linear
; character-row order; attributes remain linear after $5800.
IF INSTALL_PACKAGE_SIZE > COPY_PRIMARY_SIZE
dzx0_smartrcs:
    ld bc,$FFFF
    push bc
    inc bc
    ld a,$80
dzs_literals:
    call dz_elias
dzs_literals_loop:
    call dzs_copy_byte
    jp pe,dzs_literals_loop
    add a,a
    jr c,dzs_new_offset
    call dz_elias
dzs_copy:
    ex (sp),hl
    push hl
    add hl,de
dzs_copy_loop:
    push hl
    ex de,hl
    call dzs_convert
    ex de,hl
    call dzs_copy_byte
    pop hl
    inc hl
    jp pe,dzs_copy_loop
    pop hl
    ex (sp),hl
    add a,a
    jr nc,dzs_literals
dzs_new_offset:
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
    jr dzs_copy
dzs_copy_byte:
    push de
    call dzs_convert
    ldi
    pop de
    inc de
    ret
dzs_convert:
    ex af,af'
    ld a,d
    cp $58
    jr nc,dzs_linear
    xor e
    and $F8
    xor e
    push af
    xor d
    xor e
    rlca
    rlca
    pop de
    ld e,a
dzs_linear:
    ex af,af'
    ret
ENDIF
