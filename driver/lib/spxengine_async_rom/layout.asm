; Archive member: spxengine_async_rom/layout. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
SECTION bss_user
spxengine_async_layout:
IFDEF SPXN_LIB_MEMBER
PUBLIC spxengine_async_layout
ENDIF
    defs 1
