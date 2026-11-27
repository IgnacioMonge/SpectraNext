; uint8_t spxn_rom_hlcall(uint16_t addr) __z88dk_fastcall   ; HL = entry
; ASM callers also receive the ROM's AF unchanged; both bridges share this
; contract. L returns ROM F and H is zero. BC and DE remain clobbered.
;
; HL carries the entry point because that is what HLCALL jumps to, so no
; ROM call reached this way can take an argument in HL. The ones that do
; (GETHOSTBYNAME) go through IXCALL below.
;
; HLCALL/IXCALL page the cart over $0000-$3FFF, including the IM1 vector
; at $0038. Blocking entries (ACCEPT, RECV, CONNECT) may spin while paged
; in; an enabled interrupt then fetches cart flash instead of the ROM ISR.
; Disable interrupts around the trampoline and restore the caller's IFF.

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN _spxn_regs
EXTERN _spxn_rom_held
EXTERN spxn_rom_store
defc store = spxn_rom_store
ENDIF
_spxn_rom_hlcall:
PUBLIC _spxn_rom_hlcall
    call asm_z80_push_di
    push iy
    push ix
IFDEF SPXN_ROM_HELD
    ; Both paths return to store: HLCALL through PAGEOUT, the held path
    ; directly with the cart still mapped. LD keeps the Z from OR A.
    ld   de, store
    push de
    ld   a, (_spxn_rom_held)
    or   a
    ld   a, (_spxn_regs)
    ld   bc, (_spxn_regs + 1)
    ld   de, (_spxn_regs + 3)
    jp   z, HLCALL
    jp   (hl)
ELSE
    ld   a, (_spxn_regs)
    ld   bc, (_spxn_regs + 1)
    ld   de, (_spxn_regs + 3)
    call HLCALL
IFDEF SPXN_LIB_MEMBER
    jp   store
ELSE
    jr   store
ENDIF
ENDIF
