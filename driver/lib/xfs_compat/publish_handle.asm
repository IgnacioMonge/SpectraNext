; The compact ABI reserves compatibility handle zero for failure. A ROM fd of
; $FF cannot be represented as fd+1, so close it immediately instead of
; publishing zero while leaking a live descriptor.

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN _esx_fclose
ENDIF
xfs_publish_handle:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_publish_handle
ENDIF
    ld a, (active_fd)
    inc a
    jr nz, xfs_publish_store
IFDEF SPXN_XFS_KEEP_HANDLES
    ; Even a borrowed OPEN must physically release unrepresentable fd $FF.
    ld a, KIND_FILE
    ld (active_kind), a
ENDIF
    call _esx_fclose
    xor a
    ; A failed CLOSEDIR may retain private ownership; reject file I/O through
    ; this unrepresentable public handle regardless of the close result.
    ld (active_mode), a
xfs_publish_store:
    ld (_esx_handle), a
    ret
xfs_adapter_end:
