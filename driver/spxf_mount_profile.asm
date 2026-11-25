; Optional XFS mount-saving profile. Only the reviewed 1.6 layout is accepted.
; Compare executable prerequisites, never a controller version string. Unknown
; layouts retain the conservative primer. No vendor firmware blob is embedded.
SECTION code_user
PUBLIC _spxf_mount_profile_init
PUBLIC _spxf_mount_profile_ready
EXTERN _spxn_rom_detect
EXTERN asm_z80_push_di
EXTERN asm_z80_pop_ei
IFDEF SPXN_ROM_HELD
EXTERN _spxn_rom_held
ENDIF

_spxf_mount_profile_init:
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
    ld (ix+6),8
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
    exx
    push bc
    push de
    push hl
    ; CRC32 over only the module header, four dispatch vectors, four slot-
    ; saving prologues and their page-mapping helper: 88 bytes, no ROM blob.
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
    ld a,(ix+3)
    cp $ED
    jr nz,profile_finish
    ld a,(ix+2)
    cp $CF
    jr nz,profile_finish
    ld a,(ix+1)
    cp $BC
    jr nz,profile_finish
    ld a,(ix+0)
    cp $3E                     ; CRC32 final = $123043C1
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

; address/length only. Fingerprint derived from the independently verified
; official candidate page 0B; controller-version strings are irrelevant.
profile_checks:
    defw $2000
    defb 2
    defw $201C
    defb 9
    defw $204C
    defb 3
    defw $27DA
    defb 14
    defw $2808
    defb 14
    defw $2836
    defb 14
    defw $2911
    defb 14
    defw $20AC
    defb 18

SECTION bss_user
_spxf_mount_profile_ready: defb 0
