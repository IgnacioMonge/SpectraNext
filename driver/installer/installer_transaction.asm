; Local-only transaction phase and exact VFS I/O helpers.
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
local_files_current:
    ld hl,COPY_BUFFER+12
    ld (entry_ptr),hl
    ld a,(entry_count)
    dec a                       ; the final SPXV marker was checked above
    ld (entries_left),a
    jr z,local_files_current_done
local_files_current_loop:
    ld ix,(entry_ptr)
    ld l,(ix+4)
    ld h,(ix+5)
    ld (entry_raw),hl
    ld l,(ix+10)
    ld h,(ix+11)
    ld (expected_crc),hl
    push ix
    pop hl
    ld de,16
    add hl,de
    ld de,name_buffer
    ld bc,16
    ldir
    call local_file_current
    ret nz
    ld hl,(entry_ptr)
    ld de,32
    add hl,de
    ld (entry_ptr),hl
    ld a,(entries_left)
    dec a
    ld (entries_left),a
    jr nz,local_files_current_loop
local_files_current_done:
    xor a
    ret

local_file_current:
    ld hl,name_buffer
verify_path:
    call open_source_readonly
    jp c,local_file_mismatch
    ld hl,(entry_raw)
    ld (remaining),hl
    ld hl,$FFFF
    ld (expected_offset),hl
local_file_read_loop:
    ld hl,(remaining)
    ld a,h
    or l
    jr z,local_file_read_done
    ld bc,256
    ld a,h
    or a
    jr nz,local_file_read
    ld c,l
    ld b,a
local_file_read:
    ld a,(source_fd)
    ld de,VERIFY_BUFFER
    ld hl,READ
    call HLCALL
    jr c,local_file_close_mismatch
    ld a,b
    or c
    jr z,local_file_close_mismatch
    push bc
    ld hl,VERIFY_BUFFER
    ld de,(expected_offset)
    call crc16_ccitt_continue
    ld (expected_offset),de
    pop bc
    ld hl,(remaining)
    or a
    sbc hl,bc
    jr c,local_file_close_mismatch
    ld (remaining),hl
    jr local_file_read_loop
local_file_read_done:
    ; Exact length via LSEEK_END. An extra READ at EOF is carry on hardware
    ; (Q11/Q13); do not use it to probe a stale suffix.
    ld a,(source_fd)
    ld bc,SEEK_END
    ld de,0
    ld hl,0
    ld ix,LSEEK
    call IXCALL
    jr c,local_file_close_mismatch
    ld a,d
    or e
    jr nz,local_file_close_mismatch
    ld de,(entry_raw)
    or a
    sbc hl,de
    jr nz,local_file_close_mismatch
    call close_source_checked
    jr c,local_file_mismatch
    ld hl,(expected_offset)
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
    ld a,(de)
    ld c,a
    ld a,(hl)
    cp c
    jr c,version_less
    jr nz,version_newer
    inc hl
    inc de
    ld a,(de)
    ld c,a
    ld a,(hl)
    cp c
    jr c,version_less
    jr nz,version_newer
    inc hl
    inc de
    ld a,(de)
    ld c,a
    ld a,(hl)
    cp c
    jr c,version_less
    jr nz,version_newer
version_current:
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
    ld de,O_RDONLY
    ld bc,0
    ld ix,OPEN
    call IXCALL
    jr c,open_source_done
    ld (source_fd),a
    ld a,1
    ld (source_open),a
open_source_done:
    ret
open_source_select_failed:
    pop hl
    ret

cache_package:
    xor a
    ld (dest_open),a
    call select_local_slot
    ret c
    ld hl,INSTALL_TEMP_PATH
    call open_write_target
    ret c
    ld a,1
    ld (temp_touched),a
    ld hl,INSTALL_PACKAGE_SIZE
    ld (remaining),hl
    ld hl,COPY_BUFFER
    ld (io_ptr),hl
IF INSTALL_PACKAGE_SIZE > COPY_PRIMARY_SIZE
    ld hl,COPY_PRIMARY_SIZE
    ld (remaining),hl
    call write_exact
    ret c
    ld hl,INSTALL_PACKAGE_SIZE-COPY_PRIMARY_SIZE
    ld (remaining),hl
    call write_sram_tail
    ret c
ENDIF
IF INSTALL_PACKAGE_SIZE <= COPY_PRIMARY_SIZE
    call write_exact
ENDIF
    ret c
    jp close_dest_checked

install_entries:
    xor a
    ld (entry_index),a
    ld a,(entry_count)
    ld (entries_left),a
install_entry_loop:
    call load_entry_metadata
    ret c
    call install_current
    ret c
    call progress_entry
    ld a,(entries_left)
    dec a
    ld (entries_left),a
    jr nz,install_entry_loop
    or a
    ret

load_entry_metadata:
    ld hl,INSTALL_TEMP_PATH
    call open_source_readonly
    ret c
    ld a,(entry_index)
    ld l,a
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    add hl,hl
    add hl,hl
    ld de,12
    add hl,de
    ld a,(source_fd)
    ld bc,SEEK_SET
    ld de,0
    ld ix,LSEEK
    call IXCALL
    jp c,metadata_fail
    ld hl,32
    ld (remaining),hl
    ld hl,entry_scratch
    ld (io_ptr),hl
    call read_exact
    jp c,metadata_fail
    call close_source_checked
    ret c
    ld hl,entry_scratch+16
    ld de,name_buffer
    ld bc,16
    ldir
    ld hl,entry_scratch+4
    ld e,(hl)
    inc hl
    ld d,(hl)
    ld (entry_raw),de
    inc hl
    ld e,(hl)
    inc hl
    ld d,(hl)
    ld (entry_packed),de
    inc hl
    ld e,(hl)
    inc hl
    ld d,(hl)
    ld (entry_offset),de
    inc hl
    ld e,(hl)
    inc hl
    ld d,(hl)
    ld (expected_crc),de
    ld hl,entry_scratch+12
    ld e,(hl)
    inc hl
    ld d,(hl)
    ld (entry_delta),de
    ld hl,(entry_raw)
    ld a,h
    or l
    jr z,metadata_invalid
    ld hl,(entry_packed)
    ld a,h
    or l
    jr z,metadata_invalid
    ld hl,(entry_offset)
    ld de,(entry_packed)
    add hl,de
    jr c,metadata_invalid
    ld de,INSTALL_PACKAGE_SIZE
    or a
    sbc hl,de
    jr c,metadata_payload_ok
    jr z,metadata_payload_ok
    jr metadata_invalid
metadata_payload_ok:
    ; Revalidate the in-place ZX0 destination bound after re-reading the
    ; cached table. COPY_BUFFER + raw_size - 1 + delta must not wrap.
    ld hl,(entry_raw)
    dec hl
    ld de,COPY_BUFFER
    add hl,de
    jr c,metadata_invalid
    ld de,(entry_delta)
    add hl,de
    jr c,metadata_invalid
    ld a,(entry_index)
    inc a
    ld (entry_index),a
    or a
    ret
metadata_invalid:
    ld a,$FE
    scf
    ret
metadata_fail:
    push af
    call close_source_checked
    pop af
    scf
    ret

install_current:
    call load_segment
    ret c
    ld hl,(packed_source)
    ld de,COPY_BUFFER
    call dzx0_standard
    ld hl,COPY_BUFFER
    ld bc,(entry_raw)
    call crc16_ccitt
    ld hl,(expected_crc)
    or a
    sbc hl,de
    jr nz,install_bad
    jp store_target
install_bad:
    ld a,$FE
    scf
    ret

load_segment:
    ld hl,INSTALL_TEMP_PATH
    call open_source_readonly
    ret c
    ld a,(source_fd)
    ld bc,SEEK_SET
    ld hl,(entry_offset)
    ld de,0
    ld ix,LSEEK
    call IXCALL
    jr c,segment_fail
    ld hl,0
    ld de,(entry_packed)
    or a
    sbc hl,de
    ld (packed_source),hl
    ld (io_ptr),hl
    ld hl,(entry_packed)
    ld (remaining),hl
    call read_exact
    jr c,segment_fail
    jp close_source_checked
segment_fail:
    jp metadata_fail

store_target:
    call select_local_slot
    ret c
    ; Leftover SPXI.TMP: NC/ENOENT create+CHMOD; EIO truncates without a second commit.
    ld hl,INSTALL_REPLACE_PATH
    ld ix,UNLINK
    call IXCALL
    ld de,O_WRONLY_CREATE_TRUNC
    ld bc,CREATE_MODE
    jr nc,replace_open
    cp XFS_ENOENT
    jr z,replace_open
    cp XFS_EIO
    jr z,replace_flash
    scf
    ret
replace_flash:
    dec d                       ; $0302 -> $0202
    ld bc,0
replace_open:
    ld a,d                      ; $03 = RAM-new CHMOD, $02 = leftover flash
    ld (replace_touched),a
    ld hl,INSTALL_REPLACE_PATH
    ld ix,OPEN
    call IXCALL
    ret c
    ld (dest_fd),a
    ld a,1
    ld (dest_open),a
    ld hl,(entry_raw)
    ld (remaining),hl
    ld hl,COPY_BUFFER
    ld (io_ptr),hl
    call write_exact
    jr c,target_fail
    call close_dest_checked
    ret c
    ld a,(replace_touched)
    rrca
    jr nc,replace_verified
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
    ; Accepted firmware returns EIO here when RENAME replaced a flash-backed
    ; name and the published entry is already durable. That byte is ambiguous
    ; with an unrelated I/O failure; hardware binds this firmware-specific
    ; assumption. Any other byte fails the transaction.
    ld hl,name_buffer
    ld de,XFS_COMMIT
    ld ix,CHMOD
    call IXCALL
    ret nc
    cp XFS_EIO                  ; accepted firmware: already flash-backed
    jr z,publish_already_durable
    scf
    ret
publish_already_durable:
    or a
    ret
target_fail:
    push af
    call close_dest_checked
    pop af
    scf
    ret

open_write_target:
    ld de,O_WRONLY_TRUNC
    ld bc,0
    ld ix,OPEN
    call IXCALL
    jr nc,write_target_ok
    ld hl,INSTALL_TEMP_PATH
    ld de,O_WRONLY_CREATE_TRUNC
    ld bc,CREATE_MODE
    ld ix,OPEN
    call IXCALL
    ret c
write_target_ok:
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
    ld bc,COPY_CHUNK
    ld a,h
    cp COPY_CHUNK/256
    ret nc
    ld b,h
    ld c,l
    ret

IF INSTALL_PACKAGE_SIZE > COPY_PRIMARY_SIZE
; Acquire the SRAM pages this package needs from the ROM allocator. Developer
; page numbers are a shared cartridge resource, so they are never hardcoded.
; RESERVEPAGE consumes A: the ROM stores it in its allocation table as the
; owner of the slot it returns, and a zero byte in that table means "free", so
; a zero tag yields an unreserved page and the next call repeats it. The pages
; are independent and need not be contiguous.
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
    ; Keep the ROM's own failure byte for the on-screen report.
    push af
    call sram_release
    pop af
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

; Read the remote tail through COPY_BUFFER, checksum it and retain it after
; the displaced prefix in short-lived ROM-reserved SRAM pages.
read_sram_tail:
read_sram_tail_loop:
    ld hl,(remaining)
    ld a,h
    or l
    ret z
    call choose_sram_request
    ld (requested),bc
    ld a,(source_fd)
    ld de,COPY_BUFFER
    ld hl,READ
    call HLCALL
    ret c
    ld a,b
    or c
    jp z,io_error
    ld hl,(requested)
    or a
    sbc hl,bc
    jp c,io_error
    ld hl,(remaining)
    or a
    sbc hl,bc
    jp c,io_error
    ld (remaining),hl
    push bc
    ld hl,COPY_BUFFER
    ld de,(expected_crc)
    call crc16_ccitt_continue
    ld (expected_crc),de
    pop bc
    call sram_store
    jr read_sram_tail_loop

; The primary span has already been written, so COPY_BUFFER can now bounce
; the retained SRAM tail to XFS without touching the loading screen.
write_sram_tail:
write_sram_tail_loop:
    ld hl,(remaining)
    ld a,h
    or l
    ret z
    call choose_sram_request
    ld (requested),bc
    call sram_load
    ld hl,COPY_BUFFER
    ld a,(dest_fd)
    ld ix,WRITE
    call IXCALL
    ret c
    ld a,b
    or c
    jp z,io_error
    ld hl,(requested)
    or a
    sbc hl,bc
    jp c,io_error
    call sram_advance
    ld hl,(remaining)
    or a
    sbc hl,bc
    jp c,io_error
    ld (remaining),hl
    jr write_sram_tail_loop

choose_sram_request:
    call choose_request
    ld hl,SRAM_WINDOW_END
    ld de,(sram_ptr)
    or a
    sbc hl,de
    ld a,b
    cp h
    ret c
    jr nz,choose_sram_page_limit
    ld a,c
    cp l
    ret c
    ret z
choose_sram_page_limit:
    ld b,h
    ld c,l
    ret

sram_reset:
    xor a
    ld (sram_page_index),a
    ld hl,SRAM_WINDOW
    ld (sram_ptr),hl
    ret

; Latch the reserved page the cursor currently addresses. Runs before the
; copy registers are loaded because it needs HL and DE itself.
sram_select:
    ld a,(sram_page_index)
    ld l,a
    ld h,0
    ld de,sram_pages
    add hl,de
    ld a,(hl)
    ld (sram_current),a
    ret

; BC bytes, COPY_BUFFER -> current SRAM cursor; advances the cursor.
sram_store:
    ld (requested),bc
    call sram_select
    ld hl,COPY_BUFFER
    ld de,(sram_ptr)
    ld bc,(requested)
    call sram_copy
    ld bc,(requested)
    jp sram_advance

; BC bytes, current SRAM cursor -> COPY_BUFFER; does not advance the cursor.
sram_load:
    ld (requested),bc
    call sram_select
    ld hl,(sram_ptr)
    ld de,COPY_BUFFER
    ld bc,(requested)
    call sram_copy
    ld bc,(requested)
    ret

; Copy BC bytes HL -> DE with the latched page mapped into Page A.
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
    call PAGEIN
    ld a,(sram_current)
    call PUSHPAGEA
    ldir
    call POPPAGEA
    call PAGEOUT
    pop af
    ret po
    ei
    ret

sram_advance:
    ld hl,(sram_ptr)
    add hl,bc
    ld a,h
    cp SRAM_WINDOW_END/256
    jr c,sram_advance_store
    ld hl,sram_page_index
    inc (hl)
    ld hl,SRAM_WINDOW
sram_advance_store:
    ld (sram_ptr),hl
    or a
    ret
ENDIF

remove_temp_checked:
    call select_local_slot
    ret c
    ld hl,INSTALL_TEMP_PATH
    ld ix,UNLINK
    call IXCALL
    ret c
    xor a
    ld (temp_touched),a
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
    ld hl,replace_touched
    ld de,INSTALL_REPLACE_PATH
    jr cleanup_touched_path
cleanup_temp:
    ld hl,temp_touched
    ld de,INSTALL_TEMP_PATH
cleanup_touched_path:
    ld a,(hl)
    or a
    ret z
    ld (hl),0
    push de
    call select_local_slot
    pop hl
    ld ix,UNLINK
    jp IXCALL
