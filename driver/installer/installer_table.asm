; SPXI header/table validation. Records are always 32 bytes.
validate_package:
    ld hl,COPY_BUFFER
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
    cp 1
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
    ld de,12
    add hl,de
    ld de,(header_size)
    or a
    sbc hl,de
    jp nz,package_invalid
    ld hl,(header_size)
    ld de,INSTALL_PACKAGE_SIZE
    or a
    sbc hl,de
    jp nc,package_invalid
    ld hl,COPY_BUFFER+8
    ld a,(hl)
    ld (package_version),a
    inc hl
    ld a,(hl)
    ld (package_version+1),a
    inc hl
    ld a,(hl)
    ld (package_version+2),a
    inc hl
    ld a,(hl)
    or a
    jp nz,package_invalid
    xor a
    ld (marker_seen),a
    ld (launcher_seen),a
    ld hl,COPY_BUFFER+12
    ld (entry_ptr),hl
    ld hl,(header_size)
    ld (expected_offset),hl
    ld a,(entry_count)
    ld (entries_left),a
validate_entry_loop:
    call validate_entry
    jp c,package_invalid
    ld hl,(entry_ptr)
    ld de,32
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
    ld hl,(expected_offset)
    ld de,INSTALL_PACKAGE_SIZE
    or a
    sbc hl,de
    jp nz,package_invalid
    or a
    ret

validate_entry:
    ld ix,(entry_ptr)
    ld l,(ix+4)
    ld h,(ix+5)
    ld a,h
    or l
    jp z,entry_invalid
    ld (entry_raw),hl
    ld l,(ix+6)
    ld h,(ix+7)
    ld a,h
    or l
    jp z,entry_invalid
    ld (entry_packed),hl
    ld l,(ix+8)
    ld h,(ix+9)
    ld (entry_offset),hl
    ld l,(ix+12)
    ld h,(ix+13)
    ld (entry_delta),hl
    ld hl,(entry_offset)
    ld de,(expected_offset)
    or a
    sbc hl,de
    jp nz,entry_invalid
    ld hl,(entry_offset)
    ld de,(entry_packed)
    add hl,de
    jp c,entry_invalid
    ld (expected_offset),hl
    ld de,INSTALL_PACKAGE_SIZE
    or a
    sbc hl,de
    jr c,entry_payload_ok
    jr z,entry_payload_ok
    jp entry_invalid
entry_payload_ok:
    ; COPY_BUFFER + raw_size - 1 + delta <= $FFFF.
    ld hl,(entry_raw)
    dec hl
    ld de,COPY_BUFFER
    add hl,de
    jp c,entry_invalid
    ld de,(entry_delta)
    add hl,de
    jp c,entry_invalid
entry_bound_ok:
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
    call reject_boot_name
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
    ld hl,(entry_raw)
    ld de,7
    or a
    sbc hl,de
    jp nz,entry_invalid
entry_ok:
    or a
    ret

reject_boot_name:
    ld hl,(entry_ptr)
    ld de,16
    add hl,de
    ld a,(hl)
    cp 'b'
    jr z,boot_b
    cp 'B'
    jr nz,boot_name_allowed
boot_b:
    inc hl
    ld a,(hl)
    cp 'o'
    jr z,boot_o1
    cp 'O'
    jr nz,boot_name_allowed
boot_o1:
    inc hl
    ld a,(hl)
    cp 'o'
    jr z,boot_o2
    cp 'O'
    jr nz,boot_name_allowed
boot_o2:
    inc hl
    ld a,(hl)
    cp 't'
    jr z,boot_dot
    cp 'T'
    jr nz,boot_name_allowed
boot_dot:
    inc hl
    ld a,(hl)
    cp '.'
    jr nz,boot_name_allowed
    inc hl
    ld a,(hl)
    cp 'z'
    jr z,boot_z
    cp 'Z'
    jr nz,boot_name_allowed
boot_z:
    inc hl
    ld a,(hl)
    cp 'x'
    jr z,boot_x
    cp 'X'
    jr nz,boot_name_allowed
boot_x:
    inc hl
    ld a,(hl)
    or a
    jr nz,boot_name_allowed
    scf
    ret
boot_name_allowed:
    or a
    ret

entry_invalid:
    ld a,$FE
    scf
    ret
package_invalid:
    ld a,$FE
    scf
    ret
