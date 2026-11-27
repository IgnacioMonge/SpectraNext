; void esx_mkdir(const char *path) __z88dk_fastcall
; Output: esx_result = 1 on success, 0 on error.

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN xfs_mkdir_selected
EXTERN xfs_select_slot0
ENDIF
_esx_mkdir:
PUBLIC _esx_mkdir
    call xfs_select_slot0
IFDEF SPXN_LIB_MEMBER
    jp xfs_mkdir_selected
ENDIF
