; Compact XFS compatibility seam for consumers with an established esx_* ABI.
; Keeps the compatibility globals and entry points, but all handles go through
; the Spectranext VFS jump table. READDIR returns only a NUL filename, so this
; adapter synthesizes the bounded short dirent expected by that ABI.

SECTION code_user

PUBLIC _esx_fopen
IFNDEF SPXN_XFS_NO_UPDATE
PUBLIC _esx_fopen_update
ENDIF
IFNDEF SPXN_XFS_NO_UPDATE
PUBLIC _esx_fseek_end
ENDIF
IFNDEF SPXN_XFS_NO_CREATE
PUBLIC _esx_fcreate
ENDIF
IFNDEF SPXN_XFS_NO_REPLACE
PUBLIC _esx_freplace
ENDIF
PUBLIC _esx_fopen_write_trunc
PUBLIC _esx_fread
PUBLIC _esx_fwrite
PUBLIC _esx_fclose
PUBLIC _esx_funlink
PUBLIC _esx_frename
IFNDEF SPXN_XFS_NO_DIR
PUBLIC _esx_opendir
ENDIF
IFNDEF SPXN_XFS_NO_DIR
PUBLIC _esx_readdir
ENDIF
PUBLIC _esx_mkdir
IFNDEF SPXN_XFS_NO_COMMIT
PUBLIC _esx_commit
ENDIF
PUBLIC _spxn_xfs_fseek
PUBLIC _spxn_xfs_init
PUBLIC _spxn_xfs_dir_scratch
PUBLIC _spxn_xfs_state_end

EXTERN _spxn_regs
EXTERN _spxn_rom_hlcall
EXTERN _spxn_rom_ixcall
EXTERN _spxn_rom_error
EXTERN _spxn_rom_error_clear
EXTERN _spxn_rom_error_set
IFDEF SPXF_MOUNT_PROFILE_1_6
EXTERN _spxf_mount_profile_ready
ENDIF

defc ROM_OPENDIR  = $3EAE
defc ROM_OPEN     = $3EB1
defc ROM_UNLINK   = $3EB4
defc ROM_MKDIR    = $3EB7
defc ROM_CHMOD    = $3EC6
defc ROM_READ     = $3EC9
defc ROM_WRITE    = $3ECC
defc ROM_LSEEK    = $3ECF
defc ROM_VCLOSE   = $3ED2
defc ROM_READDIR  = $3ED8
defc ROM_CLOSEDIR = $3EDB
defc ROM_GETCWD   = $3EE1
defc ROM_RENAME   = $3EE4
defc ROM_SETMOUNTPOINT = $3EE7
; Hardware proof binds OPEN to the complete 16-bit flag word in DE
; (docs/status.md). O_RDONLY therefore travels as DE=$0001.
defc XFS_RDONLY_DE = $0001
defc XFS_WRITE_UPDATE_DE = $0002  ; O_WRONLY, no CREATE, no TRUNC
defc XFS_CREATE_DE = $0302       ; O_WRONLY | O_CREAT | O_TRUNC
defc XFS_WRITE_TRUNC_DE = $0202  ; O_WRONLY | O_TRUNC
defc XFS_CREATE_BC = $01B6       ; 0666
defc XFS_ERR_NAMETOOLONG = $15
defc XFS_ERR_EOF = $21
IFNDEF SPXN_XFS_STATE_BASE
    ERROR "define SPXN_XFS_STATE_BASE from the consumer memory map"
ENDIF
IFNDEF SPXN_XFS_DIR_SCRATCH
    ERROR "define SPXN_XFS_DIR_SCRATCH from the consumer memory map"
ENDIF
defc XFS_DIR_SCRATCH = SPXN_XFS_DIR_SCRATCH ; full 256-byte READDIR area
; A consumer may intentionally place live bytes inside the 256-byte scratch
; when no disjoint block exists.  Define all three values to make every public
; scratch-using operation preserve that live subrange.  A zero size emits no
; guard code.
IFNDEF SPXN_XFS_SCRATCH_PRESERVE_BASE
    defc SPXN_XFS_SCRATCH_PRESERVE_BASE = 0
ENDIF
IFNDEF SPXN_XFS_SCRATCH_PRESERVE_SIZE
    ERROR "define SPXN_XFS_SCRATCH_PRESERVE_SIZE (zero when scratch is disjoint)"
ENDIF
IFNDEF SPXN_XFS_SCRATCH_PRESERVE_BACKUP
    defc SPXN_XFS_SCRATCH_PRESERVE_BACKUP = 0
ENDIF
; Fail assembly before a consumer can bind the adapter to wrapped, ROM-window
; or mutually overlapping storage.  The preserve source is intentionally a
; live subrange of scratch; its backup must be outside scratch and adapter state.
IF SPXN_XFS_STATE_BASE < $4000
    ERROR "SPXN_XFS_STATE_BASE must be writable Spectrum RAM"
ENDIF
IF SPXN_XFS_STATE_BASE + 20 > $10000
    ERROR "SPXN_XFS_STATE_BASE range wraps past RAM"
ENDIF
IF SPXN_XFS_DIR_SCRATCH < $4000
    ERROR "SPXN_XFS_DIR_SCRATCH must be writable Spectrum RAM"
ENDIF
IF SPXN_XFS_DIR_SCRATCH + 256 > $10000
    ERROR "SPXN_XFS_DIR_SCRATCH range wraps past RAM"
ENDIF
IF SPXN_XFS_STATE_BASE < SPXN_XFS_DIR_SCRATCH + 256
IF SPXN_XFS_DIR_SCRATCH < SPXN_XFS_STATE_BASE + 20
    ERROR "XFS state and directory scratch overlap"
ENDIF
ENDIF
IF SPXN_XFS_SCRATCH_PRESERVE_SIZE
IF SPXN_XFS_SCRATCH_PRESERVE_BASE < SPXN_XFS_DIR_SCRATCH
    ERROR "XFS preserve source must start inside directory scratch"
ENDIF
IF SPXN_XFS_SCRATCH_PRESERVE_BASE + SPXN_XFS_SCRATCH_PRESERVE_SIZE > SPXN_XFS_DIR_SCRATCH + 256
    ERROR "XFS preserve source must fit inside directory scratch"
ENDIF
IF SPXN_XFS_SCRATCH_PRESERVE_BACKUP < $4000
    ERROR "XFS preserve backup must be writable Spectrum RAM"
ENDIF
IF SPXN_XFS_SCRATCH_PRESERVE_BACKUP + SPXN_XFS_SCRATCH_PRESERVE_SIZE > $10000
    ERROR "XFS preserve backup range wraps past RAM"
ENDIF
IF SPXN_XFS_SCRATCH_PRESERVE_BACKUP < SPXN_XFS_DIR_SCRATCH + 256
IF SPXN_XFS_DIR_SCRATCH < SPXN_XFS_SCRATCH_PRESERVE_BACKUP + SPXN_XFS_SCRATCH_PRESERVE_SIZE
    ERROR "XFS preserve backup overlaps directory scratch"
ENDIF
ENDIF
IF SPXN_XFS_SCRATCH_PRESERVE_BACKUP < SPXN_XFS_STATE_BASE + 20
IF SPXN_XFS_STATE_BASE < SPXN_XFS_SCRATCH_PRESERVE_BACKUP + SPXN_XFS_SCRATCH_PRESERVE_SIZE
    ERROR "XFS preserve backup overlaps adapter state"
ENDIF
ENDIF
ENDIF
defc KIND_FILE   = 1
defc KIND_DIR    = 2
; Optional size gates, all off by default (full adapter, unchanged bytes):
; SPXN_XFS_NO_REPLACE drops esx_freplace, SPXN_XFS_NO_DIR opendir/readdir,
; SPXN_XFS_NO_CREATE fcreate, SPXN_XFS_NO_UPDATE fopen_update/fseek_end and
; SPXN_XFS_NO_COMMIT commit. Replace scans directories and may create.
IFNDEF SPXN_XFS_NO_REPLACE
IFDEF SPXN_XFS_NO_DIR
    ERROR "SPXN_XFS_NO_DIR requires SPXN_XFS_NO_REPLACE"
ENDIF
IFDEF SPXN_XFS_NO_CREATE
    ERROR "SPXN_XFS_NO_CREATE requires SPXN_XFS_NO_REPLACE"
ENDIF
ENDIF
IFDEF SPXN_XFS_KEEP_HANDLES
    defc KIND_BORROWED = 3
    PUBLIC _spxn_xfs_open_keep
    PUBLIC _spxn_xfs_use_keep
    PUBLIC _spxn_xfs_release_keep
    PUBLIC _spxn_xfs_close_active

; Idempotent cleanup also reaches owned descriptors hidden by a failed OPEN.
; Returns 0 / $FF, preserving the ordinary CLOSE retry semantics.
_spxn_xfs_close_active:
    ld hl, 0
    ld a, (active_kind)
    or a
    ret z
    jp _esx_fclose

; Caller-owned read-only descriptors. OPEN inherits the current mount; the
; regular close only detaches. Only release_keep physically closes these fds.
_spxn_xfs_open_keep:
    ld a, 3
    ld de, XFS_RDONLY_DE
    ld bc, 0
    call xfs_open
    ld a, (_esx_handle)
    ld l, a
    ld h, 0
    ret

; L = encoded fd+1. Close/detach any predecessor before borrowing this fd.
; Returns 1 on success, 0 on failure. The caller must own the encoded handle.
_spxn_xfs_use_keep:
    push hl
    ld a, (active_kind)
    or a
    jr z, xfs_keep_bind
    call _esx_fclose
    ld a, l
    or a
    jr nz, xfs_keep_bind_close_fail
xfs_keep_bind:
    pop hl
    ld a, l
    or a
    jr z, xfs_keep_bind_invalid
    ld (_esx_handle), a
    dec a
    ld (active_fd), a
    ld a, KIND_BORROWED
    ld (active_kind), a
    ld a, 1
    ld (active_mode), a
    ld hl, 1
    ret
xfs_keep_bind_close_fail:
    pop hl
    xor a
    ld (_esx_handle), a
    ld hl, 0
    ret
xfs_keep_bind_invalid:
    call xfs_clear_state
    ld hl, 0
    ret

; L = encoded fd+1. Returns 0 / $FF; failure leaves caller ownership intact.
; A successful close detaches this fd if it is currently borrowed.
_spxn_xfs_release_keep:
    ld a, l
    or a
    jp z, xfs_close_fail
    push hl
    dec a
    ld (_spxn_regs), a
    call _spxn_rom_error_clear
    ld hl, ROM_VCLOSE
    call _spxn_rom_hlcall
    pop de
    bit 0, l
    jp nz, xfs_close_fail
    ld a, (active_kind)
IFNDEF SPXN_XFS_NO_REPLACE
    and $7F
ENDIF
    cp KIND_BORROWED
    jr nz, xfs_keep_released
    ld a, (active_fd)
    inc a
    cp e
    call z, xfs_clear_state
xfs_keep_released:
    ld hl, 0
    ret
ENDIF

; void esx_fopen(const char *path) __z88dk_fastcall
_esx_fopen:
    ld a, 1
    ld de, XFS_RDONLY_DE
    ld bc, 0
    jp xfs_open

IFNDEF SPXN_XFS_NO_CREATE
; void esx_fcreate(const char *path) __z88dk_fastcall
_esx_fcreate:
    ld a, 2
    ld de, XFS_CREATE_DE
    ld bc, XFS_CREATE_BC
    jp xfs_open
ENDIF

IFNDEF SPXN_XFS_NO_UPDATE
; Open an existing file for update without creating or truncating it.
; Hardware-proven semantics of DE=$0002: append via LSEEK_END keeps the
; prefix intact, a missing path stays absent, and opening another file
; invalidates this handle through the common xfs_open path.
; void esx_fopen_update(const char *path) __z88dk_fastcall
_esx_fopen_update:
    ld a, 2
    ld de, XFS_WRITE_UPDATE_DE
    ld bc, 0
    jp xfs_open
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

    ; Locate the final slash. READDIR and this adapter both bind paths to at
    ; most 255 non-NUL bytes; reject a longer path before touching scratch RAM.
    ld hl, (replace_path)
    ld bc, 256
xfs_replace_scan_path:
    ld a, (hl)
    or a
    jr z, xfs_replace_path_scanned
    dec bc
    ld a, b
    or c
    jr z, xfs_replace_path_too_long
    ld a, (hl)
    cp '/'
    jr nz, xfs_replace_scan_next
    ld (replace_slash), hl
    inc hl
    ld (replace_name), hl
    dec hl
xfs_replace_scan_next:
    inc hl
    jr xfs_replace_scan_path

xfs_replace_path_too_long:
    ld a, (active_kind)
    or a
    call nz, _esx_fclose
    ld hl, XFS_ERR_NAMETOOLONG
    call _spxn_rom_error_set
    jp xfs_replace_close_fail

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

_esx_fopen_write_trunc:
    ld a, 2
    ld de, XFS_WRITE_TRUNC_DE
    ld bc, 0

xfs_open:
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
    jr z, xfs_open_selected
ENDIF
    call xfs_select_slot0
xfs_open_selected:
    ld hl, (active_path)
    ld (_spxn_regs + 5), hl
    ld (_spxn_regs + 3), de
    ld (_spxn_regs + 1), bc
    ; Attribute the diagnostic byte to this OPEN, not an earlier lookup.
    call _spxn_rom_error_clear
    ld hl, ROM_OPEN
    call _spxn_rom_ixcall
    bit 0, l
    jr nz, xfs_open_fail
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
xfs_open_fail:
    call xfs_clear_state
    ret

; void esx_fread(void)
_esx_fread:
    ld a, (active_kind)
    cp KIND_FILE
IFDEF SPXN_XFS_KEEP_HANDLES
    jr z, esx_fread_file_kind
    cp KIND_BORROWED
esx_fread_file_kind:
ENDIF
    jr nz, xfs_io_fail
    ld a, (active_mode)
    cp 1
    jr nz, xfs_io_fail
    ld a, (active_fd)
    ld (_spxn_regs), a
    ld hl, (_esx_buf)
    ld (_spxn_regs + 3), hl
    ld hl, (_esx_count)
    ld (_spxn_regs + 1), hl
    call _spxn_rom_error_clear
    ld hl, ROM_READ
    call _spxn_rom_hlcall
    bit 0, l
    jr nz, xfs_io_fail
    ld hl, (_spxn_regs + 1)
    ld (_esx_result), hl
    ret

xfs_io_fail:
    ld hl, 0
    ld (_esx_result), hl
    ret

; void esx_fwrite(void)
_esx_fwrite:
    ld a, (active_kind)
    cp KIND_FILE
    jr nz, xfs_io_fail
    ld a, (active_mode)
    cp 2
    jr nz, xfs_io_fail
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
    jr nz, xfs_io_fail
    ld hl, (_spxn_regs + 1)
    ld (_esx_result), hl
    ret

; uint8_t esx_fclose(void)
_esx_fclose:
    ld a, (active_kind)
IFNDEF SPXN_XFS_NO_REPLACE
    and $7F                       ; hidden replacement failures own only CLOSE
ELSE
    or a
ENDIF
    jr z, xfs_close_fail
IFDEF SPXN_XFS_KEEP_HANDLES
    cp KIND_BORROWED
    jr z, xfs_close_detach
ENDIF
    cp KIND_DIR
    ld hl, ROM_VCLOSE
    jr nz, xfs_close_call
    ld hl, ROM_CLOSEDIR
xfs_close_call:
    ld a, (active_fd)
    ld (_spxn_regs), a
    call _spxn_rom_error_clear
    call _spxn_rom_hlcall
    bit 0, l
    jr nz, xfs_close_fail
IFDEF SPXN_XFS_KEEP_HANDLES
xfs_close_detach:
ENDIF
    call xfs_clear_state
    ld hl, 0
    ret
xfs_open_restore_fail:
    pop af
    pop bc
    pop de
    pop hl
    ; The predecessor is still live after a failed close.  Hide the attempted
    ; new handle from the caller, but retain fd/kind so a retry can close it.
    xor a
    ld (_esx_handle), a
    ret
xfs_close_fail:
    ld hl, $00FF
    ret

; Through 1.5, XFS UNLINK, MKDIR and RENAME (1.4 page 0B
; $27DA/$2803/$2902) act on the mount of the previous XFS call, which
; may be another slot. OPENDIR on the same path stores the slot before its
; command and writes no caller buffer; close the directory if it opened.
; Preserves HL (the path).
xfs_prime_mount:
IFDEF SPXF_MOUNT_PROFILE_1_6
    ld a,(_spxf_mount_profile_ready)
    or a
    ret nz
ENDIF
    push hl
    ld (_spxn_regs + 5), hl
    ld hl, ROM_OPENDIR
    call _spxn_rom_ixcall
    bit 0, l                      ; Z = OPENDIR succeeded; LD keeps it
    ld hl, ROM_CLOSEDIR
    call z, _spxn_rom_hlcall      ; A = the directory it opened
    pop hl
    ret

; void esx_funlink(const char *path) __z88dk_fastcall
_esx_funlink:
    push hl
    ld a, (active_kind)
    or a
    jr z, xfs_unlink_no_previous
    call _esx_fclose
    ld a, l
    or a
    jr nz, xfs_unlink_close_fail
xfs_unlink_no_previous:
    pop hl
    call xfs_select_slot0
    call xfs_prime_mount
    ld (_spxn_regs + 5), hl
    call _spxn_rom_error_clear
    ld hl, ROM_UNLINK
    call _spxn_rom_ixcall
    bit 0, l
    jr nz, xfs_unlink_fail
    ld hl, 1
    ld (_esx_result), hl
    ret
xfs_unlink_close_fail:
    pop hl
    ld hl, 0
    ld (_esx_result), hl
    ret

; Rename old path HL over the new path stored in esx_buf. The ROM operation
; is the same atomic promotion used by spxf_replace_atomic.
_esx_frename:
    push hl
    ld a, (active_kind)
    or a
    jr z, xfs_rename_no_previous
    call _esx_fclose
    ld a, l
    or a
    jr nz, xfs_unlink_close_fail
xfs_rename_no_previous:
    pop hl
    call xfs_select_slot0
    call xfs_prime_mount
    ld (_spxn_regs + 5), hl
    ld hl, (_esx_buf)
    ld (_spxn_regs + 3), hl
    call _spxn_rom_error_clear
    ld hl, ROM_RENAME
    call _spxn_rom_ixcall
    jp xfs_path_result

; void esx_mkdir(const char *path) __z88dk_fastcall
; Output: esx_result = 1 on success, 0 on error.
_esx_mkdir:
    call xfs_select_slot0
xfs_mkdir_selected:
    call xfs_prime_mount
    ld (_spxn_regs + 5), hl
    call _spxn_rom_error_clear
    ld hl, ROM_MKDIR
    call _spxn_rom_ixcall
    jr xfs_path_result

IFNDEF SPXN_XFS_NO_COMMIT
; void esx_commit(const char *path) __z88dk_fastcall
; Output: esx_result = 1 on success, 0 on error.
_esx_commit:
    call xfs_select_slot0
    ld (_spxn_regs + 5), hl
    ld hl, $8000
    ld (_spxn_regs + 3), hl
    call _spxn_rom_error_clear
    ld hl, ROM_CHMOD
    call _spxn_rom_ixcall
ENDIF
xfs_path_result:
    ld a, l
    and 1
    xor 1
    ld l, a
    ld h, 0
    ld (_esx_result), hl
    ret
xfs_unlink_fail:
    ld hl, 0
    ld (_esx_result), hl
    ret

; uint8_t spxn_xfs_fseek(uint16_t offset) __z88dk_fastcall
; Absolute SEEK_SET. The ROM dispatches A=fd, C=whence and DEHL=offset to
; XFS_CMD_LSEEK; the active ROM module and controller both implement it.
_spxn_xfs_fseek:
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

IFNDEF SPXN_XFS_NO_DIR
_esx_opendir:
    call xfs_select_slot0
xfs_opendir_selected:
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

_esx_readdir:
    call xfs_scratch_preserve
    call xfs_readdir_public
    jp xfs_scratch_restore

xfs_readdir_public:
    ld a, (active_kind)
    cp KIND_DIR
    jr nz, xfs_readdir_fail
    ld a, (active_fd)
    ld (_spxn_regs), a
    ld hl, XFS_DIR_SCRATCH
    ld (_spxn_regs + 3), hl
    call _spxn_rom_error_clear
    ld hl, ROM_READDIR
    call _spxn_rom_hlcall
    bit 0, l
    jr nz, xfs_readdir_fail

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
xfs_readdir_fail:
    ld hl, 0
    ld (_esx_result), hl
    ret
ENDIF

IFNDEF SPXN_XFS_NO_UPDATE
; Seek the active file handle to end-of-file with a zero offset, so a caller
; can append with esx_fopen_update(). Returns L = 0 on success / $00FF on
; failure; on success the ROM's resulting position (the file size) remains in
; _spxn_regs DE:HL for callers that need to validate an exact length.
; uint8_t esx_fseek_end(void)
_esx_fseek_end:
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

; Pin every path lookup to the application's XFS slot. Slot 0 is the local
; XFS mount (`xfs://ram/`): the ROM's boot automount config carries exactly
; that one entry, so $3F97 is set for slot 0 and clear for 1-3. The current
; slot is global ROM state; the Launcher's Resource Index leaves it at 2, and
; a lookup against an unmounted slot returns ROM error $23 ("Filesystem not
; mounted") from the VFS dispatcher. SETMOUNTPOINT only range-checks A and
; stores $3F6F, so pinning slot 0 cannot fail and its carry is not tested.
xfs_select_slot0:
    push hl
    push bc
    push de
    xor a
    ld (_spxn_regs), a
    ld hl, ROM_SETMOUNTPOINT
    call _spxn_rom_hlcall
    pop de
    pop bc
    pop hl
    ret

PUBLIC _esx_handle
PUBLIC _esx_buf
PUBLIC _esx_count
PUBLIC _esx_result

; Consumer-owned fixed RAM. Every port must bind both regions to its own
; documented memory map; there are deliberately no silent address defaults.
defc _esx_handle = SPXN_XFS_STATE_BASE
defc _esx_buf    = SPXN_XFS_STATE_BASE + 1
defc _esx_count  = SPXN_XFS_STATE_BASE + 3
defc _esx_result = SPXN_XFS_STATE_BASE + 5
defc active_path = SPXN_XFS_STATE_BASE + 7
defc replace_path = SPXN_XFS_STATE_BASE + 9
defc active_fd   = SPXN_XFS_STATE_BASE + 11
defc active_kind = SPXN_XFS_STATE_BASE + 12
defc active_mode = SPXN_XFS_STATE_BASE + 13
defc replace_name = SPXN_XFS_STATE_BASE + 14
defc replace_slash = SPXN_XFS_STATE_BASE + 16
; Two bytes remain reserved so the consumer-owned state ABI does not move.
defc replace_reserved = SPXN_XFS_STATE_BASE + 18
defc _spxn_xfs_state_end = SPXN_XFS_STATE_BASE + 20
defc _spxn_xfs_dir_scratch = XFS_DIR_SCRATCH
PUBLIC _spxn_xfs_scratch_preserve_base
PUBLIC _spxn_xfs_scratch_preserve_size
PUBLIC _spxn_xfs_scratch_preserve_backup
defc _spxn_xfs_scratch_preserve_base = SPXN_XFS_SCRATCH_PRESERVE_BASE
defc _spxn_xfs_scratch_preserve_size = SPXN_XFS_SCRATCH_PRESERVE_SIZE
defc _spxn_xfs_scratch_preserve_backup = SPXN_XFS_SCRATCH_PRESERVE_BACKUP

_spxn_xfs_init:
xfs_clear_state:
    xor a
    ld (_esx_handle), a
    ld (active_fd), a
    ld (active_kind), a
    ld (active_mode), a
    ld (active_path), a
    ld (active_path + 1), a
    ret

; The compact ABI reserves compatibility handle zero for failure. A ROM fd of
; $FF cannot be represented as fd+1, so close it immediately instead of
; publishing zero while leaking a live descriptor.
xfs_publish_handle:
    ld a, (active_fd)
    inc a
    jr nz, xfs_publish_store
IFDEF SPXN_XFS_KEEP_HANDLES
    ; Even a borrowed OPEN must physically release unrepresentable fd $FF.
    ld a, KIND_FILE
    ld (active_kind), a
ENDIF
    call _esx_fclose
    xor a
    ; If rejecting fd $FF cannot close it, retain only CLOSE-retry ownership:
    ; READ/WRITE must not reach that descriptor through a zero public handle.
    ld (active_mode), a
xfs_publish_store:
    ld (_esx_handle), a
    ret
xfs_adapter_end:

xfs_scratch_preserve:
IF SPXN_XFS_SCRATCH_PRESERVE_SIZE
    ld hl, SPXN_XFS_SCRATCH_PRESERVE_BASE
    ld de, SPXN_XFS_SCRATCH_PRESERVE_BACKUP
    ld bc, SPXN_XFS_SCRATCH_PRESERVE_SIZE
    ldir
ENDIF
    ret

xfs_scratch_restore:
IF SPXN_XFS_SCRATCH_PRESERVE_SIZE
    push hl
    ld hl, SPXN_XFS_SCRATCH_PRESERVE_BACKUP
    ld de, SPXN_XFS_SCRATCH_PRESERVE_BASE
    ld bc, SPXN_XFS_SCRATCH_PRESERVE_SIZE
    ldir
    pop hl
ENDIF
    ret
