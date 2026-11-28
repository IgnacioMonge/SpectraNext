; L = encoded fd+1. Close/detach any predecessor before borrowing this fd.
; Returns 1 on success, 0 on failure. The caller must own the encoded handle.

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN _esx_fclose
EXTERN xfs_clear_state
ENDIF
IFDEF SPXN_XFS_KEEP_HANDLES
_spxn_xfs_use_keep:
PUBLIC _spxn_xfs_use_keep
    ; An owned file cannot also be a caller-owned keep token. Do not close it
    ; and then borrow the same numeric descriptor after it has been consumed.
    ld a, (active_kind)
    and $7F
    cp KIND_FILE
    jr nz, xfs_keep_bind_start
    ld a, (active_fd)
    inc a
    cp l
    jr z, xfs_keep_bind_rejected
xfs_keep_bind_start:
    push hl
    ld a, (active_kind)
    or a
    jr z, xfs_keep_bind
    call _esx_fclose
    ld a, l
    or a
    jr nz, xfs_keep_bind_close_fail
xfs_keep_bind:
    pop hl
    ld a, l
    or a
    jr z, xfs_keep_bind_invalid
    ld (_esx_handle), a
    dec a
    ld (active_fd), a
    ld a, KIND_BORROWED
    ld (active_kind), a
    ld a, 1
    ld (active_mode), a
    ld hl, 1
    ret
xfs_keep_bind_close_fail:
    pop hl
    xor a
    ld (_esx_handle), a
    ld hl, 0
    ret
xfs_keep_bind_invalid:
    call xfs_clear_state
xfs_keep_bind_rejected:
    ld hl, 0
    ret

ENDIF
