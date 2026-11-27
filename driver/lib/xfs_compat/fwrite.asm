; void esx_fwrite(void)

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN xfs_io_fail
ENDIF
_esx_fwrite:
PUBLIC _esx_fwrite
    ld a, (active_kind)
    cp KIND_FILE
IFDEF SPXN_LIB_MEMBER
    jp nz, xfs_io_fail
ELSE
    jr nz, xfs_io_fail
ENDIF
    ld a, (active_mode)
    cp 2
IFDEF SPXN_LIB_MEMBER
    jp nz, xfs_io_fail
ELSE
    jr nz, xfs_io_fail
ENDIF
    ld a, (active_fd)
    ld (_spxn_regs), a
    ld hl, (_esx_buf)
    ld (_spxn_regs + 5), hl
    ld hl, (_esx_count)
    ld (_spxn_regs + 1), hl
    call _spxn_rom_error_clear
    ld hl, ROM_WRITE
    call _spxn_rom_ixcall
    bit 0, l
IFDEF SPXN_LIB_MEMBER
    jp nz, xfs_io_fail
ELSE
    jr nz, xfs_io_fail
ENDIF
    ld hl, (_spxn_regs + 1)
    ld (_esx_result), hl
    ret
