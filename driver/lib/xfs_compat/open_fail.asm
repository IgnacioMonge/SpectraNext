; Archive member: xfs_compat/open_fail. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN xfs_clear_state
ENDIF
xfs_open_fail:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_open_fail
ENDIF
    call xfs_clear_state
    ret
