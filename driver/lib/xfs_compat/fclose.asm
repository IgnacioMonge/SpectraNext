; uint8_t esx_fclose(void)

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN xfs_clear_state
EXTERN xfs_close_fail
ENDIF
_esx_fclose:
PUBLIC _esx_fclose
    ld a, (active_kind)
IFNDEF SPXN_XFS_NO_REPLACE
    and $7F                       ; hidden replacement failures own only CLOSE
ELSE
    or a
ENDIF
IFDEF SPXN_LIB_MEMBER
    jp z, xfs_close_fail
ELSE
    jr z, xfs_close_fail
ENDIF
IFDEF SPXN_XFS_KEEP_HANDLES
    cp KIND_BORROWED
    jr z, xfs_close_detach
ENDIF
    cp KIND_DIR
    ld hl, ROM_VCLOSE
    jr nz, xfs_close_call
    ld hl, ROM_CLOSEDIR
xfs_close_call:
    push hl
    ld a, (active_fd)
    ld (_spxn_regs), a
    call _spxn_rom_error_clear
    call _spxn_rom_hlcall
    pop de
    push af
    bit 0, l
    jr z, xfs_close_success
    ld a, e
    cp ROM_VCLOSE & $FF
    ; VCLOSE consumes the descriptor before the backend can report carry.
    call z, xfs_clear_state
    pop af
    jp xfs_close_fail
xfs_close_success:
    pop af
IFDEF SPXN_XFS_KEEP_HANDLES
xfs_close_detach:
ENDIF
    call xfs_clear_state
    ld hl, 0
    ret
