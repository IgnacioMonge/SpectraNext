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

defc ROM_OPENDIR    = $3EAE
defc ROM_OPEN       = $3EB1
defc ROM_UNLINK     = $3EB4
defc ROM_CHMOD      = $3EC6
defc ROM_WRITE      = $3ECC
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
    dec sp                      ; ix-2: return code low byte during cleanup
IF SPXF_ATOMIC_PROOF
    xor a
    ld (_spxf_replace_last_stage),a
ENDIF

    ld a,(ix+4)
    or (ix+5)
    jr z,replace_einval
    ld a,(ix+6)
    or (ix+7)
    jr z,replace_einval

    ld l,(ix+4)
    ld h,(ix+5)
    ld e,(ix+6)
    ld d,(ix+7)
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
    bit 7,(ix+11)
    jr nz,replace_einval
    ld a,(ix+10)
    or (ix+11)
    jr z,replace_args_valid
    ld a,(ix+8)
    or (ix+9)
    jr z,replace_einval

replace_args_valid:
    ; XFS UNLINK does not store its mount slot (page 0B $27DA) and would act
    ; on the previous XFS call's mount. OPENDIR on the temp path stores it
    ; first and writes no buffer; close the directory if one opened.
    call replace_set_temp
    ld hl,ROM_OPENDIR
    call _spxn_rom_ixcall
    rr l                        ; carry = OPENDIR failed; LD keeps it
    ld hl,ROM_CLOSEDIR
    call nc,_spxn_rom_hlcall    ; A = the directory it opened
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
    rr l
    jp c,replace_erom
    ld a,(_spxn_regs)
    ld (ix-1),a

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
    rr l
    jr c,replace_write_erom

    ld bc,(_spxn_regs+1)
    ld a,b
    or c
    jr z,replace_write_eproto
    ld l,(ix+10)
    ld h,(ix+11)
    or a
    sbc hl,bc
    jr c,replace_write_eproto
    ld (ix+10),l
    ld (ix+11),h
    ld l,(ix+8)
    ld h,(ix+9)
    add hl,bc
    ld (ix+8),l
    ld (ix+9),h
    jr replace_write_loop

replace_close:
    call replace_set_fd
IF SPXF_ATOMIC_PROOF
    ld a,STAGE_VCLOSE
    call replace_mark
ENDIF
    ld hl,ROM_VCLOSE
    call _spxn_rom_hlcall
    rr l
    jr c,replace_discard_erom

    call replace_set_temp
    ld hl,COMMIT
    ld (_spxn_regs+3),hl
IF SPXF_ATOMIC_PROOF
    ld a,STAGE_CHMOD
    call replace_mark
ENDIF
    ld hl,ROM_CHMOD
    call _spxn_rom_ixcall
    rr l
    jr c,replace_discard_erom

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
    rr l
    jp c,replace_erom            ; committed temp is the recovery copy
    ld hl,0
    jr replace_return

replace_write_erom:
    ld a,$FF
    jr replace_discard_open

replace_write_eproto:
    ld a,$F9

replace_discard_open:
    ld (ix-2),a
    ld a,(_spxn_rom_last_error) ; the failing step's byte outlives the cleanup
    push af
    call replace_set_fd
    ld hl,ROM_VCLOSE
    call _spxn_rom_hlcall
    jr replace_discard

replace_discard_erom:
    ld a,$FF
    ld (ix-2),a
    ld a,(_spxn_rom_last_error)
    push af

replace_discard:
    call replace_set_temp
    ld hl,ROM_UNLINK
    call _spxn_rom_ixcall
    pop af
    ld (_spxn_rom_last_error),a
    ld l,(ix-2)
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

replace_set_fd:
    ld a,(ix-1)
    ld (_spxn_regs),a
    ret

IF SPXF_ATOMIC_PROOF
replace_mark:
    ld (_spxf_replace_last_stage),a
    ret

SECTION bss_user
_spxf_replace_last_stage:
    defb 0
ENDIF
