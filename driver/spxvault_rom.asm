; Vault MODULECALL takes IX, so IXCALL cannot marshal its argument.
; MODULECALL ($3FF8) owns its mapping and returns with the cart out.
SECTION code_user
PUBLIC _spxvault_rom_call
EXTERN _spxn_regs
EXTERN asm_z80_push_di
EXTERN asm_z80_pop_ei

_spxvault_rom_call:
    call asm_z80_push_di
    push iy
    push ix
    ld ix,(_spxn_regs+5)
    ld a,(_spxn_regs)
    ld l,a
    ld h,$DA
    ld de,(_spxn_regs+3)
    ld bc,(_spxn_regs+1)
    call $3FF8
    jr nc,vault_result
    cp $FF                 ; missing module: no signed HL result
    jr nz,vault_result
    ld hl,-5               ; SPXVAULT_UNAVAILABLE
vault_result:
    pop ix
    pop iy
    call asm_z80_pop_ei
    ret
