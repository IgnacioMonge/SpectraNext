; Console for the proof TAP.
;
; Port $043B is the cart's host console: one byte per OUT. In FuseX it
; lands on the emulator's own stdout, which is how a test run is checked
; without looking at the screen. On hardware it needs USB, which this
; workspace does not use, so screen output is the fallback there.
;
; docs/cart.md ("Stdout"), docs/toolchain.md.

SECTION code_user

PUBLIC _con_putc

; void con_putc(uint8_t c) __z88dk_fastcall   ; char in L
_con_putc:
    ld   a, l
    ld   bc, $043B
    out  (c), a
    ret
