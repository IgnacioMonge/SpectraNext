; SPXI v1 installer composition. Package data lives in replaceable config.
INCLUDE "installer_config.asm"
INCLUDE "installer_runtime.asm"
INCLUDE "installer_table.asm"
INCLUDE "installer_transaction.asm"
INCLUDE "installer_ui.asm"
INCLUDE "installer_codec.asm"
INCLUDE "installer_data.asm"
INCLUDE "installer_paths.asm"
; Must remain last: large installers relocate this backup before package fetch.
INCLUDE "installer_screen.asm"
