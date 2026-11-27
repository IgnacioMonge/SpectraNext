; Archive member: xfs_compat/open_selected. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN xfs_open_fail
EXTERN xfs_publish_handle
ENDIF
xfs_open_selected:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_open_selected
ENDIF
    ld hl, (active_path)
    ld (_spxn_regs + 5), hl
    ld (_spxn_regs + 3), de
    ld (_spxn_regs + 1), bc
    ; Attribute the diagnostic byte to this OPEN, not an earlier lookup.
    call _spxn_rom_error_clear
    ld hl, ROM_OPEN
    call _spxn_rom_ixcall
    bit 0, l
IFDEF SPXN_LIB_MEMBER
    jp nz, xfs_open_fail
ELSE
    jr nz, xfs_open_fail
ENDIF
    ld a, (_spxn_regs)
    ld (active_fd), a
IFDEF SPXN_XFS_KEEP_HANDLES
    ld a, (active_mode)
    cp 3
    ld a, KIND_FILE
    jr nz, xfs_open_kind_ready
    ld a, 1
    ld (active_mode), a
    ld a, KIND_BORROWED
xfs_open_kind_ready:
ELSE
    ld a, KIND_FILE
ENDIF
    ld (active_kind), a
    jp xfs_publish_handle
