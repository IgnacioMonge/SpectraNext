; Archive member: spxf_mount_profile/init. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN _spxf_mount_profile_ready
ENDIF
_spxf_mount_profile_init:
PUBLIC _spxf_mount_profile_init
    xor a
    ld (_spxf_mount_profile_ready),a
IFDEF SPXN_ROM_HELD
    ld a,(_spxn_rom_held)
    or a
    jr nz,profile_detected
ENDIF
    call _spxn_rom_detect
    dec hl
    ld a,h
    or l
    jp nz,profile_result
profile_detected:
    push ix
    push iy
    ld hl,-8
    add hl,sp
    ld sp,hl
    ld ix,0
    add ix,sp                   ; 4 CRC bytes, table pointer, range count
    ld hl,$FFFF
    ld (ix+0),l
    ld (ix+1),h
    ld (ix+2),l
    ld (ix+3),h
    ld hl,profile_checks
    ld (ix+4),l
    ld (ix+5),h
    ld (ix+6),6
    ld (ix+7),0
profile_window:
    call asm_z80_push_di
    push iy
    push ix
IFDEF SPXN_ROM_HELD
    ld a,(_spxn_rom_held)
ELSE
    xor a
ENDIF
    push af
    or a
    jr nz,profile_mapped
    call $3FF9                  ; PAGEIN must be an unconditional CALL
profile_mapped:
    ld a,$0B
    call $3E87                  ; PUSHPAGEB saves old page on the Z80 stack
    ld l,(ix+4)
    ld h,(ix+5)
    ld e,(hl)
    inc hl
    ld d,(hl)
    inc hl
    ld b,(hl)
    inc hl
    ld (ix+4),l
    ld (ix+5),h
    ex de,hl
    bit 7,b
    jr z,profile_range_ok
    res 7,b
    ld a,(hl)
    cp $C3                      ; follow JP nn in page $0B jump table
    jr nz,profile_bad
    inc hl
    ld e,(hl)
    inc hl
    ld d,(hl)
    ld a,d
    cp $20
    jr c,profile_bad
    cp $30
    jr nc,profile_bad
    ld h,d
    ld l,e
    ld c,b
    ld b,0
    add hl,bc
    ld a,h
    cp $30
    jr c,profile_target_ok
    jr nz,profile_bad
    ld a,l
    or a
    jr nz,profile_bad
profile_target_ok:
    ld b,c
    ex de,hl
profile_range_ok:
    exx
    push bc
    push de
    push hl
    ; CRC32 over only the module header, page-mapping helper, and the four
    ; jump-table-dispatched slot-saving prologues: 76 bytes, no ROM blob.
    ld l,(ix+0)
    ld h,(ix+1)
    ld e,(ix+2)
    ld d,(ix+3)
    exx
profile_bytes:
    ld a,(hl)
    inc hl
    exx
    xor l
    ld l,a
    ld b,8
profile_crc_bit:
    srl d
    rr e
    rr h
    rr l
    jr nc,profile_crc_next
    ld a,d
    xor $ED
    ld d,a
    ld a,e
    xor $B8
    ld e,a
    ld a,h
    xor $83
    ld h,a
    ld a,l
    xor $20
    ld l,a
profile_crc_next:
    djnz profile_crc_bit
    exx
    djnz profile_bytes
    exx
    ld (ix+0),l
    ld (ix+1),h
    ld (ix+2),e
    ld (ix+3),d
    pop hl
    pop de
    pop bc
    exx
    jr profile_window_close
profile_bad:
    ld (ix+7),1
    ld (ix+6),1
profile_window_close:
    call $3E8A                  ; POPPAGEB, also on every mismatch
    pop af
    or a
    jr nz,profile_unmapped
    call $007C
profile_unmapped:
    pop ix
    pop iy
    call asm_z80_pop_ei
    dec (ix+6)
    jp nz,profile_window
    ld a,(ix+7)
    or a
    jr nz,profile_finish
    ld a,(ix+3)
    cp $E9
    jr nz,profile_finish
    ld a,(ix+2)
    cp $69
    jr nz,profile_finish
    ld a,(ix+1)
    cp $A5
    jr nz,profile_finish
    ld a,(ix+0)
    cp $63                     ; CRC32 final = $16965A9C (~$E969A563)
    jr nz,profile_finish
    ld a,1
    ld (_spxf_mount_profile_ready),a
profile_finish:
    ld sp,ix
    ld hl,8
    add hl,sp
    ld sp,hl
    pop iy
    pop ix
profile_result:
    ld hl,-4                    ; SPXN_ENOTSUP; operations still fall back
    ld a,(_spxf_mount_profile_ready)
    or a
    ret z
    ld hl,0
    ret

; address/length only; bit 7 marks an indirect JP nn vector in page $0B.
; Fingerprint matches 1.6, 2.0 and 2.1 XFS modules regardless of prologue
; offset; controller-version strings are irrelevant.
profile_checks:
    defw $2000
    defb 2
    defw $20AC
    defb 18
    defw $201C
    defb $8E
    defw $201F
    defb $8E
    defw $2022
    defb $8E
    defw $204C
    defb $8E
