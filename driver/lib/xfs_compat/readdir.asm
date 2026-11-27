; Archive member: xfs_compat/readdir. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN xfs_readdir_fail
EXTERN xfs_scratch_preserve
EXTERN xfs_scratch_restore
ENDIF
IFNDEF SPXN_XFS_NO_DIR
_esx_readdir:
PUBLIC _esx_readdir
    call xfs_scratch_preserve
    call xfs_readdir_public
    jp xfs_scratch_restore

xfs_readdir_public:
    ld a, (active_kind)
    cp KIND_DIR
IFDEF SPXN_LIB_MEMBER
    jp nz, xfs_readdir_fail
ELSE
    jr nz, xfs_readdir_fail
ENDIF
    ld a, (active_fd)
    ld (_spxn_regs), a
    ld hl, XFS_DIR_SCRATCH
    ld (_spxn_regs + 3), hl
    call _spxn_rom_error_clear
    ld hl, ROM_READDIR
    call _spxn_rom_hlcall
    bit 0, l
IFDEF SPXN_LIB_MEMBER
    jp nz, xfs_readdir_fail
ELSE
    jr nz, xfs_readdir_fail
ENDIF

    ; esxDOS short dirent: attr, name NUL, time, date, size. The VFS has
    ; no such metadata here. Zero the stamp and publish size=1 so the
    ; existing browser accepts the filename; its XFS branch decodes the
    ; real timestamp embedded in the save name.
    ld hl, (_esx_buf)
    xor a
    ld (hl), a                    ; attr: regular file
    inc hl
    ld de, XFS_DIR_SCRATCH
    ld b, 14                      ; 1 + 14 + NUL + 8 = 24 bytes max
xfs_readdir_copy:
    ld a, (de)
    or a
    jr z, xfs_readdir_tail
    ld (hl), a
    inc de
    inc hl
    djnz xfs_readdir_copy
xfs_readdir_tail:
    xor a
    ld (hl), a
    push hl
    ld b, 8
xfs_readdir_zero:
    inc hl
    ld (hl), a
    djnz xfs_readdir_zero
    pop hl
    ld de, 5
    add hl, de
    ld (hl), 1                    ; synthetic nonzero size
    ld hl, 1
    ld (_esx_result), hl
    ret
ENDIF
