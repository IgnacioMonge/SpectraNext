; Idempotent cleanup also reaches owned descriptors hidden by a failed OPEN.
; Returns 0 / $FF. A failed CLOSEDIR retains ownership for retry.

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN _esx_fclose
ENDIF
IFDEF SPXN_XFS_KEEP_HANDLES
_spxn_xfs_close_active:
PUBLIC _spxn_xfs_close_active
    ld hl, 0
    ld a, (active_kind)
    or a
    ret z
    jp _esx_fclose

ENDIF
