; Archive member: xfs_compat/open_restore_fail. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
xfs_open_restore_fail:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_open_restore_fail
ENDIF
    pop af
    pop bc
    pop de
    pop hl
    ; Hide the attempted new handle. Only a failed CLOSEDIR retains private
    ; predecessor ownership; a failed VCLOSE has already cleared it.
    xor a
    ld (_esx_handle), a
    ret
