; void esx_fcreate(const char *path) __z88dk_fastcall

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN xfs_open
ENDIF
IFNDEF SPXN_XFS_NO_CREATE
; void esx_fcreate(const char *path) __z88dk_fastcall
_esx_fcreate:
PUBLIC _esx_fcreate
    ld a, 2
    ld de, XFS_CREATE_DE
    ld bc, XFS_CREATE_BC
    jp xfs_open
ENDIF
