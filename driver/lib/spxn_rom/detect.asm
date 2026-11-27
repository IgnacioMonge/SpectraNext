; int16_t spxn_rom_detect(void)
;
; docs/cart.md: on Spectranext bit 7 of CTRLREG reads back inverted; on a
; classic Spectranet it reads back as written; with no cartridge it does
; neither. Preserve the caller's interrupt state around all CTRLREG writes.

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN spxn_ctrlreg_probe_locked
ENDIF
_spxn_rom_detect:
PUBLIC _spxn_rom_detect
    call asm_z80_push_di
    call spxn_ctrlreg_probe_locked

    ld   a, l
    or   a
    jr   z, detect_follows  ; first readback was 0
    ld   a, h               ; first was 1: Spectranext if second is 0
    or   a
    jr   nz, detect_absent
    ld   hl, 1
    jr   detect_finish

detect_follows:
    ld   a, h               ; first 0, second 1: reads back as written
    or   a
    jr   z, detect_absent
    ld   hl, 0
    jr   detect_finish

detect_absent:
    ld   hl, -1
detect_finish:
    call asm_z80_pop_ei
    ret
