; Dedicated channel-1 engine mailbox. The ROM's channel-0 op 6 binds the
; payload: input[128], output[128], argv[256], signed error at offset $200.
; Channel 1 uses $2C00, command $2FFC, status $2FFD (FF busy, 0 success).
; No controller command is polled in a loop. String copies stop at NUL.

SECTION code_user
PUBLIC _spxengine_async_rom
PUBLIC _spxengine_async_detect, spxengine_async_layout
EXTERN _spxn_regs
EXTERN _spxn_rom_detect
EXTERN asm_z80_push_di
EXTERN asm_z80_pop_ei
IFDEF SPXN_ROM_HELD
EXTERN _spxn_rom_held
ENDIF

; A held burst already owns mapping: the CTRLREG detector would page it out.
_spxengine_async_detect:
IFDEF SPXN_ROM_HELD
    ld   a, (_spxn_rom_held)
    or   a
    jp   z, _spxn_rom_detect
    ld   hl, 1
    ret
ELSE
    jp   _spxn_rom_detect
ENDIF

; int16_t spxengine_async_rom(uint8_t submit) __z88dk_fastcall
_spxengine_async_rom:
    call asm_z80_push_di
    push iy
    push ix
    ld   a, l
    push af
IFDEF SPXN_ROM_HELD
    ld   a, (_spxn_rom_held)
    or   a
    jr   nz, async_mapped
ENDIF
    call $3FF9
async_mapped:
    ld   a, $48
    call $3E87              ; PUSHPAGEB: displaced page lives on stack
    ; Probe only on the first use. CRC16-CCITT of the op-6 vector, its entire
    ; marshaller/error body, and submit/status helper binds all used offsets.
    ; 1.4-5217bab9, 1.4-32d4e8c5, 1.5-540277fd and 1.6-5fa04408: $E466.
    ; Dual-channel support is separately verified in their RP2350 tasks.
    ld   a, (spxengine_async_layout)
    or   a
    jr   nz, async_layout_ready
    ld   de, $FFFF
    ld   hl, $2046
    ld   c, 5
    call async_crc
    ld   hl, $216B
    ld   c, $2B
    call async_crc
    ld   hl, $21AD
    ld   c, $13
    call async_crc
    ld   a, d
    cp   $E4
    jr   nz, async_unsupported
    ld   a, e
    cp   $66
    jr   nz, async_unsupported
    ld   a, 1
    ld   (spxengine_async_layout), a
async_layout_ready:
    ; Saved AF lies below PUSHPAGEB's displaced-page word. Read through IX
    ; without disturbing the matched ROM stack frame.
    ld   ix, 0
    add  ix, sp
    ld   a, (ix+3)
    or   a
    jr   z, async_poll
    ld   a, ($2FFD)
    cp   $FF
    jr   z, async_busy
    ld   hl, (_spxn_regs + 5)
    ld   de, $2C00
    call async_copy
    ld   hl, (_spxn_regs + 3)
    ld   de, $2C80
    call async_copy
    ld   hl, (_spxn_regs + 1)
    ld   de, $2D00
    call async_copy
    ld   a, $FF
    ld   ($2FFD), a         ; status before command (immediate replies safe)
    ld   a, 6
    ld   ($2FFC), a
    ld   hl, 0
    jr   async_return
async_poll:
    ld   a, ($2FFD)
    cp   $FF
    ld   hl, 0
    jr   z, async_return
    or   a
    inc  hl
    jr   z, async_return
    ld   a, ($2E00)
    ld   l, a
    ld   h, 1
    jr   async_return
async_busy:
    ld   hl, -2            ; SPXN_EBADSTATE
    jr   async_return
async_unsupported:
    ld   hl, -4            ; SPXN_ENOTSUP
async_return:
    call $3E8A             ; POPPAGEB, preserving HL
    pop  af                ; saved submit selector, no longer needed
IFDEF SPXN_ROM_HELD
    ld   a, (_spxn_rom_held)
    or   a
    jr   nz, async_still_mapped
ENDIF
    call $007C
async_still_mapped:
    pop  ix
    pop  iy
    call asm_z80_pop_ei
    ret
async_copy:
    ld   a, (hl)
    ld   (de), a
    inc  hl
    inc  de
    or   a
    jr   nz, async_copy
    ret

; DE accumulates CRC, HL reads exactly C bytes; no controller wait.
async_crc:
    ld   a, (hl)
    inc  hl
    xor  d
    ld   d, a
    ld   b, 8
async_crc_bit:
    sla  e
    rl   d
    jr   nc, async_crc_next
    ld   a, d
    xor  $10
    ld   d, a
    ld   a, e
    xor  $21
    ld   e, a
async_crc_next:
    djnz async_crc_bit
    dec  c
    jr   nz, async_crc
    ret

SECTION bss_user
spxengine_async_layout:
    defs 1
