; Check the module owning an unusually long path, without changing its slot.
SECTION code_user
IFNDEF SPXN_AGGREGATE
INCLUDE "common.inc"
EXTERN _spxn_regs
EXTERN _spxn_rom_ixcall
ENDIF
PUBLIC _spxn_rom_tnfs_path
_spxn_rom_tnfs_path:
    ld (_spxn_regs+5),hl
    ld hl,tnfs_path_mapped
    call _spxn_rom_ixcall
    ld hl,(_spxn_regs+5)
    ret

tnfs_path_mapped:
    ld a,(hl)
    sub '0'
    cp 4
    jr nc,tnfs_current_slot
    inc hl
    ld b,a
    ld a,(hl)
    cp ':'
    ld a,b
    jr z,tnfs_slot
tnfs_current_slot:
    ld a,($3F6F)
    cp 4
    jr nc,tnfs_other
tnfs_slot:
    ld hl,$3F97                 ; one provider page per slot
    add a,l
    ld l,a
    ld a,(hl)
    or a
    jr z,tnfs_other
    call $3E87                  ; PUSHPAGEB(provider page)
    ld hl,($2000)               ; module signature $AA, TNFS ID $FA
    ld de,$FAAA
    or a
    sbc hl,de
    ld hl,0
    jr nz,tnfs_restore
    inc l
tnfs_restore:
    call $3E8A                  ; POPPAGEB preserves HL
    or a
    ret
tnfs_other:
    ld hl,0
    or a
    ret
