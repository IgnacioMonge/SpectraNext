; Local-only transaction phase, SRAM staging and exact VFS I/O helpers.

; A=0 equal, A=1 missing/older, A=2 newer, carry set = indeterminate/error.
local_version_current:
    ld hl,(marker_entry)
    ld de,16
    add hl,de
    ld de,name_buffer
    ld bc,16
    ldir
    ld hl,name_buffer
    call open_source_readonly
    jr nc,version_opened
    cp XFS_ENOENT
    jr z,version_update
    scf
    ret
version_opened:
    ld hl,7
    ld (remaining),hl
    ld hl,version_scratch
    ld (io_ptr),hl
    call read_exact
    jr c,version_read_failed
    call close_source_checked
    ret c
    ld hl,(version_scratch)
    ld de,$5053               ; "SP"
    or a
    sbc hl,de
    jr nz,version_invalid
    ld hl,(version_scratch+2)
    ld de,$5658               ; "XV"
    or a
    sbc hl,de
    jr nz,version_invalid
    ld hl,version_scratch+4
    ld de,package_version
    call version_ge
    jr c,version_newer_result
    jr nz,version_update
    xor a
    ret
version_newer_result:
    ld a,2
    or a
    ret
version_read_failed:
    push af
    call close_source_checked
    pop af
    scf
    ret
version_invalid:
    ld a,$FE
    scf
    ret
version_update:
    ld a,1
    or a
    ret

; A matching SPXV marker is only the final transaction receipt. Confirm every
; immutable entry before accepting UP TO DATE, so a missing, truncated or
; corrupted payload repairs itself instead of launching a broken product.
; Z = every file current; NZ = at least one needs installing.
local_files_current:
    ld hl,TABLE_BUFFER+SPXI_HEADER_SIZE
    ld (entry_ptr),hl
    ld a,(entry_count)
    dec a                       ; the final SPXV marker was checked above
    ld (entries_left),a
    ret z
local_files_current_loop:
    call load_entry
    ld hl,name_buffer
    call verify_path
    ret nz
    ld hl,(entry_ptr)
    ld de,SPXI_ENTRY_SIZE
    add hl,de
    ld (entry_ptr),hl
    ld hl,entries_left
    dec (hl)
    jr nz,local_files_current_loop
    ret

; Copy the record at entry_ptr into name_buffer, entry_raw, expected_crc and
; blocks_left. Preserves nothing.
load_entry:
    ld hl,(entry_ptr)
    ld de,16
    add hl,de
    ld de,name_buffer
    ld bc,16
    ldir
    ld ix,(entry_ptr)
    ld l,(ix+4)
    ld h,(ix+5)
    ld (entry_raw),hl
    ld a,(ix+6)
    ld (entry_raw+2),a
    ld a,(ix+7)
    ld (blocks_left),a
    ld l,(ix+8)
    ld h,(ix+9)
    ld (expected_crc),hl
    ret

; HL = local path. Z/NC when it holds exactly entry_raw bytes whose CRC is
; expected_crc; otherwise A=1 with NZ and carry.
verify_path:
    call open_source_readonly
    jp c,local_file_mismatch
    ld hl,(entry_raw)
    ld (remaining),hl
    ld a,(entry_raw+2)
    ld (remaining+2),a
    ld hl,$FFFF
    ld (verify_crc),hl
verify_loop:
    ld a,(remaining+2)
    or a
    jr nz,verify_full
    ld hl,(remaining)
    ld a,h
    or l
    jr z,verify_read_done
    ld a,h
    cp IO_CHUNK/256
    jr c,verify_request
verify_full:
    ld hl,IO_CHUNK
verify_request:
    ld b,h
    ld c,l
    ld (requested),bc
    ld a,(source_fd)
    ld de,OUT_BASE
    ld hl,READ
    call HLCALL
    jr c,local_file_close_mismatch
    ld a,b
    or c
    jr z,local_file_close_mismatch
    ld hl,(requested)
    or a
    sbc hl,bc
    jr c,local_file_close_mismatch
    push bc
    ld hl,OUT_BASE
    ld de,(verify_crc)
    call crc16_ccitt_continue
    ld (verify_crc),de
    pop bc
    ld hl,(remaining)
    or a
    sbc hl,bc
    ld (remaining),hl
    ld a,(remaining+2)
    sbc a,0
    ld (remaining+2),a
    jr verify_loop
verify_read_done:
    ; Exact length via LSEEK_END (DEHL). An extra READ at EOF is carry on
    ; hardware (Q11/Q13); do not use it to probe a stale suffix.
    ld a,(source_fd)
    ld bc,SEEK_END
    ld de,0
    ld hl,0
    ld ix,LSEEK
    call IXCALL
    jr c,local_file_close_mismatch
    ld a,d
    or a
    jr nz,local_file_close_mismatch
    ld a,(entry_raw+2)
    cp e
    jr nz,local_file_close_mismatch
    ld de,(entry_raw)
    or a
    sbc hl,de
    jr nz,local_file_close_mismatch
    call close_source_checked
    jr c,local_file_mismatch
    ld hl,(verify_crc)
    ld de,(expected_crc)
    or a
    sbc hl,de
    ret z
    jr local_file_mismatch
local_file_close_mismatch:
    call close_source_checked
local_file_mismatch:
    ld a,1
    or a
    scf
    ret

; Z = equal, carry = newer, NZ without carry = older/missing.
version_ge:
    ld b,3
version_ge_loop:
    ld a,(de)
    ld c,a
    ld a,(hl)
    cp c
    jr c,version_less
    jr nz,version_newer
    inc hl
    inc de
    djnz version_ge_loop
    xor a
    ret
version_newer:
    scf
    ret
version_less:
    ld a,1
    or a
    ret

select_local_slot:
    xor a
select_slot:
    ld hl,SETMOUNTPOINT
    jp HLCALL

; Open one local source path. HL is saved while selecting the local slot,
; because SETMOUNTPOINT consumes it; all ROM failure bytes/flags pass through.
open_source_readonly:
    push hl
    xor a
    ld (source_open),a
    call select_local_slot
    jr c,open_source_select_failed
    pop hl
open_selected_readonly:
    ld de,O_RDONLY
    ld bc,0
    ld ix,OPEN
    call IXCALL
    ret c
    ld (source_fd),a
    ld a,1
    ld (source_open),a
    or a
    ret
open_source_select_failed:
    pop hl
    ret

; Install every entry in table order from the staged blocks. Each file is
; expanded block by block into SPXI.TMP, committed, verified and renamed over
; its final name; the SPXV marker is last, so an interrupted run repairs.
install_entries:
    ld hl,(header_size)
    call sram_seek
    ld hl,TABLE_BUFFER+SPXI_HEADER_SIZE
    ld (entry_ptr),hl
    xor a
    ld (entry_index),a
    ld a,(entry_count)
    ld (entries_left),a
install_entry_loop:
    call install_entry
    ret c
    ld hl,entry_index
    inc (hl)
    call progress_entry
    ld hl,(entry_ptr)
    ld de,SPXI_ENTRY_SIZE
    add hl,de
    ld (entry_ptr),hl
    ld hl,entries_left
    dec (hl)
    jr nz,install_entry_loop
    or a
    ret

install_entry:
    call load_entry
    call open_replace
    ret c
    ld hl,$FFFF
    ld (entry_crc),hl
install_block:
    call read_block_header
    jp c,target_fail
    ld hl,0
    ld de,(block_packed)
    or a
    sbc hl,de
    ld (packed_source),hl
    ld bc,(block_packed)
    call sram_read              ; packed bytes end at $FFFF
    jp c,target_fail
    ld hl,(packed_source)
    ld de,OUT_BASE
    call dzx0_standard
    ld hl,OUT_BASE
    ld bc,(block_raw)
    add hl,bc
    or a
    sbc hl,de                   ; the stream must expand to exactly block_raw
    jr nz,install_bad
    ld hl,OUT_BASE
    ld bc,(block_raw)
    ld de,(entry_crc)
    call crc16_ccitt_continue
    ld (entry_crc),de
    ld hl,(block_raw)
    ld (remaining),hl
    ld hl,OUT_BASE
    ld (io_ptr),hl
    call write_exact
    jr c,target_fail
    ld hl,blocks_left
    dec (hl)
    jr nz,install_block
    ld hl,(entry_crc)
    ld de,(expected_crc)
    or a
    sbc hl,de
    jr nz,install_bad
    call close_dest_checked
    ret c
    ld a,(replace_skip_commit)
    or a
    jr nz,replace_verified
    ld hl,INSTALL_REPLACE_PATH
    ld de,XFS_COMMIT
    ld ix,CHMOD
    call IXCALL
    ret c
replace_verified:
    ld hl,INSTALL_REPLACE_PATH
    call verify_path
    ret c
    ld hl,INSTALL_REPLACE_PATH
    ld de,name_buffer
    ld ix,RENAME
    call IXCALL
    ret c
    ; XFS is overlayed. RENAME publishes the name, but what it publishes is
    ; the RAM temporary, so without this the install survives a reset and dies
    ; on a power cut. Commit the published name.
    ;
    ; Accepted firmware fails this CHMOD when RENAME replaced a flash-backed
    ; name and the published entry is already durable. A failed CHMOD leaves
    ; the caller's page A in A, not errno (1.4), so no byte can tell that case
    ; from an unrelated failure: any carry is accepted. The bytes were verified
    ; before RENAME.
    ld hl,name_buffer
    ld de,XFS_COMMIT
    ld ix,CHMOD
    call IXCALL
    or a
    ret
install_bad:
    ld a,$FE
target_fail:
    push af
    call close_dest_checked
    pop af
    scf
    ret

; SPXI.TMP missing (OPEN ENOENT) or a RAM-layer leftover that UNLINKs: create
; it and commit it once. A failed UNLINK leaves the caller's page A in A, not
; errno (1.4), so only its carry counts: the leftover is committed, so truncate
; it and skip the second commit. OPEN failures are real errno.
open_replace:
    call select_local_slot
    ret c
    ld hl,INSTALL_REPLACE_PATH
    call open_selected_readonly
    jr nc,replace_leftover
    cp XFS_ENOENT
    scf
    ret nz
    xor a
    jr replace_create
replace_leftover:
    call close_source_checked
    ret c
    ld hl,INSTALL_REPLACE_PATH
    ld ix,UNLINK
    call IXCALL
    sbc a,a                     ; $FF: committed leftover
replace_create:
    ld (replace_skip_commit),a
    ld de,O_WRONLY_CREATE_TRUNC
    ld bc,CREATE_MODE
    or a
    jr z,replace_open
    ld de,O_WRONLY_TRUNC        ; 1.4 creates with O_TRUNC alone too
    ld bc,0
replace_open:
    ld a,1
    ld (replace_touched),a
    ld hl,INSTALL_REPLACE_PATH
    ld ix,OPEN
    call IXCALL
    ret c
    ld (dest_fd),a
    ld a,1
    ld (dest_open),a
    or a
    ret

read_exact:
read_loop:
    ld hl,(remaining)
    ld a,h
    or l
    ret z
    call choose_request
    ld (requested),bc
    ld a,(source_fd)
    ld de,(io_ptr)
    ld hl,READ
    call HLCALL
    ret c
    call io_update
    ret c
    jr read_loop

write_exact:
write_loop:
    ld hl,(remaining)
    ld a,h
    or l
    ret z
    call choose_request
    ld (requested),bc
    ld hl,(io_ptr)
    ld a,(dest_fd)
    ld ix,WRITE
    call IXCALL
    ret c
    call io_update
    ret c
    jr write_loop

io_update:
    ld a,b
    or c
    jr z,io_error
    ld hl,(requested)
    or a
    sbc hl,bc
    jr c,io_error
    ld hl,(remaining)
    or a
    sbc hl,bc
    jr c,io_error
    ld (remaining),hl
    ld hl,(io_ptr)
    add hl,bc
    ld (io_ptr),hl
    or a
    ret
io_error:
    ld a,$FE
    scf
    ret
choose_request:
    ld bc,IO_CHUNK
    ld a,h
    cp IO_CHUNK/256
    ret nc
    ld b,h
    ld c,l
    ret

; Acquire the SRAM pages this package needs from the ROM allocator. Developer
; page numbers are a shared cartridge resource, so they are never hardcoded.
; The pages are independent and need not be contiguous.
sram_reserve:
    xor a
    ld (sram_reserved),a
    ld b,SRAM_PAGES
    ld hl,sram_pages
sram_reserve_next:
    push bc
    push hl
    ld a,SRAM_OWNER_TAG
    ld hl,RESERVEPAGE
    call HLCALL
    pop hl
    pop bc
    jr c,sram_reserve_failed
    ld (hl),a
    inc hl
    ld a,(sram_reserved)
    inc a
    ld (sram_reserved),a
    djnz sram_reserve_next
    or a
    ret
sram_reserve_failed:
    ; The ROM defines only carry here; A holds whatever tag it scanned last.
    call sram_release
    ld a,$FD                    ; too few free cartridge SRAM pages
    scf
    ret

sram_release:
    ld a,(sram_reserved)
    or a
    ret z
    ld b,a
    ld hl,sram_pages
sram_release_next:
    push bc
    push hl
    ld a,(hl)
    ld hl,FREEPAGE
    call HLCALL
    pop hl
    pop bc
    inc hl
    djnz sram_release_next
    xor a
    ld (sram_reserved),a
    ret

; sram_pos is the 24-bit package offset of the next staged byte.
; HL = new offset below 64K.
sram_seek:
    ld (sram_pos),hl
    xor a
    ld (sram_pos+2),a
    ret

; BC = byte count. Carry with A=$FE when sram_pos + BC passes the package end.
sram_check:
    push bc
    ld hl,(sram_pos)
    add hl,bc
    ld a,(sram_pos+2)
    adc a,0
    ld c,a
    ex de,hl                    ; C:DE = end offset
    ld hl,INSTALL_PACKAGE_SIZE & $FFFF
    or a
    sbc hl,de
    ld a,INSTALL_PACKAGE_SIZE >> 16
    sbc a,c
    pop bc
    ret nc
    ld a,$FE
    ret

; BC = byte count. Advance sram_pos without copying.
sram_skip:
    call sram_check
    ret c
    ld hl,(sram_pos)
    add hl,bc
    ld (sram_pos),hl
    ret nc
    ld hl,sram_pos+2
    inc (hl)
    or a
    ret

; BC = count: fold the staged bytes into package_crc where they lie.
sram_crc:
    ld a,2
    jr sram_transfer
; HL = Spectrum RAM destination, BC = count: copy from the staged package.
sram_read:
    ld a,1
    jr sram_transfer
; HL = Spectrum RAM source, BC = count: append to the staged package.
sram_write:
    xor a
sram_transfer:
    ld (sram_dir),a
    ld (sram_ram),hl
    call sram_check
    ret c
sram_transfer_loop:
    ld a,b
    or c
    ret z
    push bc
    ; Page = sram_pos >> 12, looked up in the reserved-page table.
    ld hl,(sram_pos+1)
    srl h
    rr l
    srl h
    rr l
    srl h
    rr l
    srl h
    rr l
    ld h,0
    ld de,sram_pages
    add hl,de
    ld a,(hl)
    ld (sram_current),a
    ; Offset inside the page, and the span that stays within it.
    ld a,(sram_pos+1)
    and $0F
    ld d,a
    ld a,(sram_pos)
    ld e,a
    ld hl,SRAM_PAGE_SIZE
    or a
    sbc hl,de                   ; HL = room left in this page
    pop bc
    push bc
    push hl
    or a
    sbc hl,bc
    pop hl
    jr c,sram_span_ready        ; room < count: copy the room
    ld h,b
    ld l,c                      ; otherwise copy everything left
sram_span_ready:
    ld b,h
    ld c,l
    ld hl,SRAM_WINDOW
    add hl,de
    ex de,hl                    ; DE = window address
    ld hl,(sram_ram)
    ld a,(sram_dir)
    or a
    jr z,sram_copy_ready        ; write: RAM -> window
    ex de,hl                    ; read or CRC: HL = window
sram_copy_ready:
    push bc
    call sram_copy
    pop bc
    ld hl,(sram_ram)
    add hl,bc
    ld (sram_ram),hl
    ld hl,(sram_pos)
    add hl,bc
    ld (sram_pos),hl
    jr nc,sram_pos_ready
    ld hl,sram_pos+2
    inc (hl)
sram_pos_ready:
    pop hl
    or a
    sbc hl,bc
    ld b,h
    ld c,l
    jr sram_transfer_loop

; Copy BC bytes HL -> DE with sram_current mapped into Page A, or for a CRC
; pass fold them into package_crc (CRC_TABLE is Spectrum RAM).
; PUSHPAGEA and POPPAGEA are one matched pair inside a single frame: the ROM
; keeps the displaced Page A on the Z80 stack between them, so neither may be
; reached by a jump and nothing else may be pushed or popped across the pair.
; Interrupts stay off while the cartridge is paged in: IM1 would vector into
; cartridge flash instead of the Spectrum ROM.
sram_copy:
    ld a,i
    jp pe,sram_copy_iff_ok
    ld a,i
sram_copy_iff_ok:
    di
    push af
    push iy
    push ix
    call PAGEIN
    ld a,(sram_current)
    call PUSHPAGEA
    ld a,(sram_dir)
    cp 2
    jr z,sram_copy_crc
    ldir
    jr sram_copy_done
sram_copy_crc:
    ld de,(package_crc)
    call crc16_ccitt_continue
    ld (package_crc),de
sram_copy_done:
    call POPPAGEA
    call PAGEOUT
    pop ix
    pop iy
    pop af
    ret po
    ei
    ret

close_dest_checked:
    ld a,(dest_open)
    or a
    ret z
    xor a
    ld (dest_open),a
    ld a,(dest_fd)
    ld hl,VCLOSE
    jp HLCALL
close_source_checked:
    ld a,(source_open)
    or a
    ret z
    xor a
    ld (source_open),a
    ld a,(source_fd)
    ld hl,VCLOSE
    jp HLCALL
cleanup_handles:
    call close_dest_checked
    jp close_source_checked
cleanup_replace:
    ld a,(replace_touched)
    or a
    ret z
    xor a
    ld (replace_touched),a
    call select_local_slot
    ld hl,INSTALL_REPLACE_PATH
    ld ix,UNLINK
    jp IXCALL
