; Archive member: spxn_rom/last_error. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
SECTION bss_user
_spxn_rom_last_error:
PUBLIC _spxn_rom_last_error
last_error:
IFDEF SPXN_LIB_MEMBER
PUBLIC spxn_rom_last_error
defc spxn_rom_last_error = last_error
ENDIF
    defs 1
