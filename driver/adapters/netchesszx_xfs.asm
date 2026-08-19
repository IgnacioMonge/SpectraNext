; Compact XFS compatibility seam for NetChessZX/MirrorShift overlays.
; Keeps their esx_* globals and entry points, but all handles go through the
; Spectranext VFS jump table. READDIR returns only a NUL filename, so this
; adapter synthesizes the bounded short dirent expected by these products.

SECTION code_user

PUBLIC _esx_fopen
PUBLIC _esx_fcreate
PUBLIC _esx_fread
PUBLIC _esx_fwrite
PUBLIC _esx_fclose
PUBLIC _esx_funlink
PUBLIC _esx_opendir
PUBLIC _esx_readdir
PUBLIC _esx_mkdir
PUBLIC _esx_commit
PUBLIC _spxn_xfs_fseek

EXTERN _spxn_regs
EXTERN _spxn_rom_hlcall
EXTERN _spxn_rom_ixcall

defc ROM_OPENDIR  = $3EAE
defc ROM_OPEN     = $3EB1
defc ROM_UNLINK   = $3EB4
defc ROM_MKDIR    = $3EB7
defc ROM_CHMOD    = $3EC6
defc ROM_READ     = $3EC9
defc ROM_WRITE    = $3ECC
defc ROM_VCLOSE   = $3ED2
defc ROM_READDIR  = $3ED8
defc ROM_CLOSEDIR = $3EDB
defc ROM_SETMOUNTPOINT = $3EE7
; Hardware proof binds OPEN to the complete 16-bit flag word in DE
; (docs/status.md). O_RDONLY therefore travels as DE=$0001.
defc XFS_RDONLY_DE = $0001
defc XFS_CREATE_DE = $0302       ; O_WRONLY | O_CREAT | O_TRUNC
defc XFS_CREATE_BC = $01B6       ; 0666
defc XFS_SCRATCH = $672B
defc XFS_DIR_SCRATCH = $662B     ; full 256-byte READDIR receive area
defc XFS_CHUNK   = 160
defc KIND_FILE   = 1
defc KIND_DIR    = 2

; void esx_fopen(const char *path) __z88dk_fastcall
_esx_fopen:
    ld de, XFS_RDONLY_DE
    ld bc, 0
    jr xfs_open

; void esx_fcreate(const char *path) __z88dk_fastcall
_esx_fcreate:
    ld de, XFS_CREATE_DE
    ld bc, XFS_CREATE_BC

xfs_open:
    ld (active_path), hl
    call xfs_select_slot0
    ld hl, (active_path)
    ld (_spxn_regs + 5), hl
    ld (_spxn_regs + 3), de
    ld (_spxn_regs + 1), bc
    ld hl, ROM_OPEN
    call _spxn_rom_ixcall
    bit 0, l
    jr nz, xfs_open_fail
    ld a, (_spxn_regs)
    ld (active_fd), a
    ld a, KIND_FILE
    ld (active_kind), a
    ld a, (active_fd)
    inc a                       ; compatibility handle: never zero on success
    ld (_esx_handle), a
    ret
xfs_open_fail:
    xor a
    ld (_esx_handle), a
    ld (active_fd), a
    ld (active_kind), a
    ld (active_path), a
    ld (active_path + 1), a
    ret

; void esx_fread(void)
_esx_fread:
    ld a, (active_fd)
    ld (_spxn_regs), a
    ld hl, (_esx_buf)
    ld (_spxn_regs + 3), hl
    ld hl, (_esx_count)
    ld (_spxn_regs + 1), hl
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
    ld a, (active_fd)
    ld (_spxn_regs), a
    ld hl, (_esx_buf)
    ld (_spxn_regs + 5), hl
    ld hl, (_esx_count)
    ld (_spxn_regs + 1), hl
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
    or a
    jr z, xfs_close_fail
    cp KIND_DIR
    ld hl, ROM_VCLOSE
    jr nz, xfs_close_call
    ld hl, ROM_CLOSEDIR
xfs_close_call:
    ld a, (active_fd)
    ld (_spxn_regs), a
    call _spxn_rom_hlcall
    ld a, l
    and 1
    neg                         ; 0 success, $FF error
    ld l, a
    ld h, 0
    xor a
    ld (_esx_handle), a
    ld (active_fd), a
    ld (active_kind), a
    ld (active_path), a
    ld (active_path + 1), a
    ret
xfs_close_fail:
    ld hl, $00FF
    ret

; void esx_funlink(const char *path) __z88dk_fastcall
_esx_funlink:
    push hl
    call xfs_select_slot0
    pop hl
    ld (_spxn_regs + 5), hl
    ld hl, ROM_UNLINK
    call _spxn_rom_ixcall
    bit 0, l
    jr nz, xfs_unlink_fail
    ld hl, 1
    ld (_esx_result), hl
    ret

; void esx_mkdir(const char *path) __z88dk_fastcall
; Output: esx_result = 1 on success, 0 on error.
_esx_mkdir:
    push hl
    call xfs_select_slot0
    pop hl
    ld (_spxn_regs + 5), hl
    ld hl, ROM_MKDIR
    call _spxn_rom_ixcall
    jr xfs_path_result

; void esx_commit(const char *path) __z88dk_fastcall
; Output: esx_result = 1 on success, 0 on error.
_esx_commit:
    push hl
    call xfs_select_slot0
    pop hl
    ld (_spxn_regs + 5), hl
    ld hl, $8000
    ld (_spxn_regs + 3), hl
    ld hl, ROM_CHMOD
    call _spxn_rom_ixcall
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
; LSEEK ABI is unbound, so reopen and discard into overlay scratch.
_spxn_xfs_fseek:
    ld (seek_left), hl
    ld a, (active_fd)
    ld (_spxn_regs), a
    ld hl, ROM_VCLOSE
    call _spxn_rom_hlcall

    ld hl, (active_path)
    ld a, h
    or l
    jr z, xfs_seek_fail
    ld de, XFS_RDONLY_DE
    call xfs_open
    ld a, (_esx_handle)
    or a
    jr z, xfs_seek_fail
xfs_seek_loop:
    ld hl, (seek_left)
    ld a, h
    or l
    jr z, xfs_seek_ok
    ld bc, XFS_CHUNK
    ld a, h
    or a
    jr nz, xfs_seek_chunk
    ld a, l
    cp XFS_CHUNK
    jr nc, xfs_seek_chunk
    ld c, l
    ld b, 0
xfs_seek_chunk:
    ld (_esx_count), bc
    ld hl, XFS_SCRATCH
    ld (_esx_buf), hl
    push bc
    call _esx_fread
    pop bc
    ld hl, (_esx_result)
    or a
    sbc hl, bc
    jr nz, xfs_seek_fail
    ld hl, (seek_left)
    or a
    sbc hl, bc
    ld (seek_left), hl
    jr xfs_seek_loop
xfs_seek_ok:
    ld hl, 1
    ret
xfs_seek_fail:
    ld hl, 0
    ret

_esx_opendir:
    push hl
    call xfs_select_slot0
    pop hl
    ld (_spxn_regs + 5), hl
    ld hl, ROM_OPENDIR
    call _spxn_rom_ixcall
    bit 0, l
    jp nz, xfs_open_fail
    ld a, (_spxn_regs)
    ld (active_fd), a
    ld a, KIND_DIR
    ld (active_kind), a
    ld a, (active_fd)
    inc a
    ld (_esx_handle), a
    ret

_esx_readdir:
    ld a, (active_kind)
    cp KIND_DIR
    jr nz, xfs_readdir_fail
    ld a, (active_fd)
    ld (_spxn_regs), a
    ld hl, XFS_DIR_SCRATCH
    ld (_spxn_regs + 3), hl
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

; Pin every path lookup to the application's XFS slot. Slot 0 is the local
; XFS mount (`xfs://ram/`): the ROM's boot automount config carries exactly
; that one entry, so $3F97 is set for slot 0 and clear for 1-3. The current
; slot is global ROM state; the Launcher's Resource Index leaves it at 2, and
; a lookup against an unmounted slot returns ROM error $23 ("Filesystem not
; mounted") from the VFS dispatcher. SETMOUNTPOINT only range-checks A and
; stores $3F6F, so pinning slot 0 cannot fail and its carry is not tested.
xfs_select_slot0:
    push bc
    push de
    xor a
    ld (_spxn_regs), a
    ld hl, ROM_SETMOUNTPOINT
    call _spxn_rom_hlcall
    pop de
    pop bc
    ret

PUBLIC _esx_handle
PUBLIC _esx_buf
PUBLIC _esx_count
PUBLIC _esx_result

; UART is absent in this build. Reuse its fixed printer-buffer page for the
; compatibility globals instead of consuming the resident stack gap.
defc _esx_handle = $5B30
defc _esx_buf    = $5B31
defc _esx_count  = $5B33
defc _esx_result = $5B35
defc active_path = $5B37
defc seek_left   = $5B39
defc active_fd   = $5B3B
defc active_kind = $5B3C
