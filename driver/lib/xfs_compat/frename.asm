; Rename old path HL over the new path stored in esx_buf. The ROM operation
; is the same atomic promotion used by spxf_replace_atomic.

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN _esx_fclose
EXTERN xfs_path_result
EXTERN xfs_prime_mount
EXTERN xfs_select_slot0
EXTERN xfs_unlink_close_fail
ENDIF
_esx_frename:
PUBLIC _esx_frename
    push hl
    ld a, (active_kind)
    or a
    jr z, xfs_rename_no_previous
    call _esx_fclose
    ld a, l
    or a
IFDEF SPXN_LIB_MEMBER
    jp nz, xfs_unlink_close_fail
ELSE
    jr nz, xfs_unlink_close_fail
ENDIF
xfs_rename_no_previous:
    pop hl
    call xfs_select_slot0
    call xfs_prime_mount
    ld (_spxn_regs + 5), hl
    ld hl, (_esx_buf)
    ld (_spxn_regs + 3), hl
    call _spxn_rom_error_clear
    ld hl, ROM_RENAME
    call _spxn_rom_ixcall
    jp xfs_path_result
