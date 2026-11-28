; Standalone native XFS replace transaction for sdcc_iy.
;
; int16_t spxf_replace_atomic(const char *target, const char *temp,
;                             const void *buf, uint16_t len)
;                             __z88dk_callee;

SECTION code_user

PUBLIC _spxf_replace_atomic

EXTERN _spxn_rom_hlcall
EXTERN _spxn_rom_ixcall
EXTERN _spxn_rom_error_clear
EXTERN _spxn_rom_last_error
EXTERN _spxn_regs
IFDEF SPXF_MOUNT_PROFILE_1_6
EXTERN _spxf_mount_profile_ready
ENDIF

defc ROM_OPENDIR    = $3EAE
defc ROM_OPEN       = $3EB1
defc ROM_UNLINK     = $3EB4
defc ROM_CHMOD      = $3EC6
defc ROM_READ       = $3EC9
defc ROM_WRITE      = $3ECC
defc ROM_LSEEK      = $3ECF
defc ROM_VCLOSE     = $3ED2
defc ROM_CLOSEDIR   = $3EDB
defc ROM_RENAME     = $3EE4

defc OPEN_CREATE_TRUNC = $0302
defc COMMIT             = $8000

defc STAGE_UNLINK = 1
defc STAGE_OPEN   = 2
defc STAGE_WRITE  = 3
defc STAGE_VCLOSE = 4
defc STAGE_CHMOD  = 5
defc STAGE_RENAME = 6
defc STAGE_VERIFY_TEMP = 7
defc STAGE_VERIFY_TARGET = 8
defc STAGE_UNSHADOW = 9
defc READ_CHUNK = 64

; Proof TAP only. Production builds leave this 0 so the helper stays
; inside the atomic CODE/BSS gate.
IFNDEF SPXF_ATOMIC_PROOF
    defc SPXF_ATOMIC_PROOF = 0
ENDIF
IF SPXF_ATOMIC_PROOF
PUBLIC _spxf_replace_last_stage
ENDIF

replace_einval:
    ld hl,-6
    jp replace_return

_spxf_replace_atomic:
    push ix
    ld ix,0
    add ix,sp
    dec sp                      ; ix-1: fd
IF SPXF_ATOMIC_PROOF
    xor a
    ld (_spxf_replace_last_stage),a
ENDIF

    ld l,(ix+4)
    ld h,(ix+5)
    ld e,(ix+6)
    ld d,(ix+7)
    call replace_path_valid
    jr z,replace_einval
    inc hl
    ld a,(hl)
    dec hl
    cp ':'                      ; RENAME does not prefix-parse its destination
    jr z,replace_einval
    ex de,hl
    ld a,h
    or l
    jr z,replace_einval
    ld a,(hl)
    or a
    jr z,replace_einval
    inc hl
    ld a,(hl)
    dec hl
    cp ':'
    jr nz,replace_temp_path
    inc hl
    inc hl                      ; compare the actual names, including aliases with N:
replace_temp_path:
    call replace_path_valid
    jr z,replace_einval
    inc hl
    ld a,(hl)
    dec hl
    cp ':'                      ; stripping the slot must not expose a second prefix
    jr z,replace_einval
replace_same_path:
    ld a,(de)
    cp (hl)
    jr nz,replace_paths_differ
    or a
    jr z,replace_einval
    inc hl
    inc de
    jr replace_same_path

replace_paths_differ:
    ld a,(ix+11)
    or a
    jp m,replace_einval
    or (ix+10)
    jr z,replace_args_valid
    ld a,(ix+8)
    or (ix+9)
    jr z,replace_einval

replace_args_valid:
    ld l,(ix+6)
    ld h,(ix+7)
    inc hl
    ld a,(hl)
    cp ':'
    jr nz,replace_save_payload
    ; RENAME resolves its destination on the source mount. Both the rename
    ; and all later opens/unlinks must address the caller's current slot.
    ld hl,replace_current_slot
    call _spxn_rom_hlcall
    ld l,(ix+6)
    ld h,(ix+7)
    cp (hl)
    jp nz,replace_einval
    inc hl
    inc hl
    ld (ix+6),l
    ld (ix+7),h
replace_save_payload:
    ld l,(ix+8)
    ld h,(ix+9)
    push hl                     ; ix-3: immutable payload address
    ld l,(ix+10)
    ld h,(ix+11)
    push hl                     ; ix-5: immutable payload length
    ld hl,-READ_CHUNK
    add hl,sp
    ld sp,hl                    ; ix-5-READ_CHUNK: verification buffer
IFDEF SPXF_MOUNT_PROFILE_1_6
    ld a,(_spxf_mount_profile_ready)
    or a
    jr nz,replace_mount_ready
ENDIF
    ; Through 1.5, UNLINK does not store its mount slot and would act
    ; on the previous XFS call's mount. OPENDIR on the temp path stores it
    ; first and writes no buffer; close the directory if one opened.
    call replace_set_temp
    ld hl,ROM_OPENDIR
    call _spxn_rom_ixcall
    ; The shared bridge restores the raw ROM flags as well as returning L.
    ld hl,ROM_CLOSEDIR
    call nc,_spxn_rom_hlcall    ; A = the directory it opened
IFDEF SPXF_MOUNT_PROFILE_1_6
replace_mount_ready:
ENDIF
    call replace_set_temp
IF SPXF_ATOMIC_PROOF
    ld a,STAGE_UNLINK
    call replace_mark
ENDIF
    ; Best effort. A failed UNLINK returns the caller's page-A number in A,
    ; not an errno (page 0B $20BE), so its carry only means "absent or not
    ; removable"; OPEN below reports the real error.
    ld hl,ROM_UNLINK
    call _spxn_rom_ixcall
    call _spxn_rom_error_clear  ; neither carry above is the caller's diagnostic

replace_open:
    call replace_set_temp
    ld hl,OPEN_CREATE_TRUNC
    ld (_spxn_regs+3),hl
    ld hl,0
    ld (_spxn_regs+1),hl
IF SPXF_ATOMIC_PROOF
    ld a,STAGE_OPEN
    call replace_mark
ENDIF
    ld hl,ROM_OPEN
    call _spxn_rom_ixcall
    jp c,replace_erom
    ld (ix-1),a                 ; shared ASM bridge restores ROM AF

replace_write_loop:
    ld c,(ix+10)
    ld b,(ix+11)
    ld a,b
    or c
    jr z,replace_close

    ld a,(ix-1)
    ld (_spxn_regs),a
    ld l,(ix+8)
    ld h,(ix+9)
    ld (_spxn_regs+5),hl
    ld (_spxn_regs+1),bc
IF SPXF_ATOMIC_PROOF
    ld a,STAGE_WRITE
    call replace_mark
ENDIF
    ld hl,ROM_WRITE
    call _spxn_rom_ixcall
    jp c,replace_write_erom

    ld bc,(_spxn_regs+1)
    ld a,b
    or c
    jp z,replace_write_eproto
    ld l,(ix+10)
    ld h,(ix+11)
    or a
    sbc hl,bc
    jp c,replace_write_eproto
    ld (ix+10),l
    ld (ix+11),h
    ld l,(ix+8)
    ld h,(ix+9)
    add hl,bc
    ld (ix+8),l
    ld (ix+9),h
    jr replace_write_loop

replace_close:
    ld a,(ix-1)
    ld (_spxn_regs),a
IF SPXF_ATOMIC_PROOF
    ld a,STAGE_VCLOSE
    call replace_mark
ENDIF
    ld hl,ROM_VCLOSE
    call _spxn_rom_hlcall
    jp c,replace_discard_erom

    call replace_set_temp
    ld hl,COMMIT
    ld (_spxn_regs+3),hl
IF SPXF_ATOMIC_PROOF
    ld a,STAGE_CHMOD
    call replace_mark
ENDIF
    ld hl,ROM_CHMOD
    call _spxn_rom_ixcall
    jp c,replace_discard_erom

IF SPXF_ATOMIC_PROOF
    ld a,STAGE_VERIFY_TEMP
    call replace_mark
ENDIF
    call replace_set_temp
    call replace_verify
    ld a,l
    or a
    jp nz,replace_checked_return ; preserve OLD and the committed temp

    call replace_set_temp
    ld l,(ix+4)
    ld h,(ix+5)
    ld (_spxn_regs+3),hl
IF SPXF_ATOMIC_PROOF
    ld a,STAGE_RENAME
    call replace_mark
ENDIF
    ld hl,ROM_RENAME
    call _spxn_rom_ixcall
    jp c,replace_erom           ; failed rename keeps committed temp
IF SPXF_ATOMIC_PROOF
    ld a,STAGE_VERIFY_TARGET
    call replace_mark
ENDIF
    call replace_verify_target
    ld a,l
    cp 1
    jp nz,replace_return        ; exact match or I/O failure: never unlink

    ; A verified, committed temp was renamed in its own layer. Before
    ; peeling a mismatched destination, require translated OPEN/ENOENT for
    ; the source. A surviving temp or an ambiguous error leaves both alone.
    call replace_set_temp
    call replace_open_read
    jr c,replace_check_absent
    call replace_close_fd
    jp c,replace_erom
    jr replace_eproto
replace_check_absent:
    cp $02
    jp nz,replace_erom
    call _spxn_rom_error_clear
IF SPXF_ATOMIC_PROOF
    ld a,STAGE_UNSHADOW
    call replace_mark
ENDIF
    ; On old ROMs the preceding OPEN already primed the same mount.
    call replace_set_target
    ld hl,ROM_UNLINK
    call _spxn_rom_ixcall
    jp c,replace_erom
    call replace_verify_target ; one peel only, even on another mismatch
replace_checked_return:
    ld a,l
    cp 1
    jr nz,replace_return
replace_eproto:
    ld hl,-7
    jr replace_return

replace_write_erom:
    ld a,$FF
    jr replace_discard_open

replace_write_eproto:
    ld a,$F9

replace_discard_open:
    push af                     ; return code beneath the saved diagnostic
    ld a,(_spxn_rom_last_error) ; the failing step's byte outlives the cleanup
    push af
    ld a,(ix-1)
    ld (_spxn_regs),a
    ld hl,ROM_VCLOSE
    call _spxn_rom_hlcall
    jr replace_discard

replace_discard_erom:
    ld a,$FF
    push af
    ld a,(_spxn_rom_last_error)
    push af

replace_discard:
    call replace_set_temp
    ld hl,ROM_UNLINK
    call _spxn_rom_ixcall
    pop af
    ld (_spxn_rom_last_error),a
    pop hl
    ld l,h
    ld h,$FF
    jr replace_return

replace_erom:
    ld hl,-1

replace_return:
    ld sp,ix
    pop ix
    pop bc                      ; return address
    pop af                      ; target
    pop af                      ; temp
    pop af                      ; buf
    pop af                      ; len
    push bc
    ret

replace_set_temp:
    ld l,(ix+6)
    ld h,(ix+7)
    ld (_spxn_regs+5),hl
    ret

; Executed in Spectrum RAM through HLCALL while the cart sysvars are paged in.
replace_current_slot:
    ld a,($3F6F)
    add a,'0'
    or a
    ret

replace_set_target:
    ld l,(ix+4)
    ld h,(ix+5)
    ld (_spxn_regs+5),hl
    ret

replace_verify_target:
    call replace_set_target
; Return 0 for exact, +1 for a confirmed length/byte mismatch, negative
; for an uncertain result. In particular a READ or VCLOSE error never
; authorizes removal of a destination.
replace_verify:
    call replace_open_read
    jp c,replace_verify_open_error
    ld (ix-1),a
    ld bc,2                     ; SEEK_END, signed 32-bit offset zero
    call replace_seek_zero
    jp c,replace_verify_io
    ld hl,(_spxn_regs+3)
    ld a,h
    or l
    jp nz,replace_verify_different
    ld hl,(_spxn_regs+5)
    ld e,(ix-5)
    ld d,(ix-4)
    sbc hl,de                   ; OR above cleared carry
    jp nz,replace_verify_different
    ld a,d
    or e
    jp z,replace_verify_equal
    ld (ix+10),e
    ld (ix+11),d
    ld l,(ix-3)
    ld h,(ix-2)
    ld (ix+8),l
    ld (ix+9),h
    ld bc,0                     ; SEEK_SET
    call replace_seek_zero
    jr c,replace_verify_io
replace_read_loop:
    ld c,(ix+10)
    ld a,(ix+11)
    or a
    jr nz,replace_full_chunk
    ld a,c
    or a
    jr z,replace_verify_equal
    cp READ_CHUNK
    jr c,replace_read_chunk
replace_full_chunk:
    ld c,READ_CHUNK
replace_read_chunk:
    ld b,0
    ld (_spxn_regs+1),bc
    push ix
    pop hl
    ld de,-5-READ_CHUNK
    add hl,de
    ld (_spxn_regs+3),hl
    push hl
    push bc
    ld a,(ix-1)
    ld (_spxn_regs),a
    ld hl,ROM_READ
    call _spxn_rom_hlcall
    pop de                      ; requested
    pop bc                      ; buffer
    jr c,replace_verify_io
    ld hl,(_spxn_regs+1)
    ld a,h
    or l
    jr z,replace_verify_count
    ex de,hl
    sbc hl,de
    jr c,replace_verify_count
    ld l,(ix+10)
    ld h,(ix+11)
    sbc hl,de
    ld (ix+10),l
    ld (ix+11),h
    ld l,(ix+8)
    ld h,(ix+9)
replace_compare_byte:
    ld a,(bc)
    cp (hl)
    jr nz,replace_verify_different
    inc bc
    inc hl
    dec e                       ; 1..READ_CHUNK bytes
    jr nz,replace_compare_byte
    ld (ix+8),l
    ld (ix+9),h
    jr replace_read_loop

replace_verify_io:
    ld a,(_spxn_rom_last_error)
    push af
    ld a,(ix-1)
    call replace_close_fd
    pop af
    ld (_spxn_rom_last_error),a
replace_verify_open_error:
    ld hl,-1
    ret
replace_verify_count:
    ld hl,-7
    jr replace_verify_close
replace_verify_different:
    ld hl,1
    jr replace_verify_close
replace_verify_equal:
    ld hl,0
replace_verify_close:
    push hl
    ld a,(ix-1)
    call replace_close_fd
    pop hl
    ret nc
    jr replace_verify_open_error

replace_close_fd:
    ld (_spxn_regs),a
    ld hl,ROM_VCLOSE
    jp _spxn_rom_hlcall

replace_open_read:
    ld hl,0
    ld (_spxn_regs+1),hl
    inc hl                      ; O_RDONLY
    ld (_spxn_regs+3),hl
    ld hl,ROM_OPEN
    jp _spxn_rom_ixcall

replace_seek_zero:
    ld a,(ix-1)
    ld (_spxn_regs),a
    ld (_spxn_regs+1),bc
    ld hl,0
    ld (_spxn_regs+3),hl
    ld (_spxn_regs+5),hl
    ld hl,ROM_LSEEK
    jp _spxn_rom_ixcall

; NZ = nonempty, <=127 effective bytes, no trailing space; preserve HL and DE.
replace_path_valid:
    ld a,h
    or l
    ret z
    push hl
    ld b,128                    ; XFS field is 128 bytes including NUL
    ld c,' '
replace_path_scan:
    ld a,(hl)
    inc hl
    or a
    jr z,replace_path_end
    ld c,a
    djnz replace_path_scan
    ld c,' '                    ; no NUL in the first 128 bytes
replace_path_end:
    ld a,c
    cp ' '
    pop hl
    ret

IF SPXF_ATOMIC_PROOF
replace_mark:
    ld (_spxf_replace_last_stage),a
    ret

SECTION bss_user
_spxf_replace_last_stage:
    defb 0
ENDIF
