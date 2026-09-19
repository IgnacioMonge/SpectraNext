; Emulated Spectranext ROM surface for the SPXI installer host harness.
;
; Test scaffolding, never linked into a product. It reproduces the documented
; jump-table layout (docs/storage.md, docs/memory.md) at the real addresses so
; an unmodified installer image can run under z88dk-ticks:
;
;   $007C PAGEOUT   $3FF9 PAGEIN   $3FFA HLCALL   $3FFD IXCALL
;   $3EAE.. VFS jump table, three bytes per slot
;   $3F6F current mount point, $3F97+slot mount presence
;
; Every jump-table call is journalled (id, A, BC, DE, HL, current slot, the
; first 24 bytes at HL, then the ROM result) so the host can assert on
; registers, carry, mount point, paths and call order.
;
; Paging is modelled, not stubbed. RESERVEPAGE consumes A as the owner tag it
; writes into the allocation table exactly like the cartridge ROM (a zero tag
; leaves the slot free), PUSHPAGEA/POPPAGEA keep the displaced page on the Z80
; stack, and each reserved page owns distinct storage, so a candidate that
; mis-uses the ABI or aliases reserved pages fails here instead of on hardware.
;
; Python injects the file table and installer image directly into the 64K test
; image before execution; no generated assembly fixture is involved.

defc CUR_SLOT     = $3F6F
defc MOUNT_FLAGS  = $3F97

; The journal normally owns $1000..$23FF (preloads start at $2400). A paging
; run needs $1000..$1FFF as the real Page A window, so it uses the shorter
; journal below the mock's own code and asserts on the file table, CRCs and
; allocator state instead.
defc LOG_BASE     = $1000
; Preloads start at $2400. Verify-before-rename plus the up-to-date probe
; overflow a 4K journal on a 3-entry update.
defc LOG_END      = $2400
defc LOG_PAGED_BASE = $0900
defc LOG_PAGED_END  = $0F00
defc LOG_STRIDE   = 48

; $1000..$1FFF is the real Page A window; $2000..$2FFF and $4000..$4FFF
; back two more mapped pages, so paging preloads must live outside them.
defc PAGE_WINDOW  = $1000
defc PAGE_SIZE    = $1000
defc PAGE_SHADOW  = $2000
defc PAGE_SHADOW2 = $4000
defc PAGE_FIRST   = $C1
defc PAGE_COUNT   = 25

defc FILE_TABLE   = $5D00
defc FILE_STRIDE  = 32
defc FILE_MAX     = 8
defc HEAP_BASE    = $2C00
defc HEAP_END     = $3E00
defc NEW_FILE_CAP = $0400

; Host-only controls live in the unused bytes immediately below FILE_TABLE so
; they do not move the tightly packed mock implementation below $1000.
defc initial_iff     = $5CF0
defc final_iff       = $5CF1
defc interrupt_fault = $5CF2

defc FD_BASE      = $14
defc FD_COUNT     = 4

defc ID_OPENDIR       = 1
defc ID_OPEN          = 2
defc ID_UNLINK        = 3
defc ID_MKDIR         = 4
defc ID_CHMOD         = 5
defc ID_READ          = 6
defc ID_WRITE         = 7
defc ID_LSEEK         = 8
defc ID_VCLOSE        = 9
defc ID_READDIR       = 10
defc ID_CLOSEDIR      = 11
defc ID_SETMOUNTPOINT = 12
defc ID_UNSUPPORTED   = 13
defc ID_RENAME        = 14

defc ERR_NOENT   = $02
defc ERR_EIO     = $03            ; errno.inc EIO
defc ERR_EXIST   = $0B
defc ERR_EOF     = $21
defc ERR_NOTMNT  = $23
defc ERR_BADF    = $06
defc ERR_MFILE   = $10
defc ERR_NOSPC   = $12
defc ERR_NOSYS   = $16

SECTION code_user
ORG $0000

PUBLIC harness_boot
PUBLIC harness_done
PUBLIC harness_log_ptr
PUBLIC harness_result_bc
PUBLIC harness_result_hl
PUBLIC harness_file_table
PUBLIC harness_file_count
PUBLIC harness_heap_ptr
PUBLIC harness_initial_iff
PUBLIC harness_final_iff
PUBLIC harness_interrupt_fault

harness_boot:
    di
    ld sp,$5F00
    ; $C1/$C2 are the ROM's own NMI screen copy: never free.
    ld a,$FF
    ld (page_table),a
    ld (page_table+1),a
    ld hl,LOG_BASE
    ld de,LOG_END
    ld a,(paging_mode)
    or a
    jr z,harness_boot_log
    ld hl,LOG_PAGED_BASE
    ld de,LOG_PAGED_END
harness_boot_log:
    ld (log_ptr),hl
    ld (log_end_ptr),de
    ld hl,HEAP_BASE
    ld (heap_ptr),hl
    ld a,(initial_iff)
    or a
    jr z,harness_boot_start
    ei
    nop
harness_boot_start:
    call $6000
    ld a,i
    jp pe,harness_final_iff_enabled
    xor a
    jr harness_final_iff_store
harness_final_iff_enabled:
    ld a,1
harness_final_iff_store:
    ld (final_iff),a
    di
    ld (result_bc),bc
    ld (result_hl),hl
harness_done:
    jr harness_done

rom_interrupt_check:
    push af
    ld a,i
    jp po,rom_interrupt_check_done
    ld a,1
    ld (interrupt_fault),a
rom_interrupt_check_done:
    pop af
    ret
rom_hlcall:
    call rom_interrupt_check
    jp (hl)
rom_ixcall:
    call rom_interrupt_check
    jp (ix)

    defs $007C - ASMPC
    ret                           ; $007C PAGEOUT
    defs $0080 - ASMPC

    ; ---------------------------------------------------------------- journal

; Records the call about to run. Preserves every register.
log_enter:
    ld (sv_iy),iy
    ld (sv_hl),hl
    ld (sv_de),de
    ld (sv_bc),bc
    ld (sv_a),a
    push af
    ld hl,(log_ptr)
    ld de,(log_end_ptr)
    or a
    sbc hl,de
    jr nc,log_enter_full
    ld hl,(log_ptr)
    ld (log_last),hl
    ld de,9
    add hl,de
    ld (log_res_ptr),hl
    ld de,(log_ptr)
    ld a,(log_id)
    ld (de),a
    inc de
    ld a,(sv_a)
    ld (de),a
    inc de
    ld hl,sv_bc
    ld bc,6
    ldir                          ; BC, DE, HL images
    ld a,(CUR_SLOT)
    ld (de),a
    inc de
    xor a
    ld (de),a                     ; result byte
    inc de
    ld (de),a                     ; out BC low
    inc de
    ld (de),a                     ; out BC high
    inc de
    ld hl,(sv_hl)
    ld bc,24
    ldir                          ; first 24 bytes at HL
    ld hl,(log_ptr)
    ld de,LOG_STRIDE
    add hl,de
    ld (log_ptr),hl
log_enter_full:
    pop af
    ld hl,(sv_hl)
    ld de,(sv_de)
    ld bc,(sv_bc)
    ret

; A = ROM result byte (0 = success), BC = returned BC. Preserves everything.
log_res:
    push hl
    push af
    ld hl,(log_res_ptr)
    pop af
    push af
    ld (hl),a
    inc hl
    ld (hl),c
    inc hl
    ld (hl),b
    pop af
    pop hl
    ret

; Capture the actual A returned by the ROM call before finish_ok replaces the
; diagnostic result byte with zero. Byte 36 was reserved in LOG_STRIDE.
log_out_a:
    push hl
    push de
    ld hl,(log_last)
    ld de,36
    add hl,de
    ld (hl),a
    pop de
    pop hl
    ret

finish_ok:
    push af
    call log_out_a
    xor a
    call log_res
    pop af
    ld iy,(sv_iy)
    or a
    ret

finish_err:
    call log_out_a
    call log_res
    ld iy,(sv_iy)
    scf
    ret

; HL = fault byte, a countdown to the one call that must fail. Each hit consumes
; one; only the hit that reaches zero returns a ROM error with carry. This lets
; host tests target a later write, close or commit deterministically.
fault_hit:
    ld a,(hl)
    or a
    ret z
    dec a
    ld (hl),a
    ret nz
    ld a,ERR_NOSPC
    scf
    ret

; ------------------------------------------------------------ file lookup
; HL = NUL-terminated path. Returns IX = entry, carry set on failure with the
; ROM error in A. Models the documented path dispatcher: an unmounted current
; slot fails before the filesystem driver is reached.
find_file:
    ld (sv_path),hl
    call slot_mounted
    ret c
    ld a,(file_count)
    or a
    jr z,find_file_missing
    ld b,a
    ld ix,FILE_TABLE
find_file_loop:
    push bc
    bit 0,(ix+25)
    jr z,find_file_next
    ld a,(CUR_SLOT)
    cp (ix+24)
    jr nz,find_file_next
    call name_matches
    jr z,find_file_hit
find_file_next:
    ld bc,FILE_STRIDE
    add ix,bc
    pop bc
    djnz find_file_loop
find_file_missing:
    ld a,ERR_NOENT
    scf
    ret
find_file_hit:
    pop bc
    xor a
    ret

; Compares the caller path against the 16-byte entry name. Z = equal.
name_matches:
    push ix
    pop de
    ld hl,(sv_path)
    ld b,24
name_matches_loop:
    ld a,(de)
    cp (hl)
    jr nz,name_matches_out
    or a
    jr z,name_matches_out
    inc hl
    inc de
    djnz name_matches_loop
    xor a
name_matches_out:
    ret

slot_mounted:
    push hl
    push de
    ld a,(CUR_SLOT)
    ld e,a
    ld d,0
    ld hl,MOUNT_FLAGS
    add hl,de
    ld a,(hl)
    or a
    pop de
    pop hl
    ret nz
    ld a,ERR_NOTMNT
    scf
    ret

; HL = path. Reuses an unlinked slot or appends a RAM-layer entry.
create_file:
    ld (sv_path),hl
    call slot_mounted
    ret c
    ld a,(file_count)
    or a
    jr z,create_file_append
    ld b,a
    ld ix,FILE_TABLE
create_file_scan:
    bit 0,(ix+25)
    jr z,create_file_reuse
    ld de,FILE_STRIDE
    add ix,de
    djnz create_file_scan
create_file_append:
    ld a,(file_count)
    cp FILE_MAX
    jp nc,create_file_full
    ld l,a
    ld h,0
    ld de,FILE_STRIDE
    call mul_hl_de
    ld de,FILE_TABLE
    add hl,de
    push hl
    pop ix
    ld (ix+26),0
    ld (ix+27),0
    ld (ix+28),NEW_FILE_CAP & $FF
    ld (ix+29),NEW_FILE_CAP / 256
    ld hl,(heap_ptr)
    ld (ix+30),l
    ld (ix+31),h
    ld de,NEW_FILE_CAP
    add hl,de
    ld de,HEAP_END
    push hl
    or a
    sbc hl,de
    pop hl
    jp nc,create_file_full
    ld (heap_ptr),hl
    ld a,(file_count)
    inc a
    ld (file_count),a
    jr create_file_named
create_file_reuse:
    ld (ix+26),0
    ld (ix+27),0
    ld (ix+28),NEW_FILE_CAP & $FF
    ld (ix+29),NEW_FILE_CAP / 256
    ld hl,(heap_ptr)
    ld (ix+30),l
    ld (ix+31),h
    ld de,NEW_FILE_CAP
    add hl,de
    ld de,HEAP_END
    push hl
    or a
    sbc hl,de
    pop hl
    jp nc,create_file_full
    ld (heap_ptr),hl
create_file_named:
    ld hl,(sv_path)
    push ix
    pop de
    ld b,24
create_file_name:
    ld a,(hl)
    ld (de),a
    or a
    jr z,create_file_pad
    inc hl
    inc de
    djnz create_file_name
    jr create_file_meta
create_file_pad:
    ld (de),a
    inc de
    djnz create_file_pad
create_file_meta:
    ld a,(CUR_SLOT)
    ld (ix+24),a
    ld (ix+25),1
    xor a
    ret
create_file_full:
    ld a,ERR_NOSPC
    scf
    ret

mul_hl_de:
    ld b,h
    ld c,l
    ld hl,0
mul_hl_de_loop:
    ld a,b
    or c
    ret z
    add hl,de
    dec bc
    jr mul_hl_de_loop

; HL = path. Root children need no table entry; nested paths require their
; parent to exist in the same slot and carry the directory flag.
parent_exists:
    ld de,0
    ld (parent_slash),de
    ld de,parent_path
    ld b,23
parent_copy:
    ld a,(hl)
    ld (de),a
    or a
    jr z,parent_copied
    cp '/'
    jr nz,parent_copy_next
    ld (parent_slash),de
parent_copy_next:
    inc hl
    inc de
    djnz parent_copy
    xor a
    ld (de),a
parent_copied:
    ld hl,(parent_slash)
    ld a,h
    or l
    jr z,parent_root
    ld de,parent_path
    or a
    sbc hl,de
    jr z,parent_root
    ld hl,(parent_slash)
    xor a
    ld (hl),a
    ld hl,parent_path
    call find_file
    ret c
    bit 2,(ix+25)
    jr z,parent_missing
    ; A committed-only directory is readable but cannot receive a new RAM
    ; child until MKDIR materializes its RAM overlay (physical layer probe).
    bit 3,(ix+25)
    jr z,parent_missing
parent_root:
    xor a
    ret
parent_missing:
    ld a,ERR_NOENT
    scf
    ret

; ------------------------------------------------------------ descriptors
; Returns A = fd. Carry set when the four-handle budget is spent.
alloc_fd:
    push ix
    pop hl
    ld ix,fd_table
    ld b,FD_COUNT
    ld c,FD_BASE
alloc_fd_loop:
    ld a,(ix+0)
    or a
    jr z,alloc_fd_free
    ld de,6
    add ix,de
    inc c
    djnz alloc_fd_loop
    ld a,ERR_MFILE
    scf
    ret
alloc_fd_free:
    ld (ix+0),1
    ld (ix+1),l
    ld (ix+2),h
    ld (ix+3),0
    ld (ix+4),0
    ld (ix+5),0
    ld a,c
    or a
    ret

; A = fd. Returns IX = descriptor slot, carry set when unknown.
find_fd:
    sub FD_BASE
    jr c,find_fd_bad
    cp FD_COUNT
    jr nc,find_fd_bad
    ld l,a
    ld h,0
    ld de,6
    call mul_hl_de
    ld de,fd_table
    add hl,de
    push hl
    pop ix
    ld a,(ix+0)
    or a
    jr z,find_fd_bad
    xor a
    ret
find_fd_bad:
    ld a,ERR_BADF
    scf
    ret

; IX = descriptor. Returns IY = file entry.
fd_entry:
    ld l,(ix+1)
    ld h,(ix+2)
    push hl
    pop iy
    ret

; --------------------------------------------------------------- handlers
do_setmountpoint:
    cp 4
    jr nc,do_setmountpoint_bad
    ld (CUR_SLOT),a
    jp finish_ok
do_setmountpoint_bad:
    ld a,ERR_NOENT
    jp finish_err

do_open:
    ld (sv_flags),de
    call phase_watch
    ld hl,fault_open
    call fault_hit
    jp c,finish_err
    ld hl,(sv_hl)
    call find_file
    jr nc,do_open_have
    ld a,(sv_flags+1)
    and $01                       ; O_CREAT
    jr nz,do_open_create
    ld a,ERR_NOENT
    jp finish_err
do_open_create:
    ld hl,(sv_hl)
    push hl
    call parent_exists
    pop hl
    jp c,finish_err
    call create_file
    jp c,finish_err
    jr do_open_ready
do_open_have:
do_open_truncate:
    bit 5,(ix+25)
    jr nz,do_open_ready
    ld a,(sv_flags+1)
    and $02                       ; O_TRUNC
    jr z,do_open_ready
    ld (ix+26),0
    ld (ix+27),0
do_open_ready:
    call alloc_fd
    jp c,finish_err
    ld (ix+5),1                    ; file namespace
    jp finish_ok

do_vclose:
    ld hl,fault_close
    call fault_hit
    jp c,finish_err
    ld a,(sv_a)
    call find_fd
    jp c,finish_err
    ld a,(ix+5)
    cp 1
    jr nz,do_vclose_bad_kind
    ld (ix+0),0
    xor a
    jp finish_ok
do_vclose_bad_kind:
    ld a,ERR_BADF
    jp finish_err

do_read:
    call phase_watch
    ld hl,fault_read
    call fault_hit
    jp c,finish_err
    ld a,(sv_a)
    call find_fd
    jp c,finish_err
    ld a,(ix+5)
    cp 1
    jp nz,do_read_bad_kind
    call fd_entry
    ld l,(iy+26)
    ld h,(iy+27)
    ld e,(ix+3)
    ld d,(ix+4)
    or a
    sbc hl,de
    jr c,do_read_none
    ld a,h
    or l
    jr z,do_read_none
    push hl
    pop de                        ; DE = available
    ld hl,(sv_bc)                 ; requested
    or a
    sbc hl,de
    jr c,do_read_go
    ld (sv_bc),de
do_read_go:
    ld bc,(sv_bc)
    ld a,b
    or c
    jr z,do_read_none
    ld e,(ix+3)
    ld d,(ix+4)
    bit 4,(iy+25)
    jr z,do_read_linear
    ld h,d
    ld l,e
    ld de,$9260
    or a
    sbc hl,de
    jr c,do_read_split_primary
split_tail_load:
    ld de,$3000
    add hl,de
    jr do_read_source_ready
do_read_split_primary:
    ld l,(iy+30)
    ld h,(iy+31)
    ld e,(ix+3)
    ld d,(ix+4)
    add hl,de
    jr do_read_source_ready
do_read_linear:
    ld l,(iy+30)
    ld h,(iy+31)
    add hl,de
do_read_source_ready:
    ld de,(sv_de)                 ; READ takes the buffer in DE
    ldir
    ld bc,(sv_bc)
    ld l,(ix+3)
    ld h,(ix+4)
    add hl,bc
    ld (ix+3),l
    ld (ix+4),h
    xor a
    jp finish_ok
do_read_none:
    ; Physical XFS READ at EOF is carry (Q11/Q13). BC=0 without carry is not
    ; a hardware-valid extra-byte probe.
    ld bc,0
    ld a,ERR_EOF
    jp finish_err
do_read_bad_kind:
    ld a,ERR_BADF
    jp finish_err

do_write:
    ld a,1
    ld (xfs_seen),a
do_write_faults:
    ld hl,fault_write
    call fault_hit
    jr nc,do_write_short
    ld bc,0
    jp finish_err
do_write_short:
    ld a,(fault_short)
    and $C0
    jp nz,do_write_count_special
    ld hl,fault_short
    call fault_hit
    jr nc,do_write_start
    ld bc,(sv_bc)
    ld a,b
    or c
    jr z,do_write_start
    ld bc,1
    ld (sv_bc),bc
do_write_start:
    ld a,(sv_a)
    call find_fd
    jp c,finish_err
    ld a,(ix+5)
    cp 1
    jp nz,do_write_bad_kind
    call fd_entry
    ld bc,(sv_bc)
    ld a,b
    or c
    jr z,do_write_done
    call write_journal
    bit 5,(iy+25)
    jr nz,do_write_sink
    ld l,(ix+3)
    ld h,(ix+4)
    add hl,bc
    ld e,(iy+28)
    ld d,(iy+29)
    push hl
    or a
    sbc hl,de
    pop hl
    jr c,do_write_go
    ld bc,0
    ld a,ERR_NOSPC
    jp finish_err
do_write_go:
    push hl                       ; new position
    ld l,(iy+30)
    ld h,(iy+31)
    ld e,(ix+3)
    ld d,(ix+4)
    add hl,de
    ex de,hl                      ; DE = destination
    ld hl,(sv_hl)                 ; WRITE takes the buffer in HL
    ldir
    pop hl
    ld (ix+3),l
    ld (ix+4),h
    ld e,(iy+26)
    ld d,(iy+27)
    push hl
    or a
    sbc hl,de
    pop hl
    jr c,do_write_done
    ld (iy+26),l
    ld (iy+27),h
    jr do_write_done
do_write_sink:
    ; A sink keeps its preloaded readable image: only the running length and
    ; CRC of the candidate's byte stream are recorded.
    ld l,(ix+3)
    ld h,(ix+4)
    ld bc,(sv_bc)
    add hl,bc
    ld (ix+3),l
    ld (ix+4),h
do_write_done:
    ; Fault-only model of a ROM/XFS write that reports the full byte count but
    ; leaves different bytes behind. Production must detect this by reopening
    ; and checking the final path, not by trusting WRITE/VCLOSE alone.
    ld hl,fault_corrupt
    call fault_hit
    jr nc,do_write_return
    bit 5,(iy+25)
    jr nz,do_write_return
    ld l,(iy+30)
    ld h,(iy+31)
    inc (hl)
do_write_return:
    ld bc,(sv_bc)
    xor a
    jp finish_ok
do_write_bad_kind:
    ld a,ERR_BADF
    jp finish_err

; The two documented phases: the remote package is read and closed before the
; first XFS write. Any later source-slot lookup or read is a phase violation.
phase_watch:
    push af
    ld a,(xfs_seen)
    or a
    jr z,phase_watch_done
    ld a,(CUR_SLOT)
    or a
    jr z,phase_watch_done
    ld a,1
    ld (phase_fault),a
phase_watch_done:
    pop af
    ret

; HL = word slot index for the file record in IY.
write_slot:
    push iy
    pop hl
    ld a,l
    rrca
    rrca
    rrca
    rrca
    rrca
    and FILE_MAX - 1
    add a,a
    ld l,a
    ld h,0
    ret

; Accumulate the exact bytes written to this file: length plus CRC-16/CCITT.
; Files far larger than the 64K test image are verified this way.
write_journal:
    push af
    push bc
    push de
    push hl
    call write_slot
    ld de,file_written
    add hl,de
    ld e,(hl)
    inc hl
    ld d,(hl)
    push hl
    ld hl,(sv_bc)
    add hl,de
    ex de,hl
    pop hl
    ld (hl),d
    dec hl
    ld (hl),e
    call write_slot
    ld de,file_crc
    add hl,de
    push hl
    ld e,(hl)
    inc hl
    ld d,(hl)
    ld hl,(sv_hl)
    ld bc,(sv_bc)
    call crc_stream
    pop hl
    ld (hl),e
    inc hl
    ld (hl),d
    pop hl
    pop de
    pop bc
    pop af
    ret

crc_stream:
    ld a,b
    or c
    ret z
    ld a,(hl)
    inc hl
    xor d
    ld d,a
    push bc
    ld b,8
crc_stream_bit:
    sla e
    rl d
    jr nc,crc_stream_next
    ld a,d
    xor $10
    ld d,a
    ld a,e
    xor $21
    ld e,a
crc_stream_next:
    djnz crc_stream_bit
    pop bc
    dec bc
    jr crc_stream

do_lseek:
    ld (sv_seek),hl
    ld a,(sv_a)
    call find_fd
    jp c,finish_err
    ld a,(ix+5)
    cp 1
    jr nz,do_lseek_bad_kind
    call fd_entry
    ld a,(sv_bc)                  ; C = whence
    or a
    jr z,do_lseek_set
    dec a
    jr z,do_lseek_cur
    dec a
    jr z,do_lseek_end
    ld a,ERR_NOENT
    jp finish_err
do_lseek_set:
    ld hl,(sv_seek)
    jr do_lseek_store
do_lseek_cur:
    ld l,(ix+3)
    ld h,(ix+4)
    ld de,(sv_seek)
    add hl,de
    jr do_lseek_store
do_lseek_end:
    ld l,(iy+26)
    ld h,(iy+27)
    ld de,(sv_seek)
    add hl,de
do_lseek_store:
    ld (ix+3),l
    ld (ix+4),h
    ld de,0
    xor a
    jp finish_ok
do_lseek_bad_kind:
    ld a,ERR_BADF
    jp finish_err

do_unlink:
    ld hl,fault_unlink
    call fault_hit
    jp c,finish_err
    ld hl,(sv_hl)
    call find_file
    jp c,finish_err
    ; Flash-backed files reject UNLINK with EIO; RAM exists still clears.
    bit 1,(ix+25)
    jr nz,do_unlink_committed
    ld (ix+25),0
    xor a
    jp finish_ok
do_unlink_committed:
do_chmod_committed:
    ld a,ERR_EIO
    jp finish_err

do_mkdir:
    call find_file
    jr nc,do_mkdir_exists
    ld hl,(sv_hl)
    push hl
    call parent_exists
    pop hl
    jp c,finish_err
    call create_file
    jp c,finish_err
    ld (ix+25),13                 ; exists + directory + RAM parent
    xor a
    jp finish_ok
do_mkdir_exists:
    bit 2,(ix+25)
    jr z,do_mkdir_already_writable
    bit 3,(ix+25)
    jr nz,do_mkdir_already_writable
    set 3,(ix+25)                 ; materialize RAM view over flash parent
    xor a
    jp finish_ok
do_mkdir_already_writable:
    ld a,ERR_EXIST
    jp finish_err

do_chmod:
    ld hl,fault_chmod
    call fault_hit
    jp c,finish_err
    ld hl,(sv_hl)
    call find_file
    jp c,finish_err
    ld a,(sv_flags+1)
    and $80                       ; XFS commit flag $8000
    jr z,do_chmod_done
    bit 1,(ix+25)
    jr nz,do_chmod_committed
    ld a,(ix+25)
    or 2
    and $F7                       ; commit consumes the RAM directory view
    ld (ix+25),a
do_chmod_done:
    xor a
    jp finish_ok

do_opendir:
    ld hl,fault_opendir
    call fault_hit
    jp c,finish_err
    ld hl,(sv_hl)
    call find_file
    jp c,finish_err
    bit 2,(ix+25)
    jr z,do_opendir_notdir
    call alloc_fd
    jp c,finish_err
    ld (ix+5),2                    ; directory namespace
    jp finish_ok
do_opendir_notdir:
    ld a,ERR_NOENT
    jp finish_err

do_readdir:
    ld a,(sv_a)
    call find_fd
    jp c,finish_err
    ld a,(ix+5)
    cp 2
    jp nz,do_readdir_bad_kind
    push ix
    pop hl
    ld (readdir_fd),hl
    ld e,(ix+1)
    ld d,(ix+2)
    ld (readdir_dir),de
    ld a,(ix+3)
    ld (readdir_index),a

do_readdir_scan:
    ld a,(file_count)
    ld b,a
    ld a,(readdir_index)
    cp b
    jr nc,do_readdir_eof

    ; Advance the descriptor cursor before examining this table entry.
    ld l,a
    ld h,0
    ld de,FILE_STRIDE
    call mul_hl_de
    ld de,FILE_TABLE
    add hl,de
    ld (readdir_candidate),hl
    ld a,(readdir_index)
    inc a
    ld (readdir_index),a
    ld ix,(readdir_fd)
    ld (ix+3),a

    ld iy,(readdir_candidate)
    bit 0,(iy+25)
    jr z,do_readdir_scan
    ld a,(CUR_SLOT)
    cp (iy+24)
    jr nz,do_readdir_scan

    ; Candidate must be a direct child of the opened directory. Compare the
    ; complete parent path, require one slash, then reject deeper descendants.
    ld hl,(readdir_dir)
do_readdir_parent_prefix:
    ld a,(hl)
    or a
    jr z,do_readdir_parent_done
    cp (iy+0)
    jr nz,do_readdir_scan
    inc hl
    inc iy
    jr do_readdir_parent_prefix
do_readdir_parent_done:
    ld a,(iy+0)
    cp '/'
    jr nz,do_readdir_scan
    inc iy
    ld a,(iy+0)
    or a
    jr z,do_readdir_scan
    push iy
    pop hl
    ld (readdir_name),hl
do_readdir_validate_name:
    ld a,(iy+0)
    or a
    jr z,do_readdir_copy_name
    cp '/'
    jr z,do_readdir_scan
    inc iy
    jr do_readdir_validate_name

do_readdir_copy_name:
    ld hl,(readdir_name)
    ld de,(sv_de)
do_readdir_copy_byte:
    ld a,(hl)
    ld (de),a
    inc hl
    inc de
    or a
    jr nz,do_readdir_copy_byte
    xor a
    jp finish_ok

do_readdir_eof:
    ld a,ERR_EOF
    jp finish_err
do_readdir_bad_kind:
    ld a,ERR_BADF
    jp finish_err

do_closedir:
    ld hl,fault_closedir
    call fault_hit
    jp c,finish_err
    ld a,(sv_a)
    call find_fd
    jp c,finish_err
    ld a,(ix+5)
    cp 2
    jr nz,do_closedir_bad_kind
    ld (ix+0),0
    xor a
    jp finish_ok
do_closedir_bad_kind:
    ld a,ERR_BADF
    jp finish_err

do_unsupported:
    ld a,ERR_NOSYS
    jp finish_err

; ----------------------------------------------------------------- stubs
stub_opendir:
    ld (log_id_store),a
    ld a,ID_OPENDIR
    ld (log_id),a
    ld a,(log_id_store)
    call log_enter
    jp do_opendir
stub_open:
    ld (log_id_store),a
    ld a,ID_OPEN
    ld (log_id),a
    ld a,(log_id_store)
    call log_enter
    jp do_open
stub_unlink:
    ld (log_id_store),a
    ld a,ID_UNLINK
    ld (log_id),a
    ld a,(log_id_store)
    call log_enter
    jp do_unlink
stub_mkdir:
    ld (log_id_store),a
    ld a,ID_MKDIR
    ld (log_id),a
    ld a,(log_id_store)
    call log_enter
    jp do_mkdir
stub_chmod:
    ld (log_id_store),a
    ld a,ID_CHMOD
    ld (log_id),a
    ld a,(log_id_store)
    call log_enter
    ld (sv_flags),de
    jp do_chmod
stub_read:
    ld (log_id_store),a
    ld a,ID_READ
    ld (log_id),a
    ld a,(log_id_store)
    call log_enter
    jp do_read
stub_write:
    ld (log_id_store),a
    ld a,ID_WRITE
    ld (log_id),a
    ld a,(log_id_store)
    call log_enter
    jp do_write
stub_lseek:
    ld (log_id_store),a
    ld a,ID_LSEEK
    ld (log_id),a
    ld a,(log_id_store)
    call log_enter
    jp do_lseek
stub_vclose:
    ld (log_id_store),a
    ld a,ID_VCLOSE
    ld (log_id),a
    ld a,(log_id_store)
    call log_enter
    jp do_vclose
stub_readdir:
    ld (log_id_store),a
    ld a,ID_READDIR
    ld (log_id),a
    ld a,(log_id_store)
    call log_enter
    jp do_readdir
stub_closedir:
    ld (log_id_store),a
    ld a,ID_CLOSEDIR
    ld (log_id),a
    ld a,(log_id_store)
    call log_enter
    jp do_closedir
stub_setmountpoint:
    ld (log_id_store),a
    ld a,ID_SETMOUNTPOINT
    ld (log_id),a
    ld a,(log_id_store)
    call log_enter
    jp do_setmountpoint
; A = owner tag in, page out, carry = no free page. The tag is stored in the
; allocation table; a zero tag leaves the slot free, so the next call returns
; the same page again. On exhaustion the ROM leaves the last scanned tag in A.
stub_reservepage:
    ex af,af'
    ld b,PAGE_COUNT
    ld hl,page_table
reservepage_scan:
    ld a,(hl)
    or a
    jr z,reservepage_free
    inc l
    djnz reservepage_scan
    scf
    ret
reservepage_free:
    ex af,af'
    ld (hl),a
    ld de,page_table
    or a
    sbc hl,de
    ld a,l
    add a,PAGE_FIRST
    or a
    ret

; A = page to release. Releasing a page that is not reserved is a candidate
; defect, not a ROM behaviour, so the harness records it.
stub_freepage:
    call page_slot
    jr c,freepage_bad
    ld a,(hl)
    or a
    jr z,freepage_bad
    ld (hl),0
    xor a
    ret
freepage_bad:
    ld a,1
    ld (page_fault),a
    or a
    ret

; Carry set when A is outside the allocator range; otherwise HL = table slot.
page_slot:
    sub PAGE_FIRST
    ret c
    cp PAGE_COUNT
    ccf
    ret c
    ld l,a
    ld h,0
    ld de,page_table
    add hl,de
    or a
    ret

; $3E81 PUSHPAGEA: page in A, keep the displaced Page A on the Z80 stack.
stub_pushpagea:
    ld (page_hl),hl
    ld hl,(page_a)
    ex (sp),hl
    push hl
    call page_setpagea
    ld hl,(page_hl)
    ret

; $3E84 POPPAGEA: restore the page PUSHPAGEA stacked.
stub_poppagea:
    ld (page_hl),hl
    pop hl
    ex (sp),hl
    ld a,l
    call page_setpagea
    ld hl,(page_hl)
    ret

; A = page to map at $1000, 0 = none. The window holds page_live and two
; shadow banks retain the other mapped pages.
page_setpagea:
    push bc
    push de
    push hl
    ld (page_want),a
    or a
    jr z,page_record
    call page_slot
    jr c,page_unreserved
    ld a,(hl)
    or a
    jr nz,page_reserved
page_unreserved:
    ld a,1
    ld (page_fault),a
    jr page_record
page_reserved:
    ld hl,page_want
    ld a,(page_live)
    cp (hl)
    jr z,page_record
    ld a,(page_shadow)
    cp (hl)
    jp z,page_swap_in
    ld a,(page_shadow2)
    cp (hl)
    jp z,page_swap_in2
    ld a,(page_live)
    or a
    jr z,page_claim
    ld a,(page_shadow)
    or a
    jp nz,page_claim_shadow2
    ld de,PAGE_SHADOW
    call page_stash
    ld a,(page_live)
    ld (page_shadow),a
page_claim:
    call page_poison
    ld a,(page_want)
    ld (page_live),a
    jr page_record
page_too_many:
    ld a,1
    ld (page_fault),a
page_record:
    ld a,(page_want)
    ld (page_a),a
    pop hl
    pop de
    pop bc
    ret

; ------------------------------------------------------------------ vars
    defs $0F00 - ASMPC
log_id:        defb 0
log_id_store:  defb 0
sv_a:          defb 0
sv_bc:         defw 0
sv_de:         defw 0
sv_hl:         defw 0
sv_flags:      defw 0
sv_path:       defw 0
sv_seek:       defw 0
sv_iy:         defw 0
fault_open:    defb 0
fault_opendir: defb 0
fault_read:    defb 0
fault_write:   defb 0
fault_corrupt: defb 0
fault_close:   defb 0
fault_closedir:defb 0
fault_unlink:  defb 0
fault_chmod:   defb 0
fault_rename:  defb 0
fault_short:   defb 0
log_ptr:       defw 0
log_last:      defw 0
log_res_ptr:   defw 0
result_bc:     defw 0
result_hl:     defw 0
file_count:    defb 0
heap_ptr:      defw 0
parent_slash:  defw 0
parent_path:   defs 24
readdir_fd:    defw 0
readdir_dir:   defw 0
readdir_candidate: defw 0
readdir_name:  defw 0
readdir_index: defb 0
page_a:        defb 0
page_b:        defb 0
page_live:     defb 0
page_shadow:   defb 0
page_shadow2:  defb 0
page_fault:    defb 0
page_hl:       defw 0
page_want:     defb 0
paging_mode:   defb 0
log_end_ptr:   defw 0
xfs_seen:      defb 0
phase_fault:   defb 0
file_crc:      defs FILE_MAX * 2
file_written:  defs FILE_MAX * 2
fd_table:      defs FD_COUNT * 6
page_table:    defs PAGE_COUNT

defc harness_log_ptr = log_ptr
defc harness_result_bc = result_bc
defc harness_result_hl = result_hl
defc harness_file_table = FILE_TABLE
defc harness_file_count = file_count
defc harness_heap_ptr = heap_ptr
defc harness_fault_open = fault_open
defc harness_fault_opendir = fault_opendir
defc harness_fault_read = fault_read
defc harness_fault_write = fault_write
defc harness_fault_corrupt = fault_corrupt
defc harness_fault_close = fault_close
defc harness_fault_closedir = fault_closedir
defc harness_fault_unlink = fault_unlink
defc harness_fault_chmod = fault_chmod
defc harness_fault_rename = fault_rename
defc harness_fault_short = fault_short
defc harness_page_fault = page_fault
defc harness_paging_mode = paging_mode
defc harness_phase_fault = phase_fault
defc harness_initial_iff = initial_iff
defc harness_final_iff = final_iff
defc harness_interrupt_fault = interrupt_fault
defc harness_page_live = page_live
defc harness_page_shadow = page_shadow
defc harness_page_shadow2 = page_shadow2
defc harness_page_table = page_table
defc harness_file_crc = file_crc
defc harness_file_written = file_written

; Lives above the paging journal window $0900..$0EFF and below the
; non-paging journal at $1000.
; HL = source, DE = destination. Existing dest takes the source content
; (Q13 overwrite). Missing dest is a name change. Source is unlinked.
do_rename:
    ld hl,fault_rename
    call fault_hit
    jp c,finish_err
    ld hl,(sv_hl)
    call find_file
    jp c,finish_err
    push ix
    pop hl
    ld (parent_slash),hl
    ld hl,(sv_de)
    ld (sv_path),hl
    call find_file
    jr c,do_rename_missing
    ld (ix+25),a
do_rename_missing:
    ld hl,(parent_slash)
    push hl
    pop de
    ld hl,(sv_de)
    ld b,24
do_rename_name:
    ld a,(hl)
    ld (de),a
    or a
    jr z,do_rename_pad
    inc hl
    inc de
    djnz do_rename_name
    jr do_rename_done
do_rename_pad:
    ld (de),a
    inc de
    djnz do_rename_pad
do_rename_done:
    xor a
    jp finish_ok

; Fault-only ROM returns for atomic replace: success with zero bytes, or with
; one byte more than requested. This occupies the last free bytes below the
; non-paging journal at $1000, keeping live mock code below $0900.
do_write_count_special:
    bit 7,a
    jr nz,do_write_count_zero
    ld bc,(sv_bc)
    inc bc
    jr do_write_count_finish
do_write_count_zero:
    ld bc,0
do_write_count_finish:
    xor a
    jp finish_ok

; ------------------------------------------------------------ jump table
    defs $3E81 - ASMPC
    jp stub_pushpagea             ; $3E81 PUSHPAGEA
    defs $3E84 - ASMPC
    jp stub_poppagea              ; $3E84 POPPAGEA

    defs $3E9F - ASMPC
    jp stub_reservepage           ; $3E9F RESERVEPAGE
    jp stub_freepage              ; $3EA2 FREEPAGE

    defs $3EAE - ASMPC
    jp stub_opendir               ; $3EAE OPENDIR
    jp stub_open                  ; $3EB1 OPEN
    jp stub_unlink                ; $3EB4 UNLINK
    jp stub_mkdir                 ; $3EB7 MKDIR
    jp stub_unsupported           ; $3EBA RMDIR
    jp stub_unsupported           ; $3EBD SIZE
    jp stub_unsupported           ; $3EC0 FREE
    jp stub_unsupported           ; $3EC3 STAT
    jp stub_chmod                 ; $3EC6 CHMOD
    jp stub_read                  ; $3EC9 READ
    jp stub_write                 ; $3ECC WRITE
    jp stub_lseek                 ; $3ECF LSEEK
    jp stub_vclose                ; $3ED2 VCLOSE
    jp stub_unsupported           ; $3ED5 VPOLL
    jp stub_readdir               ; $3ED8 READDIR
    jp stub_closedir              ; $3EDB CLOSEDIR
    jp stub_unsupported           ; $3EDE CHDIR
    jp stub_unsupported           ; $3EE1 GETCWD
    jp stub_rename                ; $3EE4 RENAME
    jp stub_setmountpoint         ; $3EE7 SETMOUNTPOINT

; $3EEA..$3FF8 sits between SETMOUNTPOINT and PAGEIN. Split-package tails
; occupy $3000..$3E5C, and both journals plus Page A occupy $0900..$23FF.
page_stash:
    ld hl,PAGE_WINDOW
    ld bc,PAGE_SIZE
    ldir
    ret

; A never-mapped page holds whatever the cartridge left there.
page_poison:
    ld hl,PAGE_WINDOW
    ld de,PAGE_WINDOW+1
    ld bc,PAGE_SIZE-1
    ld (hl),$FF
    ldir
    ret

page_exchange:
    ld hl,PAGE_WINDOW
    ld bc,PAGE_SIZE
page_exchange_byte:
    ld a,(de)
    push af
    ld a,(hl)
    ld (de),a
    pop af
    ld (hl),a
    inc hl
    inc de
    dec bc
    ld a,b
    or c
    jr nz,page_exchange_byte
    ret
stub_rename:
    ld (log_id_store),a
    ld a,ID_RENAME
    ld (log_id),a
    ld a,(log_id_store)
    call log_enter
    jp do_rename
stub_unsupported:
    ld (log_id_store),a
    ld a,ID_UNSUPPORTED
    ld (log_id),a
    ld a,(log_id_store)
    call log_enter
    jp do_unsupported

page_swap_in:
    ld hl,page_shadow
    ld de,PAGE_SHADOW
    jr page_swap_common
page_swap_in2:
    ld hl,page_shadow2
    ld de,PAGE_SHADOW2
page_swap_common:
    push hl
    call page_exchange
    pop hl
    ld a,(page_live)
    ld (hl),a
    ld a,(page_want)
    ld (page_live),a
    jp page_record
page_claim_shadow2:
    ld a,(page_shadow2)
    or a
    jp nz,page_too_many
    ld de,PAGE_SHADOW2
    call page_stash
    ld a,(page_live)
    ld (page_shadow2),a
    jp page_claim

    defs $3FF9 - ASMPC
    ret                           ; $3FF9 PAGEIN
    jp rom_hlcall                 ; $3FFA HLCALL
    defs $3FFD - ASMPC
    jp rom_ixcall                 ; $3FFD IXCALL
