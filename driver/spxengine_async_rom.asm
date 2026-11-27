; Dedicated channel-1 engine mailbox. The ROM's channel-0 op 6 binds the
; payload: input[128], output[128], argv[256], signed error at offset $200.
; Channel 1 uses $2C00, command $2FFC, status $2FFD (FF busy, 0 success).
; No controller command is polled in a loop. String copies stop at NUL.

INCLUDE "lib/spxengine_async_rom/common.inc"

PUBLIC _spxengine_async_rom
PUBLIC _spxengine_async_detect, spxengine_async_layout

IFNDEF SPXN_AGGREGATE
defc SPXN_AGGREGATE=1
ENDIF
INCLUDE "lib/spxengine_async_rom/detect.asm"
INCLUDE "lib/spxengine_async_rom/mailbox.asm"
INCLUDE "lib/spxengine_async_rom/layout.asm"
