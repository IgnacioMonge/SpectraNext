; Archive member: xfs_compat/fopen_write_trunc. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN xfs_open
ENDIF
_esx_fopen_write_trunc:
PUBLIC _esx_fopen_write_trunc
    ld a, 2
    ld de, XFS_WRITE_TRUNC_DE
    ld bc, 0

IFDEF SPXN_LIB_MEMBER
    jp xfs_open
ENDIF
