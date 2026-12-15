; Run one SDCC call against the production spxn_rom.asm bridge. The host
; supplies the stack frame, private state, jump table and scripted replies.

SECTION code_user
ORG $6000

PUBLIC _spxn_send_idle
PUBLIC _mock_detect
EXTERN _spxn_rom_held

test_start:
    di
    ld sp, $F000
    ld ix, $1357
    ld iy, $2468
    ld hl, (test_entry)
    push hl
    ld hl, $1234              ; fastcall port for spxn_listen
    ld a, (_spxn_rom_held)
    or a
    jp nz, test_call
    ei
test_call:
    ret

test_return:
    ld (test_result), hl
    ld (test_sp), sp
    ld (test_ix), ix
    ld (test_iy), iy
    ld a, i
    jp po, test_done
    ld a, 1
    ld (test_iff), a
test_done:
    halt

; The normal bridge calls $3FFA. Held dispatch reaches the same table
; without the trampoline. Both paths must arrive with identical registers.
mock_hlcall:
    push af
    ld a, (paged_calls)
    inc a
    ld (paged_calls), a
    pop af
    jp (hl)

mock_rom:
    call record
    ld hl, (replies)
    ld c, (hl)
    inc hl
    ld b, (hl)
    inc hl
    push bc
    ld c, (hl)
    inc hl
    ld b, (hl)
    inc hl
    ld (replies), hl
    ld de, $CAFE
    ld hl, $FACE
    ld ix, $AAAA
    ld iy, $BBBB
    pop af
    ret

; Synthetic entries in the same trace show the order of detection and
; idle callbacks. Neither callback promises to preserve BC, DE or HL.
_mock_detect:
    ld hl, $0001
    call hook
    ld hl, (hardware)
    ret
_spxn_send_idle:
    ld hl, $0002
hook:
    xor a
    ld bc, 0
    ld de, 0
record:
    ld (event), hl
    ld (event + 2), a
    ld (event + 3), bc
    ld (event + 5), de
    ld hl, event
    ld de, (events)
    ld bc, 7
    ldir
    ld (events), de
    ret

test_entry:  defw 0
test_result: defw 0
test_sp:     defw 0
test_ix:     defw 0
test_iy:     defw 0
test_iff:    defb 0
paged_calls: defb 0
hardware:    defw 1
event:       defs 7
events:      defw $4000
replies:     defw $4800
