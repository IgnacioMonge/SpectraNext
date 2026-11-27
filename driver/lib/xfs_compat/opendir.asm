; Archive member: xfs_compat/opendir. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN xfs_opendir_selected
EXTERN xfs_select_slot0
ENDIF
IFNDEF SPXN_XFS_NO_DIR
_esx_opendir:
PUBLIC _esx_opendir
    call xfs_select_slot0
IFDEF SPXN_LIB_MEMBER
    jp xfs_opendir_selected
ENDIF
ENDIF
