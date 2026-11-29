; Production mailbox primitive against mapped cart memory and stack-accurate
; ROM page helpers. Run with held/default mapping and enabled/disabled IFF.
SECTION code_user
ORG 0
PUBLIC asm_z80_push_di, asm_z80_pop_ei, _spxn_regs
PUBLIC async_test_boot, async_test_done, async_test_fault
PUBLIC async_test_page_b, async_test_mapped, async_test_irq_fault
PUBLIC async_test_irq_checks, async_test_pageins, async_test_pageouts
PUBLIC async_measure_mode, async_measure_done
PUBLIC async_test_input_pointer, async_test_selector
PUBLIC async_detect_calls
EXTERN _spxengine_async_rom
EXTERN _spxengine_async_detect
EXTERN spxengine_async_layout
PUBLIC _spxn_rom_detect
IFDEF SPXN_ROM_HELD
PUBLIC _spxn_rom_held
ENDIF

    defs $007C - ASMPC
mock_pageout:
    xor  a
    ld   (async_test_mapped), a
    ld   a, (async_test_pageouts)
    inc  a
    ld   (async_test_pageouts), a
    ret

    defs $2046 - ASMPC
IFDEF SPXN_ASYNC_TEST_BETA2
    defs $2050 - ASMPC
    defb $FE,$16,$CA,$A0,$21
    defc TEST_COMMAND=22
    defc TEST_OUTPUT=$2E00
    defc TEST_OPERATION=$2E80
    defc TEST_ERROR=$2F80
ELSE
    defb $FE,$06,$CA,$6B,$21
    defc TEST_COMMAND=6
    defc TEST_OUTPUT=$2C80
    defc TEST_OPERATION=$2D00
    defc TEST_ERROR=$2E00
ENDIF
    defs $2100 - ASMPC
mock_pushpageb:
    ld   (saved_hl), hl
    ld   hl, (async_test_page_b)
    ex   (sp), hl
    push hl
    ld   (async_test_page_b), a
    ld   hl, (saved_hl)
    ret
mock_poppageb:
    ld   (saved_hl), hl
    pop  hl
    ex   (sp), hl
    ld   a, l
    ld   (async_test_page_b), a
    ld   hl, (saved_hl)
    ret

IFDEF SPXN_ASYNC_TEST_BETA2
    defs $21A0 - ASMPC
    defb $C5,$D5,$11,$00,$28,$01,$00,$02,$CD,$DB,$21,$38,$27,$E1,$11,$00
    defb $2A,$01,$80,$00,$CD,$DB,$21,$38,$1C,$E1,$11,$80,$2A,$01,$00,$01
    defb $CD,$DB,$21,$38,$11,$3E,$16,$CD,$03,$22,$28,$06,$3A,$80,$2B,$C3
    defb $2F,$22,$AF,$C9,$E1,$E1,$3E,$FD,$C3,$2F,$22,$7E,$12,$B7,$C8,$23
    defb $13,$0B,$78,$B1,$28,$04,$7C,$B5,$20,$F1,$37,$C9
    defs $2203 - ASMPC
ELSE
    defs $216B - ASMPC
    defb $C5,$D5,$11,$00,$28,$01,$80,$00,$ED,$B0,$E1,$11,$80,$28,$01,$80
    defb $00,$ED,$B0,$E1,$11,$00,$29,$01,$00,$01,$ED,$B0,$3E,$06,$CD,$AD
    defb $21,$28,$06,$3A,$00,$2A,$C3,$D9,$21,$AF,$C9
    defs $21AD - ASMPC
ENDIF
    defb $F5,$3E,$FF,$32,$FF,$2F,$F1,$32,$FE,$2F,$3A,$FF,$2F,$FE,$FF,$28
    defb $F9,$B7,$C9

    defs $3E87 - ASMPC
    jp mock_pushpageb
    jp mock_poppageb
    defs $3FF9 - ASMPC
    jp mock_pagein

    defs $4500 - ASMPC
async_test_boot:
    di
    ld   sp, $F000
    ld   ix, $1357
    ld   iy, $2468
    ld   a, $C5
    ld   (async_test_page_b), a
    xor  a
IFDEF SPXN_ROM_HELD
    inc  a
    ld   (_spxn_rom_held), a
    ld   (async_test_mapped), a
ENDIF
    call _spxengine_async_detect
    ld   hl, (async_test_input_pointer)
    ld   (_spxn_regs + 5), hl
    ld   hl, test_output
    ld   (_spxn_regs + 3), hl
    ld   hl, test_operation
    ld   (_spxn_regs + 1), hl
    ld   a, (async_measure_mode)
    or   a
    jr   z, async_normal_test
    ld   a, (async_test_selector)
    ld   l, a
    ld   a, (async_measure_mode)
    dec  a
    jr   z, async_measure_call
    dec  a
    jr   nz, async_measure_call
    ld   a, $FF
    ld   ($2FFD), a
    ld   l, 0
async_measure_call:
IFNDEF SPXN_ASYNC_TEST_DI
    ei
ENDIF
    call _spxengine_async_rom
async_measure_done:
    jr async_measure_done
async_normal_test:
    ld   a, $A5
    ld   ($2C03), a
    ld   (TEST_OUTPUT+4), a
    ld   (TEST_OPERATION+3), a
    ld   l, 1
    call checked_call
    ld   a, h
    or   l
    jp   nz, test_fail
    ld   a, ($2FFC)
    cp   TEST_COMMAND
    jp   nz, test_fail
    ld   a, ($2FFD)
    cp   $FF
    jp   nz, test_fail
    ld   a, ($2C00)
    cp   'i'
    jp   nz, test_fail
    ld   a, ($2C02)
    or   a
    jp   nz, test_fail
    ld   a, ($2C03)
    cp   $A5
    jp   nz, test_fail
    ld   a, (TEST_OUTPUT+4)
    cp   $A5
    jp   nz, test_fail
    ld   a, (TEST_OPERATION+3)
    cp   $A5
    jp   nz, test_fail

    ; A second submit must preserve the busy request and return immediately.
    ld   a, 'x'
    ld   (test_input), a
    ld   l, 1
    call checked_call
    ld   de, -2
    or   a
    sbc  hl, de
    jp   nz, test_fail
    ld   a, ($2C00)
    cp   'i'
    jp   nz, test_fail

    ; Busy, immediate success, and the signed engine error use distinct values.
    ld   l, 0
    call checked_call
    ld   a, h
    or   l
    jp   nz, test_fail
    xor  a
    ld   ($2FFD), a
    ld   l, 0
    call checked_call
    dec  hl
    ld   a, h
    or   l
    jp   nz, test_fail
    ld   a, $FD
    ld   (TEST_ERROR), a
    ld   a, 1
    ld   ($2FFD), a
    ld   l, 0
    call checked_call
    ld   de, $01FD
    or   a
    sbc  hl, de
    jp   nz, test_fail

    ; Unknown layouts cannot touch channel registers or a previous response.
    xor  a
IFDEF SPXN_ASYNC_TEST_BETA2
    ld   ($21A0), a
ELSE
    ld   ($216B), a
ENDIF
    ld   (spxengine_async_layout), a
    ld   l, 1
    call checked_call
    ld   de, -4
    or   a
    sbc  hl, de
    jp   nz, test_fail
    ld   a, ($2FFD)
    cp   1
    jp   nz, test_fail
    jp   async_test_done
test_fail:
    ld   a, 1
    ld   (async_test_fault), a
    jp   async_test_done

checked_call:
    ld   (before_sp), sp
IFNDEF SPXN_ASYNC_TEST_DI
    ei
ENDIF
    call _spxengine_async_rom
    ld   (returned_hl), hl
    ld   hl, 0
    add  hl, sp
    ld   de, (before_sp)
    or   a
    sbc  hl, de
    jp   nz, test_fail
    ld   a, (async_test_page_b)
    cp   $C5
    jp   nz, test_fail
    ld   a, (async_test_mapped)
IFDEF SPXN_ROM_HELD
    dec  a
ENDIF
    or   a
    jp   nz, test_fail
    push ix
    pop  hl
    ld   de, $1357
    or   a
    sbc  hl, de
    jp   nz, test_fail
    push iy
    pop  hl
    ld   de, $2468
    or   a
    sbc  hl, de
    jp   nz, test_fail
    ld   a, i
IFDEF SPXN_ASYNC_TEST_DI
    jp   pe, test_fail
ELSE
    jp   po, test_fail
ENDIF
    ld   hl, (returned_hl)
    ret

mock_pagein:
    ld   a, 1
    ld   (async_test_mapped), a
    ld   a, (async_test_pageins)
    inc  a
    ld   (async_test_pageins), a
    ret
_spxn_rom_detect:
    ld a, (async_detect_calls)
    inc a
    ld (async_detect_calls), a
    ld hl, 1
    ret

; Same IFF-stack contract as z88dk's helpers; assert the enable boundary.
asm_z80_push_di:
    ex   (sp), hl
    push hl
    ld   a, i
    jp   pe, push_enabled
    or   a
    jr   push_save
push_enabled:
    scf
push_save:
    di
    push af
    pop  hl
    pop  af
    ex   (sp), hl
    push af
    ret
asm_z80_pop_ei:
    ex   (sp), hl
    pop  af
    ex   (sp), hl
    push af
    ex   (sp), hl
    pop  af
    ret  nc
    call check_irq
    ei
    ret
check_irq:
    push af
    push hl
    ld   a, (async_test_irq_checks)
    inc  a
    ld   (async_test_irq_checks), a
    push ix
    pop  hl
    ld   a, h
    cp   $13
    jr   nz, irq_bad
    ld   a, l
    cp   $57
    jr   nz, irq_bad
    push iy
    pop  hl
    ld   a, h
    cp   $24
    jr   nz, irq_bad
    ld   a, l
    cp   $68
    jr   z, irq_done
irq_bad:
    ld   a, 1
    ld   (async_test_irq_fault), a
irq_done:
    pop  hl
    pop  af
    ret

test_input: defb "in", 0
test_output: defb "out", 0
test_operation: defb "cp", 0
saved_hl: defw 0
before_sp: defw 0
returned_hl: defw 0
_spxn_regs: defs 7
async_test_page_b: defb 0, 0
async_test_mapped: defb 0
async_test_fault: defb 0
async_test_irq_fault: defb 0
async_test_irq_checks: defb 0
async_test_pageins: defb 0
async_test_pageouts: defb 0
async_measure_mode: defb 0
async_test_selector: defb 1
async_test_input_pointer: defw test_input
async_detect_calls: defb 0
IFDEF SPXN_ROM_HELD
_spxn_rom_held: defb 0
ENDIF
async_test_done:
    jr async_test_done
