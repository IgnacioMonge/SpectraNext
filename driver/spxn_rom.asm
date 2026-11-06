; Jump-table primitives for the Spectranext comms backend.
;
; docs/sockets.md for the ABI, docs/memory.md for the trampolines.
; The cart is paged in by HLCALL/IXCALL and paged out on return, so no
; PAGEIN/PAGEOUT appears here.
;
; Define SPXN_ROM_HELD for a consumer that owns a PAGEIN/PAGEOUT window.  The
; define exports _spxn_rom_held; while it is non-zero the two bridges jump to
; the ROM entries directly and leave the cart mapped.  The caller must keep
; interrupts disabled from before PAGEIN until after PAGEOUT.  The default
; build keeps the original HLCALL/IXCALL paths and has no extra data or code.
;
; With z88dk's sdcc_iy library IX is SDCC's frame pointer and IY is reserved.
; The ROM promises neither, and IXCALL also consumes IX, so preserve both.

SECTION code_user

PUBLIC _spxn_rom_hlcall
PUBLIC _spxn_rom_ixcall
PUBLIC _spxn_rom_detect
PUBLIC _spxn_rom_error
PUBLIC _spxn_rom_error_clear
PUBLIC _spxn_rom_error_set
PUBLIC _spxn_rom_last_error
PUBLIC _spxn_regs
PUBLIC spxn_ctrlreg_probe_locked
IFDEF SPXN_ROM_HELD
IFDEF SPXN_ROM_HELD_EXTERNAL
EXTERN _spxn_rom_held
ELSE
PUBLIC _spxn_rom_held
ENDIF
ENDIF

EXTERN asm_z80_push_di
EXTERN asm_z80_pop_ei

defc HLCALL  = $3FFA
defc IXCALL  = $3FFD
defc CTRLREG = $033B

; uint8_t spxn_rom_hlcall(uint16_t addr) __z88dk_fastcall   ; HL = entry
;
; HL carries the entry point because that is what HLCALL jumps to, so no
; ROM call reached this way can take an argument in HL. The ones that do
; (GETHOSTBYNAME) go through IXCALL below.
;
; HLCALL/IXCALL page the cart over $0000-$3FFF, including the IM1 vector
; at $0038. Blocking entries (ACCEPT, RECV, CONNECT) may spin while paged
; in; an enabled interrupt then fetches cart flash instead of the ROM ISR.
; Disable interrupts around the trampoline and restore the caller's IFF.
_spxn_rom_hlcall:
    call asm_z80_push_di
    push iy
    push ix
IFDEF SPXN_ROM_HELD
    ld   a, (_spxn_rom_held)
    or   a
    jr   nz, rom_hlcall_held
ENDIF

    ld   a, (_spxn_regs)
    ld   bc, (_spxn_regs + 1)
    ld   de, (_spxn_regs + 3)

    call HLCALL
    jr   store

IFDEF SPXN_ROM_HELD
; The ROM is already mapped.  Push the common return address, restore DE
; after using it as the temporary pair, and jump to the HL-selected entry.
rom_hlcall_held:
    ld   a, (_spxn_regs)
    ld   bc, (_spxn_regs + 1)
    ld   de, store
    push de
    ld   de, (_spxn_regs + 3)
    jp   (hl)
ENDIF

; uint8_t spxn_rom_ixcall(uint16_t addr) __z88dk_fastcall   ; HL = entry
_spxn_rom_ixcall:
    call asm_z80_push_di
    push iy
    push ix
    ld   (target), hl
IFDEF SPXN_ROM_HELD
    ld   a, (_spxn_rom_held)
    or   a
    jr   nz, rom_ixcall_held
ENDIF

    ld   a, (_spxn_regs)
    ld   bc, (_spxn_regs + 1)
    ld   de, (_spxn_regs + 3)
    ld   hl, (_spxn_regs + 5)

    push hl                 ; the argument
    ld   hl, (target)
    push hl
    pop  ix                 ; IX = entry point
    pop  hl                 ; HL = the argument again
    call IXCALL
IFDEF SPXN_ROM_HELD
    jr   store
ENDIF

IFDEF SPXN_ROM_HELD
; The ROM is already mapped.  IX holds the selected entry and HL remains the
; ROM argument; push a return address without losing the register-block DE.
rom_ixcall_held:
    ld   ix, (target)
    ld   a, (_spxn_regs)
    ld   bc, (_spxn_regs + 1)
    ld   hl, (_spxn_regs + 5)
    ld   de, store
    push de
    ld   de, (_spxn_regs + 3)
    jp   (ix)
ENDIF

; Common tail: save what the ROM returned, then report its flags.
; Nothing between the call and the flag test may disturb F, and neither
; LD nor SET does.
store:
    push af                 ; ROM A+F
    ld   (_spxn_regs + 1), bc
    ld   (_spxn_regs + 3), de
    ld   (_spxn_regs + 5), hl
    pop  af
    ld   (_spxn_regs), a
    push af
    pop  bc                 ; B=ROM A, C=ROM F
    ; Saved indices are above the IFF word. Restore them while still DI:
    ; pop_ei can admit IM1 immediately on return, and IM1 needs caller IY.
    pop  ix
    pop  iy
    call asm_z80_pop_ei
    push bc
    pop  af                 ; ROM flags for the tests below
    jr   nc, no_rom_error
    ld   (last_error), a
no_rom_error:

    ld   l, 0
    jr   nc, no_carry
    set  0, l
no_carry:
    jr   nz, no_zero
    set  1, l
no_zero:
    ld   h, 0

    ret

; uint8_t spxn_rom_error(void)
_spxn_rom_error:
    ld   a, (last_error)
    ld   l, a
    ld   h, 0
    ret

; void spxn_rom_error_clear(void)
; Clear immediately before a diagnostic ROM call when the caller needs to
; distinguish that call's carry byte from an earlier failure.
_spxn_rom_error_clear:
    xor  a
    ld   (last_error), a
    ret

; Internal seam helper: restore a captured diagnostic after cleanup.
; void spxn_rom_error_set(uint8_t error) __z88dk_fastcall
_spxn_rom_error_set:
    ld   a, l
    ld   (last_error), a
    ret

; CTRLREG readback primitive shared with the proof-only diagnostics.
; Interrupts must already be disabled. Returns the two readbacks, masked to
; bit 7, in L then H. The Spectranext path mirrors the fixed SDK detector and
; leaves the final bit-7 write in place; restoring the original CTRLREG byte
; on that path pages the cartridge in.
;
; That final write also clears bit 3, the cart's programmable-trap enable.
; The ROM's virtual tape (%tapein) arms that trap on a 48K ROM address and
; leaves it armed for the whole session, and the trap fires on the address
; alone without checking paging. HLCALL pages cart flash over $0000-$3FFF, so
; an M1 fetch at the armed address inside the cart's own ROM takes an NMI
; whose return address does not match the one the trap handler expects, and
; the Spectranet menu appears instead of the call returning. Whether the
; collision happens depends only on where the firmware puts an instruction
; boundary, so it moves between firmware builds: 0.8-f15fefb8 is safe and
; 0.9-9b043466 is not. Detect gates every driver entry point, so clearing the
; bit here disarms the trap before the first paged call and keeps it clear.
spxn_ctrlreg_probe_locked:
    ld   bc, CTRLREG
    in   a, (c)
    ld   d, a               ; original

    and  $08                ; preserve only control bit 3
    out  (c), a
    in   a, (c)
    and  $80
    ld   e, a

    ld   a, $80             ; fixed SDK's final Spectranext state, and
                            ; bit 3 clear: see the trap note above
    out  (c), a
    in   a, (c)
    and  $80
    ld   h, a

    ld   l, e
    ld   a, e
    or   a
    jr   z, ctrlreg_restore
    ld   a, h
    or   a
    ret  z                  ; inverted pair: keep final write, as the SDK does
ctrlreg_restore:
    ld   a, d
    out  (c), a
    ret

; int16_t spxn_rom_detect(void)
;
; docs/cart.md: on Spectranext bit 7 of CTRLREG reads back inverted; on a
; classic Spectranet it reads back as written; with no cartridge it does
; neither. Preserve the caller's interrupt state around all CTRLREG writes.
_spxn_rom_detect:
    call asm_z80_push_di
    call spxn_ctrlreg_probe_locked

    ld   a, l
    or   a
    jr   z, detect_follows  ; first readback was 0
    ld   a, h               ; first was 1: Spectranext if second is 0
    or   a
    jr   nz, detect_absent
    ld   hl, 1
    jr   detect_finish

detect_follows:
    ld   a, h               ; first 0, second 1: reads back as written
    or   a
    jr   z, detect_absent
    ld   hl, 0
    jr   detect_finish

detect_absent:
    ld   hl, -1
detect_finish:
    call asm_z80_pop_ei
    ret

SECTION bss_user

_spxn_regs:
    defs 7                  ; a, bc, de, hl
target:
    defs 2
IFDEF SPXN_ROM_HELD
IFNDEF SPXN_ROM_HELD_EXTERNAL
_spxn_rom_held:
    defs 1
ENDIF
ENDIF
_spxn_rom_last_error:
last_error:
    defs 1
