; void esx_commit(const char *path) __z88dk_fastcall
; Output: esx_result = 1 on success, 0 on error.

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN xfs_path_result
EXTERN xfs_select_slot0
EXTERN xfs_validate_commit_path
EXTERN xfs_unlink_fail
ENDIF
IFNDEF SPXN_XFS_NO_COMMIT
; void esx_commit(const char *path) __z88dk_fastcall
; Output: esx_result = 1 on success, 0 on error.
_esx_commit:
PUBLIC _esx_commit
    call xfs_validate_commit_path
    jp c, xfs_unlink_fail
    call xfs_select_slot0
    ld (_spxn_regs + 5), hl
    ld hl, $8000
    ld (_spxn_regs + 3), hl
    call _spxn_rom_error_clear
    ld hl, ROM_CHMOD
    call _spxn_rom_ixcall
IFDEF SPXN_LIB_MEMBER
    jp xfs_path_result
ENDIF
ENDIF
