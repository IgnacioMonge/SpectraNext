; A held burst already owns mapping: the CTRLREG detector would page it out.

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
_spxengine_async_detect:
PUBLIC _spxengine_async_detect
IFDEF SPXN_ROM_HELD
    ld   a, (_spxn_rom_held)
    or   a
    jp   z, _spxn_rom_detect
    ld   hl, 1
    ret
ELSE
    jp   _spxn_rom_detect
ENDIF
