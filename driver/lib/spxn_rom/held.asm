; Archive member: spxn_rom/held. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
SECTION bss_user
IFDEF SPXN_ROM_HELD
IFNDEF SPXN_ROM_HELD_EXTERNAL
_spxn_rom_held:
PUBLIC _spxn_rom_held
    defs 1
ENDIF
ENDIF
