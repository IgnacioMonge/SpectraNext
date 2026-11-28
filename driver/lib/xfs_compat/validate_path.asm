; Preflight before closing a predecessor or dispatching a path operation.
; Carry = invalid; local validators return the final non-NUL byte in A.
; Preserve HL, DE and BC; only overlength sets a diagnostic.

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
IFDEF SPXN_XFS_KEEP_HANDLES
IFDEF SPXN_XFS_TEST_TNFS_PATH
EXTERN xfs_test_tnfs_path
defc xfs_tnfs_path = xfs_test_tnfs_path
ELSE
EXTERN _spxn_rom_tnfs_path
defc xfs_tnfs_path = _spxn_rom_tnfs_path
ENDIF
xfs_validate_keep_path:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_validate_keep_path
ENDIF
    push de
    ld d, 1
    xor a
    jr xfs_validate_count_saved
ENDIF
xfs_validate_open_path:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_validate_open_path
PUBLIC xfs_validate_commit_path
PUBLIC xfs_validate_path
ENDIF
    ld a, 128                     ; XFS OPEN/RENAME fields include the NUL
    jr xfs_validate_path_count
xfs_validate_commit_path:
    ld a, 254                     ; CHMOD stores its mode after the path
    jr xfs_validate_path_count
xfs_validate_path:
    xor a                         ; 256-byte generic VFS path field
xfs_validate_path_count:
IFDEF SPXN_XFS_KEEP_HANDLES
    push de
    ld d, 0
xfs_validate_count_saved:
ENDIF
    push bc
    push hl
    ld b, a
    ld a, h
    cp $40
    jr c, xfs_validate_path_bad
    ld a, (hl)
    sub '0'
    cp 4
    jr nc, xfs_validate_path_scan
    inc hl
    ld a, h
    or l
    jr z, xfs_validate_path_bad
    ld a, (hl)
    cp ':'
    jr nz, xfs_validate_prefix_reset
    inc hl
    ld a, h
    or l
    jr z, xfs_validate_path_bad
    ; A generic path retains the 255-byte total cap, including its prefix.
    ld a, b
    or a
    jr nz, xfs_validate_path_scan
    ld b, 254
    jr xfs_validate_path_scan
xfs_validate_prefix_reset:
    dec hl
xfs_validate_path_scan:
IFDEF SPXN_XFS_KEEP_HANDLES
    ld e, b
ENDIF
    ld c, 0
xfs_validate_path_next:
    ld a, (hl)
    or a
    jr z, xfs_validate_path_end
    ld c, a
    inc hl
    ld a, h
    or l
    jr z, xfs_validate_path_bad
    djnz xfs_validate_path_next
xfs_validate_path_long:
    ld hl, XFS_ERR_NAMETOOLONG
    call _spxn_rom_error_set
    jr xfs_validate_path_bad
xfs_validate_path_end:
    ld a, c
    or a
    jr z, xfs_validate_path_bad
    cp ' '
    jr z, xfs_validate_path_bad
xfs_validate_path_good:
IFDEF SPXN_XFS_KEEP_HANDLES
    ld a, d
    or a
    jr z, xfs_validate_restore_final
    ld a, e
    sub b
    cp 128
    jr nc, xfs_validate_keep_provider
xfs_validate_restore_final:
    ld a, c
ENDIF
    pop hl
    pop bc
IFDEF SPXN_XFS_KEEP_HANDLES
    pop de
ENDIF
    or a
    ret
xfs_validate_path_bad:
    pop hl
    pop bc
IFDEF SPXN_XFS_KEEP_HANDLES
    pop de
ENDIF
    scf
    ret
IFDEF SPXN_XFS_KEEP_HANDLES
xfs_validate_keep_provider:
    pop hl
    pop bc
    pop de
    push hl
    push bc
    push de
    call xfs_tnfs_path
    ld a, l
    pop de
    pop bc
    pop hl
    or a
    ret nz
    push hl
    ld hl, XFS_ERR_NAMETOOLONG
    call _spxn_rom_error_set
    pop hl
    scf
    ret
ENDIF
