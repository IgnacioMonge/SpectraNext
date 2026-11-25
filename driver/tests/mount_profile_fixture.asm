SECTION code_user
ORG 0
PUBLIC asm_z80_push_di
PUBLIC asm_z80_pop_ei
PUBLIC _spxn_rom_detect
PUBLIC _spxn_rom_held
PUBLIC profile_test_start
PUBLIC profile_test_done
PUBLIC profile_test_result
PUBLIC profile_test_iff
PUBLIC profile_test_page_b
PUBLIC profile_test_cart
PUBLIC profile_test_detect
PUBLIC profile_test_shadow
PUBLIC profile_test_ix
PUBLIC profile_test_iy
PUBLIC profile_test_sp
EXTERN _spxf_mount_profile_init

    defs $007C-ASMPC
pageout:
    xor a
    ld (profile_test_cart),a
    ret

asm_z80_push_di:
    pop hl
    ld a,i
    di
    push af
    jp (hl)
asm_z80_pop_ei:
    pop hl
    pop af
    jp po,profile_test_no_ei
    ei
profile_test_no_ei:
    jp (hl)
_spxn_rom_detect:
    ld hl,(profile_test_detect)
    ret
pagein:
    ld a,1
    ld (profile_test_cart),a
    ret
pushpageb:
    pop hl
    ld a,(profile_test_page_b)
    push af
    push hl
    ld a,$0B
    ld (profile_test_page_b),a
    ret
poppageb:
    pop hl
    pop af
    ld (profile_test_page_b),a
    jp (hl)

    defs $3E87-ASMPC
    jp pushpageb
    jp poppageb
    defs $3FF9-ASMPC
    jp pagein
    defs $6000-ASMPC
profile_test_start:
    ld sp,$FF00
    ld ix,$1357
    ld iy,$2468
    exx
    ld hl,$1234
    ld de,$5678
    ld bc,$9ABC
    exx
IFDEF PROFILE_TEST_ENABLED
    ei
ELSE
    di
ENDIF
    call _spxf_mount_profile_init
    ld (profile_test_result),hl
    ld (profile_test_ix),ix
    ld (profile_test_iy),iy
    ld (profile_test_sp),sp
    exx
    ld (profile_test_shadow),hl
    ld (profile_test_shadow+2),de
    ld (profile_test_shadow+4),bc
    exx
    ld a,i
    jp po,profile_test_disabled
    ld a,1
    jr profile_test_store_iff
profile_test_disabled:
    xor a
profile_test_store_iff:
    ld (profile_test_iff),a
profile_test_done:
    jp profile_test_done
profile_test_result: defw 0
profile_test_iff: defb 0
profile_test_page_b: defb $44
profile_test_cart: defb 0
profile_test_detect: defw 1
profile_test_shadow: defs 6
profile_test_ix: defw 0
profile_test_iy: defw 0
profile_test_sp: defw 0
_spxn_rom_held: defb 0
