; Internal seam helper: restore a captured diagnostic after cleanup.
; void spxn_rom_error_set(uint8_t error) __z88dk_fastcall

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN spxn_rom_last_error
defc last_error = spxn_rom_last_error
ENDIF
_spxn_rom_error_set:
PUBLIC _spxn_rom_error_set
    ld   a, l
    ld   (last_error), a
    ret
