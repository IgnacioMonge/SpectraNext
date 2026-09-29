; SPXI v2 header, table and block-layout validation. Records are 32 bytes:
;   +0 role, +4 raw size u24, +7 block count, +8 CRC-16, +10 four zero bytes,
;   +14 flags, +15 name length, +16 NUL-padded name.
; The header and table are copied out of SRAM into TABLE_BUFFER and stay there
; for the whole run; every block header is walked in SRAM before any XFS call.
validate_package:
    ld hl,0
    call sram_seek
    ld hl,TABLE_BUFFER
    ld bc,SPXI_HEADER_SIZE
    call sram_read
    ret c
    ld hl,TABLE_BUFFER
    ld a,(hl)
    cp 'S'
    jp nz,package_invalid
    inc hl
    ld a,(hl)
    cp 'P'
    jp nz,package_invalid
    inc hl
    ld a,(hl)
    cp 'X'
    jp nz,package_invalid
    inc hl
    ld a,(hl)
    cp 'I'
    jp nz,package_invalid
    inc hl
    ld a,(hl)
    cp SPXI_FORMAT
    jp nz,package_invalid
    inc hl
    ld a,(hl)
    cp 1
    jp c,package_invalid
    cp 16
    jp nc,package_invalid
    ld (entry_count),a
    inc hl
    ld e,(hl)
    inc hl
    ld d,(hl)
    ld (header_size),de
    ld l,a
    ld h,0
    add hl,hl
    add hl,hl
    add hl,hl
    add hl,hl
    add hl,hl
    ld de,SPXI_HEADER_SIZE
    add hl,de
    ld de,(header_size)
    or a
    sbc hl,de
    jp nz,package_invalid
    ld hl,TABLE_BUFFER+8
    ld de,package_version
    ld bc,3
    ldir
    ld a,(hl)
    or a
    jp nz,package_invalid
    ; The table follows the header; a table past the package end fails here.
    ld hl,(header_size)
    ld de,SPXI_HEADER_SIZE
    or a
    sbc hl,de
    ld b,h
    ld c,l
    ld hl,TABLE_BUFFER+SPXI_HEADER_SIZE
    call sram_read
    ret c
    xor a
    ld (marker_seen),a
    ld (launcher_seen),a
    ld hl,TABLE_BUFFER+SPXI_HEADER_SIZE
    ld (entry_ptr),hl
    ld a,(entry_count)
    ld (entries_left),a
validate_entry_loop:
    call validate_entry
    jp c,package_invalid
    ld hl,(entry_ptr)
    ld de,SPXI_ENTRY_SIZE
    add hl,de
    ld (entry_ptr),hl
    ld a,(entries_left)
    dec a
    ld (entries_left),a
    jr nz,validate_entry_loop
    ld a,(marker_seen)
    or a
    jp z,package_invalid
    ld a,(launcher_seen)
    or a
    jp z,package_invalid
    jp validate_layout

validate_entry:
    ld ix,(entry_ptr)
    ld a,(ix+4)
    or (ix+5)
    or (ix+6)
    jp z,entry_invalid          ; empty file
    ld a,(ix+7)
    or a
    jp z,entry_invalid          ; no blocks
    ld a,(ix+10)
    or (ix+11)
    or (ix+12)
    or (ix+13)
    jp nz,entry_invalid         ; reserved bytes
    ld a,(ix+14)
    and $FC
    jp nz,entry_invalid
    ld a,(ix+15)
    cp 1
    jp c,entry_invalid
    cp 16
    jp nc,entry_invalid
    ld (name_left),a
    ld hl,(entry_ptr)
    ld de,16
    add hl,de
    ld b,16
name_loop:
    ld a,(hl)
    ld c,a
    ld a,(name_left)
    or a
    jr z,name_padding
    ld a,c
    or a
    jp z,entry_invalid
    cp $21
    jp c,entry_invalid
    cp $7F
    jp nc,entry_invalid
    cp '/'
    jp z,entry_invalid
    cp '\\'
    jp z,entry_invalid
    cp ':'
    jp z,entry_invalid
    cp '"'
    jp z,entry_invalid
    ld a,(name_left)
    dec a
    ld (name_left),a
    jr name_next
name_padding:
    ld a,c
    or a
    jp nz,entry_invalid
name_next:
    inc hl
    djnz name_loop
    ld de,boot_zx_name
    call reject_reserved_name
    jp c,entry_invalid
    ld de,INSTALL_REPLACE_PATH
    call reject_reserved_name
    jp c,entry_invalid
    ld a,(ix+14)
    bit 1,a
    jr z,not_launcher
    ld a,(launcher_seen)
    or a
    jp nz,entry_invalid
    ld a,1
    ld (launcher_seen),a
not_launcher:
    ld a,(ix+14)
    bit 0,a
    jr z,entry_ok
    ld a,(entries_left)
    cp 1
    jp nz,entry_invalid
    ld a,(marker_seen)
    or a
    jp nz,entry_invalid
    ld a,1
    ld (marker_seen),a
    ld hl,(entry_ptr)
    ld (marker_entry),hl
    ld a,(ix+4)
    cp 7                        ; "SPXV" + three version bytes
    jp nz,entry_invalid
    ld a,(ix+5)
    or (ix+6)
    jp nz,entry_invalid
entry_ok:
    or a
    ret

; DE -> NUL reserved path. Carry if the entry name matches, case-insensitive.
reject_reserved_name:
    ld hl,(entry_ptr)
    ld bc,16
    add hl,bc
reserved_cmp:
    ld a,(de)
    or a
    jr z,reserved_end
    xor (hl)
    and $DF
    jr nz,reserved_no
    inc hl
    inc de
    jr reserved_cmp
reserved_end:
    ld a,(hl)
    or a
    jr nz,reserved_no
    scf
    ret
reserved_no:
    or a
    ret

; Walk every block header in SRAM. Each block must expand in place inside the
; output window, each entry's blocks must add up to its raw size, and the last
; block must end exactly at the end of the package.
validate_layout:
    ld hl,(header_size)
    call sram_seek
    ld hl,TABLE_BUFFER+SPXI_HEADER_SIZE
    ld (entry_ptr),hl
    ld a,(entry_count)
    ld (entries_left),a
layout_entry:
    ld ix,(entry_ptr)
    ld l,(ix+4)
    ld h,(ix+5)
    ld (walk_left),hl
    ld a,(ix+6)
    ld (walk_left+2),a
    ld a,(ix+7)
    ld (blocks_left),a
layout_block:
    call read_block_header
    ret c
    ld bc,(block_packed)
    call sram_skip
    ret c
    ld hl,(walk_left)
    ld de,(block_raw)
    or a
    sbc hl,de
    ld (walk_left),hl
    ld a,(walk_left+2)
    sbc a,0
    ld (walk_left+2),a
    jr c,package_invalid        ; blocks exceed the declared raw size
    ld hl,blocks_left
    dec (hl)
    jr nz,layout_block
    ld hl,(walk_left)
    ld a,h
    or l
    ld hl,walk_left+2
    or (hl)
    jr nz,package_invalid       ; blocks fall short of the declared raw size
    ld hl,(entry_ptr)
    ld de,SPXI_ENTRY_SIZE
    add hl,de
    ld (entry_ptr),hl
    ld hl,entries_left
    dec (hl)
    jr nz,layout_entry
    ld hl,(sram_pos)
    ld de,INSTALL_PACKAGE_SIZE & $FFFF
    or a
    sbc hl,de
    jr nz,package_invalid       ; trailing package bytes
    ld a,(sram_pos+2)
    cp INSTALL_PACKAGE_SIZE >> 16
    jr nz,package_invalid
    ret                         ; Z and NC from the equal compare

; Read the six-byte block header at sram_pos into block_raw, block_packed and
; block_delta. The raw bytes plus the in-place delta must fit the output window
; and the packed bytes, which end at $FFFF, must not start below OUT_BASE.
read_block_header:
    ld hl,block_raw
    ld bc,SPXI_BLOCK_HEADER_SIZE
    call sram_read
    ret c
    ld hl,(block_raw)
    ld a,h
    or l
    jr z,package_invalid
    ld de,(block_delta)
    add hl,de
    jr c,package_invalid
    ld de,BLOCK_CAPACITY+1
    or a
    sbc hl,de
    jr nc,package_invalid
    ld hl,(block_packed)
    ld a,h
    or l
    jr z,package_invalid
    ld de,BLOCK_CAPACITY+1
    or a
    sbc hl,de
    jr nc,package_invalid
    or a
    ret

entry_invalid:
package_invalid:
    ld a,$FE
    scf
    ret

boot_zx_name:
    defb 'b','o','o','t','.','z','x',0
