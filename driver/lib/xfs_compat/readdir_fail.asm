; Archive member: xfs_compat/readdir_fail. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
IFNDEF SPXN_XFS_NO_DIR
xfs_readdir_fail:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_readdir_fail
ENDIF
    ld hl, 0
    ld (_esx_result), hl
    ret
ENDIF
