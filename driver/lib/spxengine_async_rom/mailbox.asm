; Selector bit 0 submits; bit 1 selects channel 0 (otherwise channel 1).

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
EXTERN spxengine_async_layout
ENDIF
_spxengine_async_rom:
PUBLIC _spxengine_async_rom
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
    ld   a, ($2051)         ; op-22 vector: try its fingerprint first
    cp   22
    jr   z, async_beta2_probe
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
    jr   nz, async_beta2_probe
    ld   a, e
    cp   $66
    jr   nz, async_beta2_probe
    ld   a, 1
    jr   async_save_layout
async_beta2_probe:
    ; 2.0-79607872: op-22 vector, full marshaller/bounded string copier,
    ; and command/status helper. The 100 bytes have CRC16-CCITT $FEC8.
    ld   de, $FFFF
    ld   hl, $2050
    ld   c, 5
    call async_crc
    ld   hl, $21A0
    ld   c, $4C
    call async_crc
    ld   hl, $2203
    ld   c, $13
    call async_crc
    ld   a, d
    cp   $FE
    jp   nz, async_unsupported
    ld   a, e
    cp   $C8
    jp   nz, async_unsupported
    ld   a, 2
async_save_layout:
    ld   (spxengine_async_layout), a
async_layout_ready:
    ; Saved AF lies below PUSHPAGEB's displaced-page word. Read through IX
    ; without disturbing the matched ROM stack frame.
    ld   ix, 0
    add  ix, sp
    ld   a, (ix+3)
    ld   iy, $2C00
    ld   ix, $2FFC
    bit  1, a
    jr   z, async_channel_selected
    ld   iy, $2800
    ld   ix, $2FFE
async_channel_selected:
    bit  0, a
    jp   z, async_poll
    ld   a, (ix+1)
    cp   $FF
    jp   z, async_busy
    ld   hl, (_spxn_regs + 5)
    push iy
    pop  de
    ld   bc, 128
    ld   a, (spxengine_async_layout)
    cp   2
    jr   nz, async_input_bound
    ld   bc, 512
async_input_bound:
    call async_copy
    jp   c, async_invalid
    ld   hl, (_spxn_regs + 3)
    push iy
    pop  de
    ld   a, (spxengine_async_layout)
    cp   2
    jr   z, async_extended_output
    set  7, e
    jr   async_output_ready
async_extended_output:
    inc  d
    inc  d
async_output_ready:
    ld   bc, 128
    call async_copy
    jp   c, async_invalid
    ld   hl, (_spxn_regs + 1)
    push iy
    pop  de
    inc  d
    ld   a, (spxengine_async_layout)
    cp   2
    jr   nz, async_operation_ready
    inc  d
    set  7, e
async_operation_ready:
    ld   bc, 256
    call async_copy
    jr   c, async_invalid
    ld   a, $FF
    ld   (ix+1), a          ; status before command (immediate replies safe)
    ld   a, 6
    ld   hl, spxengine_async_layout
    bit  1, (hl)
    jr   z, async_command_ready
    ld   a, 22
async_command_ready:
    ld   (ix+0), a
    ld   hl, 0
    jr   async_return
async_poll:
    ld   a, (ix+1)
    cp   $FF
    ld   hl, 0
    jr   z, async_return
    or   a
    inc  hl
    jr   z, async_return
    push iy
    pop  de
    inc  d
    inc  d
    ld   a, (spxengine_async_layout)
    cp   2
    jr   nz, async_error_ready
    inc  d
    set  7, e
async_error_ready:
    ld   a, (de)
    ld   l, a
    ld   h, 1
    jr   async_return
async_busy:
    ld   hl, -2            ; SPXN_EBADSTATE
    jr   async_return
async_invalid:
    ld   hl, -6            ; SPXN_EINVAL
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
    ld   a, h
    cp   $40
    ret  c
async_copy_loop:
    ld   a, (hl)
    ld   (de), a
    or   a
    ret  z
    inc  hl
    inc  de
    dec  bc
    ld   a, b
    or   c
    jr   z, async_copy_invalid
    ld   a, h
    or   l
    jr   nz, async_copy_loop
async_copy_invalid:
    scf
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
