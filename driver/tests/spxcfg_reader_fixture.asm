SECTION code_user
ORG $8000
PUBLIC cfg_boot, cfg_done, cfg_pagein, cfg_pageout, _spxn_rom_held
EXTERN _spxcfg_test_read
cfg_boot:
    ld sp,$F000
    ld ix,$1111
    ld iy,$2222
    ld a,($9203)
    or a
    jr z,cfg_disabled
    ei
cfg_disabled:
    call _spxcfg_test_read
    ld ($9300),hl
    ld ($9302),ix
    ld ($9304),iy
    ld a,i
    jp po,cfg_no_iff
    ld a,1
    jr cfg_save_iff
cfg_no_iff:
    xor a
cfg_save_iff:
    ld ($9306),a
cfg_done:
    nop
cfg_pagein:
    ld a,($9307)
    inc a
    ld ($9307),a
    ret
cfg_pageout:
    ld a,($9308)
    inc a
    ld ($9308),a
    ret
_spxn_rom_held:
    defb 0
