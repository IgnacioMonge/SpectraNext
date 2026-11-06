; Optional bridge for VFS MOUNT.
;
; MOUNT requires IX -> its ten-byte descriptor, so it cannot use IXCALL:
; IXCALL consumes IX as the jump-table target. Page in explicitly, call the
; raw MOUNT entry with IX intact, then leave through PAGEOUT.

SECTION code_user

PUBLIC _spxmount_rom_mount

EXTERN _spxn_regs
EXTERN _spxn_rom_last_error
EXTERN asm_z80_push_di
EXTERN asm_z80_pop_ei

defc PAGEIN    = $3FF9
defc PAGEOUT   = $007C
defc ROM_MOUNT = $3EA8

; uint8_t spxmount_rom_mount(const struct spxmount_spec *spec) fastcall
; HL = descriptor, _spxn_regs.a = slot. Returns ROM_CARRY/ROM_ZERO bits.
_spxmount_rom_mount:
    call asm_z80_push_di
    push iy
    push ix

    push hl
    pop  ix
    ld   a, (_spxn_regs)

    call PAGEIN
    call ROM_MOUNT
    push af
    call PAGEOUT
    pop  af

    push af
    pop  bc                 ; B=ROM A, C=ROM F
    ; IM1 may run as soon as pop_ei returns; its IY must already be restored.
    pop  ix
    pop  iy
    call asm_z80_pop_ei
    push bc
    pop  af

    jr   nc, no_rom_error
    ld   (_spxn_rom_last_error), a
no_rom_error:
    ld   l, 0
    jr   nc, no_carry
    set  0, l
no_carry:
    jr   nz, no_zero
    set  1, l
no_zero:
    ld   h, 0

    ret
