; uint8_t spxn_rom_error(void)

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN spxn_rom_last_error
defc last_error = spxn_rom_last_error
ENDIF
_spxn_rom_error:
PUBLIC _spxn_rom_error
    ld   a, (last_error)
    ld   l, a
    ld   h, 0
    ret
