; Common tail: save what the ROM returned and report its flags. Nothing
; between the ROM and the flag copy may disturb F, and LD does not.

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN _spxn_regs
EXTERN spxn_rom_last_error
defc last_error = spxn_rom_last_error
ENDIF
store:
IFDEF SPXN_LIB_MEMBER
PUBLIC spxn_rom_store
defc spxn_rom_store = store
ENDIF
    ld   (_spxn_regs + 1), bc
    ld   (_spxn_regs + 3), de
    ld   (_spxn_regs + 5), hl
    ld   (_spxn_regs), a
    push af
    pop  bc                 ; B=ROM A, C=ROM F
    ; Saved indices are above the IFF word. Restore them while still DI:
    ; pop_ei can admit IM1 immediately on return, and IM1 needs caller IY.
    pop  ix
    pop  iy
    call asm_z80_pop_ei
    push bc
    pop  af                 ; ROM flags for the test below
    jr   nc, no_rom_error
    ld   (last_error), a
no_rom_error:
    ld   l, c               ; raw ROM F: ROM_CARRY bit 0, ROM_ZERO bit 6
    ld   h, 0
    ret
