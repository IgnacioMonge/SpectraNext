; Archive member: xfs_compat/mkdir_selected. Also used by the direct aggregate.
IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN xfs_path_result
EXTERN xfs_prime_mount
ENDIF
xfs_mkdir_selected:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_mkdir_selected
ENDIF
    call xfs_prime_mount
    ld (_spxn_regs + 5), hl
    call _spxn_rom_error_clear
    ld hl, ROM_MKDIR
    call _spxn_rom_ixcall
IFDEF SPXN_LIB_MEMBER
    jp xfs_path_result
ELSE
    jr xfs_path_result
ENDIF
