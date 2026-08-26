; Local-only transaction phase and exact VFS I/O helpers.
local_version_current:
    ld hl,(marker_entry)
    ld de,16
    add hl,de
    ld de,name_buffer
    ld b,16
copy_marker_name:
    ld a,(hl)
    ld (de),a
    inc hl
    inc de
    djnz copy_marker_name
    xor a
    ld (source_open),a
    call select_local_slot
    jr c,version_missing
    ld hl,name_buffer
    ld de,O_RDONLY
    ld bc,0
    ld ix,OPEN
    call IXCALL
    jr c,version_missing
    ld (source_fd),a
    ld a,1
    ld (source_open),a
    ld hl,7
    ld (remaining),hl
    ld hl,version_scratch
    ld (io_ptr),hl
    call read_exact
    jr c,version_close_missing
    call close_source_checked
    jr c,version_missing
    ld hl,(version_scratch)
    ld de,$5053               ; "SP"
    or a
    sbc hl,de
    jr nz,version_missing
    ld hl,(version_scratch+2)
    ld de,$5658               ; "XV"
    or a
    sbc hl,de
    jr nz,version_missing
    ld hl,version_scratch+4
    ld de,package_version
    call version_ge
    ret
version_close_missing:
    push af
    call close_source_checked
    pop af
    scf
    ret
version_missing:
    ld a,1
    or a
    ret
version_ge:
    ld a,(de)
    ld c,a
    ld a,(hl)
    cp c
    jr c,version_less
    jr nz,version_current
    inc hl
    inc de
    ld a,(de)
    ld c,a
    ld a,(hl)
    cp c
    jr c,version_less
    jr nz,version_current
    inc hl
    inc de
    ld a,(de)
    ld c,a
    ld a,(hl)
    cp c
    jr c,version_less
version_current:
    xor a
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
    call progress_step
    ld a,(entries_left)
    dec a
    ld (entries_left),a
    jr nz,install_entry_loop
    or a
    ret

load_entry_metadata:
    xor a
    ld (source_open),a
    call select_local_slot
    ret c
    ld hl,INSTALL_TEMP_PATH
    ld de,O_RDONLY
    ld bc,0
    ld ix,OPEN
    call IXCALL
    ret c
    ld (source_fd),a
    ld a,1
    ld (source_open),a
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
    ld c,SEEK_SET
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
    ld b,16
copy_name:
    ld a,(hl)
    ld (de),a
    inc hl
    inc de
    djnz copy_name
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
    ld hl,name_buffer
    ld (current_path),hl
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
    xor a
    ld (source_open),a
    call select_local_slot
    ret c
    ld hl,INSTALL_TEMP_PATH
    ld de,O_RDONLY
    ld bc,0
    ld ix,OPEN
    call IXCALL
    ret c
    ld (source_fd),a
    ld a,1
    ld (source_open),a
    ld a,(source_fd)
    ld c,SEEK_SET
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
    push af
    call close_source_checked
    pop af
    scf
    ret

store_target:
    xor a
    ld (dest_open),a
    call select_local_slot
    ret c
    ld hl,(current_path)
    ld de,O_WRONLY_TRUNC
    ld bc,0
    ld ix,OPEN
    call IXCALL
    jr nc,target_open
    ld hl,(current_path)
    ld de,O_WRONLY_CREATE_TRUNC
    ld bc,CREATE_MODE
    ld ix,OPEN
    call IXCALL
    ret c
    ; A is the new descriptor: record the create without spending it.
    push af
    ld a,1
    ld (new_file),a
    pop af
target_open:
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
    ld a,(new_file)
    or a
    ret z
    ld hl,(current_path)
    ld de,XFS_COMMIT
    ld ix,CHMOD
    call IXCALL
    ret c
    xor a
    ld (new_file),a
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
    jr write_loop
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
; Read the remote tail through COPY_BUFFER, checksum it and retain it after
; the displaced prefix in two short-lived developer SRAM pages.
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
    ld a,SRAM_FIRST_PAGE
    ld (entry_index),a
    ld hl,SRAM_WINDOW
    ld (sram_ptr),hl
    ret

; BC bytes, COPY_BUFFER -> current SRAM cursor; advances the cursor.
sram_store:
    ld (requested),bc
    call sram_map
    ld hl,COPY_BUFFER
    ld de,(sram_ptr)
    ld bc,(requested)
    ldir
    call sram_unmap
    ld bc,(requested)
    jp sram_advance

; BC bytes, current SRAM cursor -> COPY_BUFFER; does not advance the cursor.
sram_load:
    ld (requested),bc
    call sram_map
    ld hl,(sram_ptr)
    ld de,COPY_BUFFER
    ld bc,(requested)
    ldir
    call sram_unmap
    ld bc,(requested)
    ret

sram_map:
    ld a,i
    di
    push af
    call PAGEIN
    ld a,(entry_index)
    jp PUSHPAGEA

sram_unmap:
    call POPPAGEA
    call PAGEOUT
    pop af
    jp po,sram_unmap_done
    ei
sram_unmap_done:
    ret

sram_advance:
    ld hl,(sram_ptr)
    add hl,bc
    ld a,h
    cp SRAM_WINDOW_END/256
    jr c,sram_advance_store
    ld hl,entry_index
    inc (hl)
    ld hl,SRAM_WINDOW
sram_advance_store:
    ld (sram_ptr),hl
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
cleanup_new_target:
    ld a,(new_file)
    or a
    ret z
    xor a
    ld (new_file),a
    call select_local_slot
    ld hl,(current_path)
    ld ix,UNLINK
    jp IXCALL
cleanup_temp:
    ld a,(temp_touched)
    or a
    ret z
    xor a
    ld (temp_touched),a
    call select_local_slot
    ld hl,INSTALL_TEMP_PATH
    ld ix,UNLINK
    jp IXCALL
