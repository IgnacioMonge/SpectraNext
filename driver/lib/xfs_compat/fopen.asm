; void esx_fopen(const char *path) __z88dk_fastcall

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN xfs_open
ENDIF
_esx_fopen:
PUBLIC _esx_fopen
    ld a, 1
    ld de, XFS_RDONLY_DE
    ld bc, 0
    jp xfs_open
