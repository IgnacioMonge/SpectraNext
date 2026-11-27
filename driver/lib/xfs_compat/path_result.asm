; Archive member: xfs_compat/path_result. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
xfs_path_result:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_path_result
ENDIF
    ld a, l
    and 1
    xor 1
    ld l, a
    ld h, 0
    ld (_esx_result), hl
    ret
