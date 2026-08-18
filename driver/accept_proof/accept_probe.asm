; One-shot ROM ACCEPT discriminator. Linked only into accept-proof.tap.
;
; C supplies the exact public fd returned by production spxn_listen() and the
; hardware bank selected from a unique PRE SR=$14 snapshot. This helper never
; consults the unvalidated $3F14 fd map. Each wait iteration pages the cart out
; and restores IFF2; the cart is held in only for one short register burst.

SECTION code_user

PUBLIC _spxn_accept_probe
PUBLIC _spxn_probe_border
PUBLIC _spxn_accept_live_observed
PUBLIC _spxn_accept_call_site
PUBLIC _spxn_accept_returned

defc HLCALL     = $3FFA
defc PAGEIN     = $3FF9
defc PAGEOUT    = $007C
defc PUSHPAGEA  = $3E81
defc POPPAGEA   = $3E84
defc ROM_ACCEPT = $3E09
defc REGPAGE    = $40
defc BORDER     = $FE

defc TRACE_STAGE      = 4
defc TRACE_LISTEN_FD  = 5
defc TRACE_BANK_PAGE  = 6
defc TRACE_LIVE_IR    = 10
defc TRACE_LIVE_SR    = 11
defc TRACE_FLAGS      = 12
defc TRACE_RETURN_A   = 13
defc TRACE_INVALID    = 14
defc TRACE_STAGE_COPY = 15

defc STAGE_LIVE       = $05
defc STAGE_ENTERED    = $06
defc STAGE_RETURNED   = $07
defc INVALID_BANK     = $E5

; void spxn_probe_border(uint8_t colour) __z88dk_fastcall
_spxn_probe_border:
    ld   a, l
    out  (BORDER), a
    ret

; uint8_t spxn_accept_probe(uint8_t trace[16]) __z88dk_fastcall
;
; Yellow is reachable only after the selected bank was observed at SR=$17
; with IR.CON set. Green is reachable only after HLCALL ACCEPT returned.
_spxn_accept_probe:
    push iy
    push ix
    ld   (trace_ptr), hl
    ld   ix, (trace_ptr)

    ld   a, (ix+TRACE_LISTEN_FD)
    ld   (listener_fd), a
    ld   a, (ix+TRACE_BANK_PAGE)
    cp   $14
    jp   c, invalid_bank
    cp   $18
    jp   nc, invalid_bank
    ld   (listener_page), a

wait_live:
    ld   a, i                 ; P/V records caller IFF2
    di
    push af

    call PAGEIN
    ld   a, REGPAGE
    call PUSHPAGEA

    ld   a, (listener_page)
    ld   d, a
    ld   e, 3                 ; Sn_SR
    ld   a, (de)
    cp   $17                  ; ESTABLISHED only
    jr   nz, not_live
    ld   b, a                 ; preserve the observed SR
    ld   e, 2                 ; Sn_IR
    ld   a, (de)
    bit  0, a                 ; CON
    jr   z, not_live

_spxn_accept_live_observed:
    ld   ix, (trace_ptr)
    ld   (ix+TRACE_LIVE_IR), a
    ld   a, b
    ld   (ix+TRACE_LIVE_SR), a
    ld   a, STAGE_LIVE
    ld   (ix+TRACE_STAGE), a
    ld   (ix+TRACE_STAGE_COPY), a

    call POPPAGEA
    call PAGEOUT

    pop  af
    jp   po, live_interrupts_restored
    ei
live_interrupts_restored:
    ld   ix, (trace_ptr)
    ld   a, STAGE_ENTERED
    ld   (ix+TRACE_STAGE), a
    ld   (ix+TRACE_STAGE_COPY), a
    set  0, (ix+TRACE_FLAGS)
    ld   a, 6                 ; yellow: next ROM call is ACCEPT
    out  (BORDER), a
    ld   a, (listener_fd)
    ld   hl, ROM_ACCEPT
_spxn_accept_call_site:
    call HLCALL               ; the sole intentionally unsafe operation

    ld   (accept_a), a        ; LD and SET preserve carry from HLCALL
    ld   ix, (trace_ptr)
    set  1, (ix+TRACE_FLAGS)
    jr   nc, accept_carry_saved
    set  2, (ix+TRACE_FLAGS)
accept_carry_saved:
_spxn_accept_returned:
    ld   a, (accept_a)
    ld   (ix+TRACE_RETURN_A), a
    ld   a, STAGE_RETURNED
    ld   (ix+TRACE_STAGE), a
    ld   (ix+TRACE_STAGE_COPY), a
    ld   a, 4                 ; green: ACCEPT returned
    out  (BORDER), a
    xor  a
    ld   l, a
    ld   h, a
    pop  ix
    pop  iy
    ret

not_live:
    call POPPAGEA
    call PAGEOUT
    pop  af
    jp   po, wait_interrupts_restored
    ei
wait_interrupts_restored:
    jp   wait_live

invalid_bank:
    ld   a, INVALID_BANK
    ld   (ix+TRACE_STAGE), a
    ld   (ix+TRACE_INVALID), a
    ld   (ix+TRACE_STAGE_COPY), a
    ld   l, a
    ld   h, 0
    pop  ix
    pop  iy
    ret

SECTION bss_user

trace_ptr:
    defs 2
listener_fd:
    defs 1
listener_page:
    defs 1
accept_a:
    defs 1
