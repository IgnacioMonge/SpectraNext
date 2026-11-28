; Archive member: xfs_compat/open. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN _esx_fclose
EXTERN xfs_open_restore_fail
EXTERN xfs_open_selected
EXTERN xfs_select_slot0
EXTERN xfs_validate_open_path
IFDEF SPXN_XFS_KEEP_HANDLES
EXTERN xfs_validate_keep_path
ENDIF
ENDIF
xfs_open:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_open
ENDIF
    push af
IFDEF SPXN_XFS_KEEP_HANDLES
    cp 3
    jr nz, xfs_open_validate_local
    call xfs_validate_keep_path
    jr xfs_open_validated
xfs_open_validate_local:
ENDIF
    call xfs_validate_open_path
IFDEF SPXN_XFS_KEEP_HANDLES
xfs_open_validated:
ENDIF
    jr c, xfs_open_path_invalid
    pop af
    ; A carries the requested mode.  Preserve OPEN arguments while the common
    ; close path releases any predecessor. Preserve active_mode until it
    ; succeeds because a failed CLOSEDIR retains directory ownership.
    ld (active_path), hl
    push hl
    push de
    push bc
    push af
    ld a, (active_kind)
    or a
    jr z, xfs_open_restore_args
    call _esx_fclose
    ld a, l
    or a
    jp nz, xfs_open_restore_fail
xfs_open_restore_args:
    pop af
    ld (active_mode), a
    pop bc
    pop de
    pop hl
    ld (active_path), hl
IFDEF SPXN_XFS_KEEP_HANDLES
    ld a, (active_mode)
    cp 3
IFDEF SPXN_LIB_MEMBER
    jp z, xfs_open_selected
ELSE
    jr z, xfs_open_selected
ENDIF
ENDIF
    call xfs_select_slot0
IFDEF SPXN_LIB_MEMBER
    jp xfs_open_selected
ELSE
    jr xfs_open_selected
ENDIF
xfs_open_path_invalid:
    pop af
    xor a
    ld (_esx_handle), a
    ret
