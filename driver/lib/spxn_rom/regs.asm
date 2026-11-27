; Archive member: spxn_rom/regs. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
SECTION bss_user

_spxn_regs:
PUBLIC _spxn_regs
    defs 7                  ; a, bc, de, hl
