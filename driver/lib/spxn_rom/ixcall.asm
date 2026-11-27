; uint8_t spxn_rom_ixcall(uint16_t addr) __z88dk_fastcall   ; HL = entry

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN _spxn_regs
EXTERN _spxn_rom_held
EXTERN spxn_rom_store
defc store = spxn_rom_store
ENDIF
_spxn_rom_ixcall:
PUBLIC _spxn_rom_ixcall
    call asm_z80_push_di
    push iy
    push ix
    push hl
    pop  ix                 ; IX = entry point
IFDEF SPXN_ROM_HELD
    ld   de, store
    push de
    ld   a, (_spxn_rom_held)
    or   a
ENDIF
    ld   a, (_spxn_regs)
    ld   bc, (_spxn_regs + 1)
    ld   de, (_spxn_regs + 3)
    ld   hl, (_spxn_regs + 5)
IFDEF SPXN_ROM_HELD
    jp   z, IXCALL
    jp   (ix)
ELSE
    call IXCALL
IFDEF SPXN_LIB_MEMBER
    jp store
ENDIF
ENDIF
