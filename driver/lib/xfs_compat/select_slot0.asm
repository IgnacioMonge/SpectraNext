; Pin every path lookup to the application's XFS slot. Slot 0 is the local
; XFS mount (`xfs://ram/`): the ROM's boot automount config carries exactly
; that one entry, so $3F97 is set for slot 0 and clear for 1-3. The current
; slot is global ROM state; the Launcher's Resource Index leaves it at 2, and
; a lookup against an unmounted slot returns ROM error $23 ("Filesystem not
; mounted") from the VFS dispatcher. SETMOUNTPOINT only range-checks A and
; stores $3F6F, so pinning slot 0 cannot fail and its carry is not tested.

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF

; Pin every path lookup to the application's XFS slot. Slot 0 is the local
; XFS mount (`xfs://ram/`): the ROM's boot automount config carries exactly
; that one entry, so $3F97 is set for slot 0 and clear for 1-3. The current
; slot is global ROM state; the Launcher's Resource Index leaves it at 2, and
; a lookup against an unmounted slot returns ROM error $23 ("Filesystem not
; mounted") from the VFS dispatcher. SETMOUNTPOINT only range-checks A and
; stores $3F6F, so pinning slot 0 cannot fail and its carry is not tested.
xfs_select_slot0:
IFDEF SPXN_LIB_MEMBER
PUBLIC xfs_select_slot0
ENDIF
    push hl
    push bc
    push de
    xor a
    ld (_spxn_regs), a
    ld hl, ROM_SETMOUNTPOINT
    call _spxn_rom_hlcall
    pop de
    pop bc
    pop hl
    ret
