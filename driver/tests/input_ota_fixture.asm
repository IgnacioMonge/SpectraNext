; Execute the vendor's Z80 handler with just the RP2350 submit routine modeled.
SECTION code_user
ORG $6000
boot:
    ld sp,$ff00
    ld ix,(handler)
    ld hl,output
    call dispatch
    ld (error),a
    ld a,0
    adc a,0
    ld (carry),a
done: halt
dispatch: jp (ix)
submit:
    ld (command),a
    ld a,($2800)
    ld (action),a
    ld hl,reply
    ld de,$2800
    ld bc,8
    ldir
    ld a,(failure)
    or a
    ret
handler: defw 0
command: defb 0
action: defb 0
carry: defb 0
error: defb 0
failure: defb 0
reply: defb 3,72,$e1,$34,$34,$12,$78,$56
output: defs 33
