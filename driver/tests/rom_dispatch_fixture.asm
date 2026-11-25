; Linked ROM-bridge probe.  The fake jump table is at its documented cart
; addresses; the test below runs both trampoline and held-page dispatch.

defc PAGEOUT = $007C
defc PAGEIN  = $3FF9
defc MOCK_IXCALL = $3FFD

SECTION code_user
ORG $0000

PUBLIC dispatch_boot
PUBLIC dispatch_done
PUBLIC asm_z80_push_di
PUBLIC asm_z80_pop_ei
EXTERN _spxmount_rom_mount

    defs PAGEOUT - ASMPC
mock_pageout:
    push af
    ld   a, (pageout_count)
    inc  a
    ld   (pageout_count), a
    xor  a
    ld   (cart_mapped), a
    pop  af
    ret

dispatch_boot:
    di
    ld   sp, $9000
    xor  a
    ld   (dispatch_status), a
    ld   (trampoline), a
    ld   (cart_mapped), a

    ; The normal path must use both paging trampolines and restore an enabled
    ; caller interrupt state, IX/IY, the register block, and the stack.
    call dispatch_paged_hl
    jp   nz, dispatch_fail
    call dispatch_paged_ix
    jp   nz, dispatch_fail
    call dispatch_mount
    jp   nz, dispatch_fail

IFDEF SPXN_ROM_HELD
    ; The caller owns one DI-protected PAGEIN/PAGEOUT lifetime.  The mark keeps
    ; this fixture's paging counters observable without changing PAGEIN.
    ei
    call asm_z80_push_di
    call PAGEIN
    call mock_pagein_mark
    ld   a, 1
    ld   (_spxn_rom_held), a

    call dispatch_held_hl
    jp   nz, dispatch_fail
    call dispatch_held_ix
    jp   nz, dispatch_fail

    xor  a
    ld   (_spxn_rom_held), a
    call PAGEOUT
    call asm_z80_pop_ei
    call check_iff_enabled
    jp   nz, dispatch_fail
    ld   a, (cart_mapped)
    or   a
    jp   nz, dispatch_fail
ENDIF

    jp   dispatch_done

dispatch_fail:
    ld   a, 1
    ld   (dispatch_status), a
    jp   dispatch_done

; HL bridge: ROM returns carry/A=$E1, so the bridge must report ROM_CARRY and
; retain that byte as last_error.  The fake ROM also trashes IX/IY.
dispatch_paged_hl:
    ld   a, $11
    ld   (_spxn_regs), a
    ld   bc, $2233
    ld   (_spxn_regs + 1), bc
    ld   de, $4455
    ld   (_spxn_regs + 3), de
    ld   hl, $6677
    ld   (_spxn_regs + 5), hl
    ld   (_spxn_rom_last_error), a
    ld   ix, $1357
    ld   iy, $2468
    ld   (sp_before), sp
    call set_caller_iff
    ld   hl, $3E00
    call _spxn_rom_hlcall
    ld   (result_hl), hl
    ld   (paged_hl_flags), hl
    push af
    pop  bc
    ld   (paged_hl_af), bc
    ld   (sp_after), sp
    call check_caller_iff
    ret  nz
    call check_paged_common
    ret  nz
    ld   hl, (result_hl)
    ld   a, h
    or   a
    jr   nz, dispatch_paged_hl_fail
    ld   a, l
    and  $41
    cp   $01
    jr   nz, dispatch_paged_hl_fail
    ld   hl, (_spxn_regs + 1)
    ld   de, $A1B2
    or   a
    sbc  hl, de
    jr   nz, dispatch_paged_hl_fail
    ld   hl, (_spxn_regs + 3)
    ld   de, $C3D4
    or   a
    sbc  hl, de
    jr   nz, dispatch_paged_hl_fail
    ld   hl, (_spxn_regs + 5)
    ld   de, $E5F6
    or   a
    sbc  hl, de
    jr   nz, dispatch_paged_hl_fail
    ld   a, (_spxn_regs)
    cp   $E1
    jr   nz, dispatch_paged_hl_fail
    ld   a, (_spxn_rom_last_error)
    cp   $E1
    jr   nz, dispatch_paged_hl_fail
    ld   a, (hlcall_count)
    cp   1
    jr   nz, dispatch_paged_hl_fail
    ld   a, (ixcall_count)
    or   a
    jr   nz, dispatch_paged_hl_fail
    ld   a, (pagein_count)
    cp   1
    jr   nz, dispatch_paged_hl_fail
    ld   a, (pageout_count)
    cp   1
    jr   nz, dispatch_paged_hl_fail
    ld   a, (seen_hl)
    cp   $00
    jr   nz, dispatch_paged_hl_fail
    ld   a, (seen_hl + 1)
    cp   $3E
    jr   nz, dispatch_paged_hl_fail
    xor  a
    ret
dispatch_paged_hl_fail:
    ld   a, 1
    ret

; IX bridge: ROM returns Z with no carry, so the bridge must report ROM_ZERO
; while retaining the previous carry byte.  HL is the register-block argument.
dispatch_paged_ix:
    ld   a, $21
    ld   (_spxn_regs), a
    ld   bc, $3243
    ld   (_spxn_regs + 1), bc
    ld   de, $5465
    ld   (_spxn_regs + 3), de
    ld   hl, $7788
    ld   (_spxn_regs + 5), hl
    ld   ix, $1357
    ld   iy, $2468
    ld   (sp_before), sp
    call set_caller_iff
    ld   hl, $3E27
    call _spxn_rom_ixcall
    ld   (result_hl), hl
    ld   (paged_ix_flags), hl
    push af
    pop  bc
    ld   (paged_ix_af), bc
    ld   (sp_after), sp
    call check_caller_iff
    ret  nz
    call check_paged_common
    ret  nz
    ld   hl, (result_hl)
    ld   a, h
    cp   0
    jr   nz, dispatch_paged_ix_fail
    ld   a, l
    and  $41
    cp   $40
    jr   nz, dispatch_paged_ix_fail
    ld   a, (_spxn_rom_last_error)
    cp   $E1
    jr   nz, dispatch_paged_ix_fail
    ld   hl, (_spxn_regs + 1)
    ld   de, $B2C3
    or   a
    sbc  hl, de
    jr   nz, dispatch_paged_ix_fail
    ld   hl, (_spxn_regs + 3)
    ld   de, $D4E5
    or   a
    sbc  hl, de
    jr   nz, dispatch_paged_ix_fail
    ld   hl, (_spxn_regs + 5)
    ld   de, $F607
    or   a
    sbc  hl, de
    jr   nz, dispatch_paged_ix_fail
    ld   a, (hlcall_count)
    cp   1
    jr   nz, dispatch_paged_ix_fail
    ld   a, (ixcall_count)
    cp   1
    jr   nz, dispatch_paged_ix_fail
    ld   a, (pagein_count)
    cp   2
    jr   nz, dispatch_paged_ix_fail
    ld   a, (pageout_count)
    cp   2
    jr   nz, dispatch_paged_ix_fail
    ld   a, (seen_ix)
    cp   $88
    jr   nz, dispatch_paged_ix_fail
    ld   a, (seen_ix + 1)
    cp   $77
    jr   nz, dispatch_paged_ix_fail
    xor  a
    ret
dispatch_paged_ix_fail:
    ld   a, 1
    ret

; MOUNT uses IX for its descriptor and a separate PAGEIN/raw-call/PAGEOUT
; bridge. Its ROM result deliberately has both carry and zero set.
dispatch_mount:
    ld   ix, $1357
    ld   iy, $2468
    ld   a, 2
    ld   (_spxn_regs), a
    ld   (sp_before), sp
    call set_caller_iff
    ld   hl, $4567
    call _spxmount_rom_mount
    ld   (result_hl), hl
    ld   (sp_after), sp
    call check_caller_iff
    ret  nz
    call check_paged_common
    ret  nz
    ld   hl, (result_hl)
    ld   a, h
    or   a
    jr   nz, dispatch_mount_fail
    ld   a, l
    and  $41
    cp   $41
    jr   nz, dispatch_mount_fail
    ld   a, (_spxn_rom_last_error)
    cp   $E2
    jr   nz, dispatch_mount_fail
    ld   hl, (seen_mount_ix)
    ld   de, $4567
    or   a
    sbc  hl, de
    jr   nz, dispatch_mount_fail
    ld   a, (seen_mount_slot)
    cp   2
    ret
dispatch_mount_fail:
    ld   a, 1
    ret

IFDEF SPXN_ROM_HELD
dispatch_held_hl:
    ld   ix, $1357
    ld   iy, $2468
    ld   (sp_before), sp
    ld   hl, $3E00
    call _spxn_rom_hlcall
    ld   (result_hl), hl
    ld   (held_hl_flags), hl
    push af
    pop  bc
    ld   (held_hl_af), bc
    ld   (sp_after), sp
    call check_iff_disabled
    ret  nz
    call check_held_common
    ret  nz
    ld   hl, (result_hl)
    ld   a, h
    or   a
    jr   nz, dispatch_held_hl_fail
    ld   a, l
    and  $41
    cp   $01
    jr   nz, dispatch_held_hl_fail
    ld   a, (pagein_count)
    cp   4
    jr   nz, dispatch_held_hl_fail
    ld   a, (pageout_count)
    cp   3
    jr   nz, dispatch_held_hl_fail
    ld   a, (direct_count)
    cp   1
    jr   nz, dispatch_held_hl_fail
    xor  a
    ret
dispatch_held_hl_fail:
    ld   a, 1
    ret

dispatch_held_ix:
    ld   ix, $1357
    ld   iy, $2468
    ld   (sp_before), sp
    ld   hl, $3E27
    call _spxn_rom_ixcall
    ld   (result_hl), hl
    ld   (held_ix_flags), hl
    push af
    pop  bc
    ld   (held_ix_af), bc
    ld   (sp_after), sp
    call check_iff_disabled
    ret  nz
    call check_held_common
    ret  nz
    ld   hl, (result_hl)
    ld   a, h
    cp   0
    jr   nz, dispatch_held_ix_fail
    ld   a, l
    and  $41
    cp   $40
    jr   nz, dispatch_held_ix_fail
    ld   a, (pagein_count)
    cp   4
    jr   nz, dispatch_held_ix_fail
    ld   a, (pageout_count)
    cp   3
    jr   nz, dispatch_held_ix_fail
    ld   a, (direct_count)
    cp   2
    jr   nz, dispatch_held_ix_fail
    xor  a
    ret
dispatch_held_ix_fail:
    ld   a, 1
    ret
ENDIF

; Check the result common to each paged call.  The ROM deliberately changes
; IX/IY and the bridge must restore the values set by its caller.
check_paged_common:
    ld   hl, (sp_before)
    ld   de, (sp_after)
    or   a
    sbc  hl, de
    jr   nz, check_common_fail
    push ix
    pop  hl
    ld   de, $1357
    or   a
    sbc  hl, de
    jr   nz, check_common_fail
    push iy
    pop  hl
    ld   de, $2468
    or   a
    sbc  hl, de
    jr   nz, check_common_fail
    ld   a, (direct_count)
    or   a
    jr   nz, check_common_fail
    ld   a, (cart_mapped)
    or   a
    jr   nz, check_common_fail
    xor  a
    ret

IFDEF SPXN_ROM_HELD
check_held_common:
    ld   hl, (sp_before)
    ld   de, (sp_after)
    or   a
    sbc  hl, de
    jr   nz, check_held_fail
    push ix
    pop  hl
    ld   de, $1357
    or   a
    sbc  hl, de
    jr   nz, check_held_fail
    push iy
    pop  hl
    ld   de, $2468
    or   a
    sbc  hl, de
    jr   nz, check_held_fail
    ld   a, (cart_mapped)
    or   a
    jr   z, check_held_fail
    xor  a
    ret
check_held_fail:
    ld   a, 1
    ret
ENDIF

check_common_fail:
    ld   a, 1
    ret

set_caller_iff:
IFDEF SPXN_TEST_IFF_DISABLED
    di
ELSE
    ei
ENDIF
    ret

IFDEF SPXN_TEST_IFF_DISABLED
    defc check_caller_iff = check_iff_disabled
ELSE
    defc check_caller_iff = check_iff_enabled
ENDIF

check_iff_enabled:
    ld   a, i
    jp   pe, check_iff_enabled_ok
    ld   a, 1
    ret
check_iff_enabled_ok:
    xor  a
    ret

check_iff_disabled:
    ld   a, i
    jp   po, check_iff_disabled_ok
    ld   a, 1
    ret
check_iff_disabled_ok:
    xor  a
    ret

; ROM jump-table entries.  They require the cart to be mapped and alter IX/IY
; so the bridge's preservation is observable.
mock_hl_entry:
    ld   (seen_hl), hl
    ld   a, (cart_mapped)
    or   a
    jr   nz, mock_hl_mapped
    ld   a, 1
    ld   (dispatch_status), a
mock_hl_mapped:
    ld   ix, $AAAA
    ld   iy, $BBBB
    ld   a, $E1
    or   a
    scf
    ld   bc, $A1B2
    ld   de, $C3D4
    ld   hl, $E5F6
    jp   mock_rom_return

mock_ix_entry:
    ld   (seen_ix), hl
    ld   a, (cart_mapped)
    or   a
    jr   nz, mock_ix_mapped
    ld   a, 1
    ld   (dispatch_status), a
mock_ix_mapped:
    ld   ix, $CCCC
    ld   iy, $DDDD
    xor  a
    ld   bc, $B2C3
    ld   de, $D4E5
    ld   hl, $F607
    jp   mock_rom_return

mock_mount_entry:
    ld   (seen_mount_ix), ix
    ld   (seen_mount_slot), a
    ; PAGEIN shares bytes with HLCALL, so its one-byte fixture RET cannot
    ; count entry. Account for the raw MOUNT mapping here instead.
    call mock_pagein_mark
    ld   ix, $AAAA
    ld   iy, $BBBB
    xor  a
    ld   a, $E2
    scf
    ret

; The trampoline flag lets the common return emulate PAGEOUT without changing
; the ROM's A/F result.  Direct held calls return straight to the bridge.
mock_rom_return:
    push af
    ld   a, (trampoline)
    or   a
    jr   z, mock_direct_return
    xor  a
    ld   (trampoline), a
    call PAGEOUT
    pop  af
    ret
mock_direct_return:
    ld   a, (direct_count)
    inc  a
    ld   (direct_count), a
    pop  af
    ret

mock_hlcall:
    push af
    ld   a, (hlcall_count)
    inc  a
    ld   (hlcall_count), a
    ld   a, 1
    ld   (trampoline), a
    call mock_pagein_mark
    pop  af
    jp   (hl)

mock_ixcall:
    push af
    ld   a, (ixcall_count)
    inc  a
    ld   (ixcall_count), a
    ld   a, 1
    ld   (trampoline), a
    call mock_pagein_mark
    pop  af
    jp   (ix)

mock_pagein_mark:
    push af
    ld   a, (pagein_count)
    inc  a
    ld   (pagein_count), a
    ld   a, 1
    ld   (cart_mapped), a
    pop  af
    ret

    defs $3E00 - ASMPC
    jp   mock_hl_entry
    defs $3E27 - ASMPC
    jp   mock_ix_entry
    defs $3EA8 - ASMPC
    jp   mock_mount_entry
    defs PAGEIN - ASMPC
    ret
    jp   mock_hlcall
    defs MOCK_IXCALL - ASMPC
    jp   mock_ixcall

    defs $6000 - ASMPC
INCLUDE "../spxn_rom.asm"

    SECTION code_user
    defs $7000 - ASMPC

; Simplified versions of z88dk's NMOS-safe helpers.  They preserve IFF2 in a
; carry bit on the temporary stack word, then restore it after the ROM call.
    defs $7400 - ASMPC
asm_z80_push_di:
    ex   (sp), hl
    push hl
    ld   a, i
    jp   pe, dispatch_push_enabled
    or   a
    jr   dispatch_push_save
dispatch_push_enabled:
    scf
dispatch_push_save:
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
    jr   nc, dispatch_pop_disabled
    call check_irq_registers
    ei
    ret
dispatch_pop_disabled:
    di
    ret

; Observe the exact enable boundary, not merely the values on public return.
; An IM1 handler may use IY as soon as EI's delay expires. Preserve the
; helper's AF/BC/DE/HL contract while checking both caller index registers.
check_irq_registers:
    push af
    push hl
    ld   a, (irq_restore_checks)
    inc  a
    ld   (irq_restore_checks), a
    push ix
    pop  hl
    ld   a, h
    cp   $13
    jr   nz, irq_register_fault
    ld   a, l
    cp   $57
    jr   nz, irq_register_fault
    push iy
    pop  hl
    ld   a, h
    cp   $24
    jr   nz, irq_register_fault
    ld   a, l
    cp   $68
    jr   z, irq_registers_done
irq_register_fault:
    ld   a, 1
    ld   (irq_restore_fault), a
irq_registers_done:
    pop  hl
    pop  af
    ret

    defs $7500 - ASMPC
dispatch_status: defb 0
irq_restore_fault: defb 0
irq_restore_checks: defb 0
trampoline:     defb 0
cart_mapped:    defb 0
hlcall_count:   defb 0
ixcall_count:   defb 0
pagein_count:   defb 0
pageout_count:  defb 0
direct_count:   defb 0
seen_hl:        defw 0
seen_ix:        defw 0
seen_mount_ix:  defw 0
seen_mount_slot: defb 0
sp_before:      defw 0
sp_after:       defw 0
result_hl:      defw 0
paged_hl_flags: defw 0
paged_ix_flags: defw 0
held_hl_flags:  defw 0
held_ix_flags:  defw 0
paged_hl_af:    defw 0
paged_ix_af:    defw 0
held_hl_af:     defw 0
held_ix_af:     defw 0

dispatch_done:
    jr   dispatch_done
