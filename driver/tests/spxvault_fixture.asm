SECTION code_user
ORG $8000
PUBLIC vault_boot, vault_done, vault_module, vault_pageout, _spxn_rom_detect, _spxn_rom_held
PUBLIC asm_z80_push_di, asm_z80_pop_ei
EXTERN _spxvault_test_entry, _spxn_regs

vault_boot:
    di
    ld sp,$F000
    ld ix,$1111
    ld iy,$2222
    ld a,($9209)
    or a
    jr z,vault_boot_di
    ei
vault_boot_di:
    call _spxvault_test_entry
    ld ($9300),hl
    ld ($9302),ix
    ld ($9304),iy
    ld ($9307),sp
    ld a,i
    jp po,vault_boot_no_iff
    ld a,1
    jr vault_boot_save_iff
vault_boot_no_iff:
    xor a
vault_boot_save_iff:
    ld ($9306),a
vault_done:
    nop

vault_pageout:
    push af
    ld a,($9341)
    inc a
    ld ($9341),a
    pop af
    ret

; The real CTRLREG probe has its own focused register/IFF regression harness.
_spxn_rom_detect:
    ld a,($9340)
    inc a
    ld ($9340),a
    ld a,($920B)
    xor 1
    ld l,a
    ld h,0
    ret

vault_module:
    ld ($9310),hl
    ld ($9312),ix
    ld ($9314),de
    ld ($9316),bc
    ld a,($9318)
    inc a
    ld ($9318),a
    ld a,i
    jp po,vault_module_di
    ld a,1
    ld ($9319),a
vault_module_di:
    ld a,l
    cp $9F
    jr nz,vault_module_result
    ld l,(ix+0)
    ld h,(ix+1)
    ld ($931A),hl
    ld l,(ix+2)
    ld h,(ix+3)
    ld ($931C),hl
vault_module_result:
    ld ix,$DEAD
    ld iy,$BEEF
    ld hl,($920C)
    ld a,($920E)
    or a
    ret z
    ld a,($920F)
    scf
    ret

; Same stack contract as z88dk's pair. Observe index restoration before EI,
; while leaving the C caller's temporary IX frame pointer legal.
asm_z80_push_di:
    ld ($9330),ix
    ld ($9332),iy
    ex (sp),hl
    push hl
    ld a,i
    jp pe,vault_push_enabled
    or a
    jr vault_push_save
vault_push_enabled:
    scf
vault_push_save:
    di
    push af
    pop hl
    pop af
    ex (sp),hl
    push af
    ret
asm_z80_pop_ei:
    ex (sp),hl
    pop af
    ex (sp),hl
    push af
    ex (sp),hl
    pop af
    jr nc,vault_pop_di
    push hl
    push de
    ld hl,($9330)
    push ix
    pop de
    or a
    sbc hl,de
    jr nz,vault_irq_fault
    ld hl,($9332)
    push iy
    pop de
    or a
    sbc hl,de
    jr z,vault_irq_good
vault_irq_fault:
    ld a,1
    ld ($9334),a
vault_irq_good:
    pop de
    pop hl
    ei
    ret
vault_pop_di:
    di
    ret
_spxn_rom_held: defb 0
