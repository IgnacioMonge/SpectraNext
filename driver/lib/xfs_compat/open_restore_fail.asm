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
    ; The predecessor is still live after a failed close.  Hide the attempted
    ; new handle from the caller, but retain fd/kind so a retry can close it.
    xor a
    ld (_esx_handle), a
    ret
