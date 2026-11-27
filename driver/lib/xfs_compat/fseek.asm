; uint8_t spxn_xfs_fseek(uint16_t offset) __z88dk_fastcall
; Absolute SEEK_SET. The ROM dispatches A=fd, C=whence and DEHL=offset to
; XFS_CMD_LSEEK; the active ROM module and controller both implement it.

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
_spxn_xfs_fseek:
PUBLIC _spxn_xfs_fseek
    ld a, (active_kind)
    cp KIND_FILE
IFDEF SPXN_XFS_KEEP_HANDLES
    jr z, spxn_xfs_fseek_file_kind
    cp KIND_BORROWED
spxn_xfs_fseek_file_kind:
ENDIF
    jr nz, xfs_seek_pre_fail
    ld (_spxn_regs + 5), hl       ; low word of the signed offset
    ld a, (active_fd)
    ld (_spxn_regs), a
    xor a
    ld (_spxn_regs + 1), a        ; C = SEEK_SET
    ld (_spxn_regs + 2), a        ; B = 0
    ld (_spxn_regs + 3), a        ; DE = high word 0
    ld (_spxn_regs + 4), a
    call _spxn_rom_error_clear
    ld hl, ROM_LSEEK
    call _spxn_rom_ixcall
    bit 0, l
    jr nz, xfs_seek_pre_fail
    ld hl, 1
    ret
xfs_seek_pre_fail:
    ld hl, 0
    ret
