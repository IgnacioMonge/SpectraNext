; Archive member: xfs_compat/opendir. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN xfs_opendir_selected
EXTERN xfs_select_slot0
EXTERN xfs_validate_path
ENDIF
IFNDEF SPXN_XFS_NO_DIR
_esx_opendir:
PUBLIC _esx_opendir
    call xfs_validate_path
    jr c, xfs_opendir_path_invalid
    call xfs_select_slot0
    jp xfs_opendir_selected
xfs_opendir_path_invalid:
    xor a
    ld (_esx_handle), a
    ret
ENDIF
