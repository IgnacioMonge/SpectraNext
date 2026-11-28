; void esx_funlink(const char *path) __z88dk_fastcall

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN _esx_fclose
EXTERN xfs_prime_mount
EXTERN xfs_select_slot0
EXTERN xfs_unlink_close_fail
EXTERN xfs_unlink_fail
EXTERN xfs_validate_path
ENDIF
_esx_funlink:
PUBLIC _esx_funlink
    call xfs_validate_path
    jp c, xfs_unlink_fail
    push hl
    ld a, (active_kind)
    or a
    jr z, xfs_unlink_no_previous
    call _esx_fclose
    ld a, l
    or a
IFDEF SPXN_LIB_MEMBER
    jp nz, xfs_unlink_close_fail
ELSE
    jr nz, xfs_unlink_close_fail
ENDIF
xfs_unlink_no_previous:
    pop hl
    call xfs_select_slot0
    call xfs_prime_mount
    ld (_spxn_regs + 5), hl
    call _spxn_rom_error_clear
    ld hl, ROM_UNLINK
    call _spxn_rom_ixcall
    bit 0, l
    jp nz, xfs_unlink_fail
    ld hl, 1
    ld (_esx_result), hl
    ret
