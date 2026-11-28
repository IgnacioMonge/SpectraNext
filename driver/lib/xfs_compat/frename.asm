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
EXTERN xfs_unlink_fail
EXTERN xfs_validate_open_path
ENDIF
_esx_frename:
PUBLIC _esx_frename
    call xfs_validate_open_path
    jp c, xfs_unlink_fail
    push hl
    ld hl, (_esx_buf)
    call xfs_validate_open_path
    jr c, xfs_rename_path_invalid
    ; The ROM does not prefix-parse the destination.
    inc hl
    ld a, (hl)
    cp ':'
    jr z, xfs_rename_path_invalid
    pop hl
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
xfs_rename_path_invalid:
    pop hl
    jp xfs_unlink_fail
