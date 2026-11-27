; Through 1.5, XFS UNLINK, MKDIR and RENAME (1.4 page 0B
; $27DA/$2803/$2902) act on the mount of the previous XFS call, which
; may be another slot. OPENDIR on the same path stores the slot before its
; command and writes no caller buffer; close the directory if it opened.
; Preserves HL (the path).

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
; $27DA/$2803/$2902) act on the mount of the previous XFS call, which
; may be another slot. OPENDIR on the same path stores the slot before its
; command and writes no caller buffer; close the directory if it opened.
; Preserves HL (the path).
xfs_prime_mount:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_prime_mount
ENDIF
IFDEF SPXF_MOUNT_PROFILE_1_6
    ld a,(_spxf_mount_profile_ready)
    or a
    ret nz
ENDIF
    push hl
    ld (_spxn_regs + 5), hl
    ld hl, ROM_OPENDIR
    call _spxn_rom_ixcall
    bit 0, l                      ; Z = OPENDIR succeeded; LD keeps it
    ld hl, ROM_CLOSEDIR
    call z, _spxn_rom_hlcall      ; A = the directory it opened
    pop hl
    ret
