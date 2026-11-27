; L = encoded fd+1. Returns 0 / $FF; failure leaves caller ownership intact.
; A successful close detaches this fd if it is currently borrowed.

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN xfs_clear_state
EXTERN xfs_close_fail
ENDIF
IFDEF SPXN_XFS_KEEP_HANDLES
_spxn_xfs_release_keep:
PUBLIC _spxn_xfs_release_keep
    ld a, l
    or a
    jp z, xfs_close_fail
    push hl
    dec a
    ld (_spxn_regs), a
    call _spxn_rom_error_clear
    ld hl, ROM_VCLOSE
    call _spxn_rom_hlcall
    pop de
    bit 0, l
    jp nz, xfs_close_fail
    ld a, (active_kind)
IFNDEF SPXN_XFS_NO_REPLACE
    and $7F
ENDIF
    cp KIND_BORROWED
    jr nz, xfs_keep_released
    ld a, (active_fd)
    inc a
    cp e
    call z, xfs_clear_state
xfs_keep_released:
    ld hl, 0
    ret
ENDIF
