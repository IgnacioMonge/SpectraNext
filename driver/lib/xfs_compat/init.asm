; Archive member: xfs_compat/init. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
_spxn_xfs_init:
PUBLIC _spxn_xfs_init
xfs_clear_state:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_clear_state
ENDIF
    xor a
    ld (_esx_handle), a
    ld (active_fd), a
    ld (active_kind), a
    ld (active_mode), a
    ld (active_path), a
    ld (active_path + 1), a
    ret
