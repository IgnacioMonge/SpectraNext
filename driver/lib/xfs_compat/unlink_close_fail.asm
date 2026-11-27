; Archive member: xfs_compat/unlink_close_fail. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
xfs_unlink_close_fail:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_unlink_close_fail
ENDIF
    pop hl
    ld hl, 0
    ld (_esx_result), hl
    ret
