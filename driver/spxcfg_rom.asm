; Bounded reader for the reviewed module FE RAM copy (page A $DF).
; Inputs through spxn_regs: A=item 0..63, DE=255-byte output.
; Never invokes the module's unsafe string copier. All lengths are checked
; before LDIR. Module FE is page $08 in both accepted firmware images.
SECTION code_user
PUBLIC _spxcfg_rom_get
EXTERN _spxn_regs
EXTERN asm_z80_push_di
EXTERN asm_z80_pop_ei
IFDEF SPXN_ROM_HELD
EXTERN _spxn_rom_held
ENDIF

_spxcfg_rom_get:
    ld de,(_spxn_regs+3)
    ld a,d
    cp $40
    jp c,cfg_invalid
    ld h,d
    ld l,e
    ld bc,254
    add hl,bc
    jp c,cfg_invalid
    xor a
    ld (de),a
    call asm_z80_push_di
    push ix
    push iy
    ld a,(_spxn_regs)
    push af
    push de
IFDEF SPXN_ROM_HELD
    ld a,(_spxn_rom_held)
    or a
    jr nz,cfg_mapped
ENDIF
    call $3FF9             ; PAGEIN
cfg_mapped:
    ld a,($3F06)
    push af
    ld ix,0
    add ix,sp              ; +1 old A page, +2 output, +5 item
    ld a,$DF
    call $3E33             ; direct SETPAGEA, keep mapping owned here
    ld a,($3941)           ; module page08 workspace: RAM copy active
    cp 1
    jp nz,cfg_bad_state

    ld hl,($1000)          ; total size excludes trailing $FFFF marker
    ld a,h
    cp $0F
    jp nc,cfg_bad_packet
    ld de,2
    or a
    sbc hl,de
    jp c,cfg_bad_packet
    add hl,de
    ld de,$1000
    add hl,de
    push hl
    pop iy                 ; IY = one past config's section data
    ld hl,($3FF3)          ; selected section's two-byte item-data size
    ld de,$1004
    or a
    sbc hl,de
    jp c,cfg_bad_packet
    add hl,de
    ld bc,2
    add hl,bc              ; first item
    jp c,cfg_bad_packet
    push hl
    push iy
    pop de
    or a
    sbc hl,de
    jr c,cfg_section_start_ok
    jp nz,cfg_bad_pop
cfg_section_start_ok:
    pop hl
    dec hl
    dec hl
    ld c,(hl)
    inc hl
    ld b,(hl)
    inc hl
    push hl
    add hl,bc
    jp c,cfg_bad_pop
    push iy
    pop de
    or a
    sbc hl,de
    jr c,cfg_section_end_ok
    jp nz,cfg_bad_pop
cfg_section_end_ok:
    pop hl                 ; HL=record cursor, BC=bytes left in section

cfg_next:
    ld a,b
    or c
    jp z,cfg_missing
    ld a,(hl)
    cp (ix+5)
    jr z,cfg_found
    inc hl
    dec bc
    bit 7,a
    jr z,cfg_skip_string
    bit 6,a
    jr z,cfg_skip_byte
    ld a,b
    or a
    jr nz,cfg_skip_word
    ld a,c
    cp 2
    jp c,cfg_bad_packet
cfg_skip_word:
    inc hl
    dec bc
cfg_skip_byte:
    ld a,b
    or c
    jp z,cfg_bad_packet
    inc hl
    dec bc
    jr cfg_next
cfg_skip_string:
    ld a,b
    or c
    jp z,cfg_bad_packet
    ld a,(hl)
    inc hl
    dec bc
    or a
    jr nz,cfg_skip_string
    jr cfg_next

cfg_found:
    inc hl
    dec bc
    push hl                ; retain source while validating the whole value
    ld de,0
cfg_string:
    ld a,b
    or c
    jp z,cfg_bad_pop
    ld a,(hl)
    or a
    jr z,cfg_copy
    inc hl
    dec bc
    inc e
    ld a,e
    cp 255
    jp z,cfg_bad_pop
    jr cfg_string
cfg_copy:
    pop hl
    ld b,d
    ld c,e
    inc bc                 ; include NUL, always 1..255
    ld e,(ix+2)
    ld d,(ix+3)
    ldir
    ld hl,0
    jr cfg_finish
cfg_bad_pop:
    pop hl
cfg_bad_packet:
    ld hl,-7               ; SPXN_EPROTO
    jr cfg_finish
cfg_missing:
    ld hl,-24              ; SPXCFG_ENOITEM
    jr cfg_finish
cfg_bad_state:
    ld hl,-2               ; SPXN_EBADSTATE
cfg_finish:
    push hl
    ld a,(ix+1)
    call $3E33
IFDEF SPXN_ROM_HELD
    ld a,(_spxn_rom_held)
    or a
    jr nz,cfg_still_mapped
ENDIF
    call $007C             ; PAGEOUT
cfg_still_mapped:
    pop hl
    pop bc                 ; old page
    pop de                 ; output
    pop af                 ; item
    pop iy
    pop ix
    call asm_z80_pop_ei
    ret
cfg_invalid:
    ld hl,-6               ; SPXN_EINVAL, output untouched
    ret
