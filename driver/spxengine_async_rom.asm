; Engine mailboxes, with channel 1 selected by the original API. Legacy
; command 6: input[128], output[128], argv[256], error at $200. Beta 2.0
; command 22: input[512], output[128], argv[256], error at $380.
; No controller wait loops. Copies stop at NUL, bounds or RAM address wrap.

INCLUDE "lib/spxengine_async_rom/common.inc"

PUBLIC _spxengine_async_rom
PUBLIC _spxengine_async_detect, spxengine_async_layout

IFNDEF SPXN_AGGREGATE
defc SPXN_AGGREGATE=1
ENDIF
INCLUDE "lib/spxengine_async_rom/detect.asm"
INCLUDE "lib/spxengine_async_rom/mailbox.asm"
INCLUDE "lib/spxengine_async_rom/layout.asm"
