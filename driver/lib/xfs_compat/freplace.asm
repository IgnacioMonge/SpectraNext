; Positive new/existing discriminator for persistent files. Scan the parent
; directory for the basename instead of probing a missing child with OPEN or
; trusting O_EXCL (the physical RP2350 firmware accepts O_EXCL on an existing
; ROM-layer path). Then use exactly one write OPEN on the target.
; void esx_freplace(const char *path) __z88dk_fastcall
; On success esx_handle is nonzero and esx_result is 0 for a new file or 1
; for an existing file.

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN _esx_fclose
EXTERN xfs_mkdir_selected
EXTERN xfs_open_selected
EXTERN xfs_opendir_selected
EXTERN xfs_readdir_fail
EXTERN xfs_scratch_preserve
EXTERN xfs_scratch_restore
EXTERN xfs_select_slot0
EXTERN xfs_validate_open_path
ENDIF
IFNDEF SPXN_XFS_NO_REPLACE
; Positive new/existing discriminator for persistent files. Scan the parent
; directory for the basename instead of probing a missing child with OPEN or
; trusting O_EXCL (the physical RP2350 firmware accepts O_EXCL on an existing
; ROM-layer path). Then use exactly one write OPEN on the target.
; void esx_freplace(const char *path) __z88dk_fastcall
; On success esx_handle is nonzero and esx_result is 0 for a new file or 1
; for an existing file.
_esx_freplace:
PUBLIC _esx_freplace
    call xfs_validate_open_path
    jr c, xfs_replace_path_invalid
    cp '/'
    jr z, xfs_replace_path_invalid
    ; Replacement owns slot 0. Strip its optional prefix before parent/name
    ; decomposition; nonlocal replacement belongs to the native spxf API.
    ld a, (hl)
    sub '0'
    cp 4
    jr nc, xfs_replace_path_valid
    ld b, a
    inc hl
    ld a, (hl)
    cp ':'
    jr nz, xfs_replace_prefix_reset
    ld a, b
    or a
    jr nz, xfs_replace_path_invalid
    inc hl
    ; Stripping 0: must not expose another prefix to the ROM dispatcher.
    ld a, (hl)
    sub '0'
    cp 4
    jr nc, xfs_replace_path_valid
    inc hl
    ld a, (hl)
    dec hl
    cp ':'
    jr z, xfs_replace_path_invalid
    jr xfs_replace_path_valid
xfs_replace_prefix_reset:
    dec hl
    jr xfs_replace_path_valid
xfs_replace_path_invalid:
    xor a
    ld (_esx_handle), a
    ld hl, 0
    ld (_esx_result), hl
    ret
xfs_replace_path_valid:
    push hl
    call xfs_scratch_preserve
    pop hl
    call xfs_freplace
    jp xfs_scratch_restore

xfs_freplace:
    ld (replace_path), hl
    ld (replace_name), hl
    xor a
    ld (replace_slash), a
    ld (replace_slash + 1), a

    ; Validation already bounded this path to the XFS OPEN field.
    ld hl, (replace_path)
xfs_replace_scan_path:
    ld a, (hl)
    or a
    jr z, xfs_replace_path_scanned
    cp '/'
    jr nz, xfs_replace_scan_next
    ld (replace_slash), hl
    inc hl
    ld (replace_name), hl
    dec hl
xfs_replace_scan_next:
    inc hl
    jr xfs_replace_scan_path

xfs_replace_path_scanned:
    ; No nested operation changes the slot during this synchronous call.
    call xfs_select_slot0
    ld hl, (replace_slash)
    ld a, h
    or l
    jr z, xfs_replace_current_parent
    ld de, (replace_path)
    or a
    sbc hl, de
    jr z, xfs_replace_root_parent

    ; Copy the parent, excluding the final slash, into the 256-byte scratch.
    ld hl, (replace_path)
    ld bc, (replace_slash)
    ld de, XFS_DIR_SCRATCH
xfs_replace_copy_parent:
    ld a, h
    cp b
    jr nz, xfs_replace_copy_parent_byte
    ld a, l
    cp c
    jr z, xfs_replace_parent_ready
xfs_replace_copy_parent_byte:
    ld a, (hl)
    ld (de), a
    inc hl
    inc de
    jr xfs_replace_copy_parent
xfs_replace_parent_ready:
    xor a
    ld (de), a
    jr xfs_replace_open_parent

xfs_replace_current_parent:
    call xfs_replace_getcwd
    jp nz, xfs_replace_close_fail
    jr xfs_replace_open_parent

xfs_replace_root_parent:
    ld hl, XFS_DIR_SCRATCH
    ld (hl), '/'
    inc hl
    ld (hl), 0

xfs_replace_open_parent:
    ld hl, XFS_DIR_SCRATCH
    call xfs_opendir_selected
    ld a, (_esx_handle)
    or a
    jp z, xfs_replace_close_fail

xfs_replace_read_next:
    call xfs_replace_readdir_raw
    ld hl, (_esx_result)
    ld a, h
    or l
    jr z, xfs_replace_end_or_error
    call xfs_replace_name_matches
    jr nz, xfs_replace_read_next

    call _esx_fclose
    ld a, l
    or a
    jp nz, xfs_replace_close_fail
    ld hl, (replace_path)
    ld de, XFS_WRITE_TRUNC_DE
    ld bc, 0
    call xfs_replace_open_selected
    ld a, (_esx_handle)
    or a
    jp z, xfs_replace_result_zero
    ld hl, 1
    ld (_esx_result), hl
    ret

xfs_replace_end_or_error:
    call _spxn_rom_error
    ld a, l
    cp XFS_ERR_EOF
    jr z, xfs_replace_missing
    push hl
    call _esx_fclose
    pop hl
    call _spxn_rom_error_set
    jp xfs_replace_close_fail

xfs_replace_missing:
    call _esx_fclose
    ld a, l
    or a
    jp nz, xfs_replace_close_fail

    ; A committed directory is visible in the merged XFS tree but has no RAM
    ; parent node for a new child. Hardware returns ENOENT from OPEN|O_CREAT
    ; in that state. Re-MKDIR materializes the writable RAM view; if it was
    ; already RAM-backed MKDIR may report EEXIST, and the following OPEN is
    ; still the authoritative operation. Root children need no parent.
    ld hl, (replace_slash)
    ld a, h
    or l
    jr z, xfs_replace_current_parent_for_create
    ld de, (replace_path)
    or a
    sbc hl, de
    jr z, xfs_replace_parent_ready_for_create

    ld hl, (replace_path)
    ld bc, (replace_slash)
    ld de, XFS_DIR_SCRATCH
xfs_replace_recopy_parent:
    ld a, h
    cp b
    jr nz, xfs_replace_recopy_parent_byte
    ld a, l
    cp c
    jr z, xfs_replace_rematerialize_parent
xfs_replace_recopy_parent_byte:
    ld a, (hl)
    ld (de), a
    inc hl
    inc de
    jr xfs_replace_recopy_parent
xfs_replace_rematerialize_parent:
    xor a
    ld (de), a
    ld hl, XFS_DIR_SCRATCH
    call xfs_mkdir_selected
    jr xfs_replace_parent_ready_for_create

xfs_replace_current_parent_for_create:
    call xfs_replace_getcwd
    jp nz, xfs_replace_close_fail
    ld hl, XFS_DIR_SCRATCH
    call xfs_mkdir_selected

xfs_replace_parent_ready_for_create:
    ld hl, (replace_path)
    ld de, XFS_CREATE_DE
    ld bc, XFS_CREATE_BC
    call xfs_replace_open_selected
    jr xfs_replace_result_zero

; The scan directory has closed, so no predecessor remains to release.
xfs_replace_open_selected:
    ld a, 2
    ld (active_mode), a
    ld (active_path), hl
    jp xfs_open_selected

; A failed CLOSEDIR leaves the scan directory live. Publishing esx_handle
; (dir fd+1) with esx_result 0 would be the documented new-file signature and
; the consumer's unlink-if-new path would delete the existing file. Hide the
; handle and keep fd/kind private so esx_fclose() can retry the close.
xfs_replace_close_fail:
    xor a
    ld (_esx_handle), a
    ; Bit 7 revokes all I/O while preserving the namespace for CLOSE retry.
    ld hl, active_kind
    ld a, (hl)
    or a
    jr z, xfs_replace_result_zero
    set 7, (hl)
xfs_replace_result_zero:
    ld hl, 0
    ld (_esx_result), hl
    ret

; Resolve a slash-free replacement against the same current directory that
; OPEN will use. GETCWD writes into the existing 256-byte directory scratch.
; Z on success, NZ on ROM failure.
xfs_replace_getcwd:
    ld hl, XFS_DIR_SCRATCH
    ld (_spxn_regs + 3), hl
    call _spxn_rom_error_clear
    ld hl, ROM_GETCWD
    call _spxn_rom_hlcall
    bit 0, l
    ret

; Z when the raw ROM basename equals replace_name. This deliberately bypasses
; the compatibility dirent, whose public short-name view is capped at 14 bytes.
xfs_replace_name_matches:
    ld hl, (replace_name)
    ld de, XFS_DIR_SCRATCH
xfs_replace_name_loop:
    ld a, (de)
    cp (hl)
    ret nz
    or a
    ret z
    inc de
    inc hl
    jr xfs_replace_name_loop

; Private raw READDIR for the positive existence scan. The public wrapper below
; still synthesizes the legacy short dirent expected by product file browsers.
xfs_replace_readdir_raw:
    ld a, (active_kind)
    cp KIND_DIR
    jp nz, xfs_readdir_fail
    ld a, (active_fd)
    ld (_spxn_regs), a
    ld hl, XFS_DIR_SCRATCH
    ld (_spxn_regs + 3), hl
    call _spxn_rom_error_clear
    ld hl, ROM_READDIR
    call _spxn_rom_hlcall
    bit 0, l
    jp nz, xfs_readdir_fail
    ld hl, 1
    ld (_esx_result), hl
    ret
ENDIF
