; Seek the active file handle to end-of-file with a zero offset, so a caller
; can append with esx_fopen_update(). Returns L = 0 on success / $00FF on
; failure; on success the ROM's resulting position (the file size) remains in
; _spxn_regs DE:HL for callers that need to validate an exact length.
; uint8_t esx_fseek_end(void)

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
IFNDEF SPXN_XFS_NO_UPDATE
; Seek the active file handle to end-of-file with a zero offset, so a caller
; can append with esx_fopen_update(). Returns L = 0 on success / $00FF on
; failure; on success the ROM's resulting position (the file size) remains in
; _spxn_regs DE:HL for callers that need to validate an exact length.
; uint8_t esx_fseek_end(void)
_esx_fseek_end:
PUBLIC _esx_fseek_end
    ld a, (active_kind)
    cp KIND_FILE
IFDEF SPXN_XFS_KEEP_HANDLES
    jr z, esx_fseek_end_file_kind
    cp KIND_BORROWED
esx_fseek_end_file_kind:
ENDIF
    jr nz, xfs_seek_end_fail
    ld a, (active_fd)
    ld (_spxn_regs), a            ; A = fd
    ld a, 2
    ld (_spxn_regs + 1), a        ; C = SEEK_END
    xor a
    ld (_spxn_regs + 2), a        ; B = 0
    ld (_spxn_regs + 3), a        ; DE = high offset word 0
    ld (_spxn_regs + 4), a
    ld (_spxn_regs + 5), a        ; HL = low offset word 0
    ld (_spxn_regs + 6), a
    call _spxn_rom_error_clear
    ld hl, ROM_LSEEK
    call _spxn_rom_ixcall
    bit 0, l
    jr nz, xfs_seek_end_fail
    ld hl, 0
    ret
xfs_seek_end_fail:
    ld hl, $00FF
    ret
ENDIF
