; Caller-owned read-only descriptors. OPEN inherits the current mount; the
; regular close only detaches. Only release_keep physically closes these fds.

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN xfs_open
ENDIF
IFDEF SPXN_XFS_KEEP_HANDLES
_spxn_xfs_open_keep:
PUBLIC _spxn_xfs_open_keep
    ld a, 3
    ld de, XFS_RDONLY_DE
    ld bc, 0
    call xfs_open
    ld a, (_esx_handle)
    ld l, a
    ld h, 0
    ret

ENDIF
