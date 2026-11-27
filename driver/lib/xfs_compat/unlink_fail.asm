; Archive member: xfs_compat/unlink_fail. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
xfs_unlink_fail:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_unlink_fail
ENDIF
    ld hl, 0
    ld (_esx_result), hl
    ret
