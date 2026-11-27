; Archive member: xfs_compat/opendir_selected. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN _esx_fclose
EXTERN xfs_open_fail
EXTERN xfs_publish_handle
ENDIF
IFNDEF SPXN_XFS_NO_DIR
xfs_opendir_selected:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_opendir_selected
ENDIF
    push hl
    ; Release the one compatibility handle before opening a directory.
    ld a, (active_kind)
    or a
    jr z, xfs_opendir_no_previous
    call _esx_fclose
    ld a, l
    or a
    jr nz, xfs_opendir_close_fail
xfs_opendir_no_previous:
    pop hl
    ld (_spxn_regs + 5), hl
    call _spxn_rom_error_clear
    ld hl, ROM_OPENDIR
    call _spxn_rom_ixcall
    bit 0, l
    jp nz, xfs_open_fail
    ld a, (_spxn_regs)
    ld (active_fd), a
    ld a, KIND_DIR
    ld (active_kind), a
    xor a
    ld (active_mode), a
    jp xfs_publish_handle
xfs_opendir_close_fail:
    pop hl
    xor a
    ld (_esx_handle), a
    ret

ENDIF
