; Archive member: xfs_compat/close_fail. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
xfs_close_fail:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_close_fail
ENDIF
    ld hl, $00FF
    ret
