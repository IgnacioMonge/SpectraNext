; Archive member: xfs_compat/open. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN _esx_fclose
EXTERN xfs_open_restore_fail
EXTERN xfs_open_selected
EXTERN xfs_select_slot0
ENDIF
xfs_open:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_open
ENDIF
    ; A carries the requested mode.  Preserve OPEN arguments while the common
    ; close path releases any predecessor; do not overwrite active_mode until
    ; that close succeeds, so a failed close retains the predecessor's I/O
    ; guard.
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
ENDIF
