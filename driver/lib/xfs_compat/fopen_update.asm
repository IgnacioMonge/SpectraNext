; Open an existing file for update without creating or truncating it.
; Hardware-proven semantics of DE=$0002: append via LSEEK_END keeps the
; prefix intact, a missing path stays absent, and opening another file
; invalidates this handle through the common xfs_open path.
; void esx_fopen_update(const char *path) __z88dk_fastcall

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN xfs_open
ENDIF
IFNDEF SPXN_XFS_NO_UPDATE
; Open an existing file for update without creating or truncating it.
; Hardware-proven semantics of DE=$0002: append via LSEEK_END keeps the
; prefix intact, a missing path stays absent, and opening another file
; invalidates this handle through the common xfs_open path.
; void esx_fopen_update(const char *path) __z88dk_fastcall
_esx_fopen_update:
PUBLIC _esx_fopen_update
    ld a, 2
    ld de, XFS_WRITE_UPDATE_DE
    ld bc, 0
    jp xfs_open
ENDIF
