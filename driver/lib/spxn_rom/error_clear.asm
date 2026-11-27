; void spxn_rom_error_clear(void)
; Clear immediately before a diagnostic ROM call when the caller needs to
; distinguish that call's carry byte from an earlier failure.

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN spxn_rom_last_error
defc last_error = spxn_rom_last_error
ENDIF
_spxn_rom_error_clear:
PUBLIC _spxn_rom_error_clear
    xor  a
    ld   (last_error), a
    ret
