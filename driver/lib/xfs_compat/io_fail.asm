; Archive member: xfs_compat/io_fail. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
xfs_io_fail:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_io_fail
ENDIF
    ld hl, 0
    ld (_esx_result), hl
    ret
