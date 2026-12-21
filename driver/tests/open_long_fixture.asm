; Call the compiled long OPEN through the vendor's Z80 dispatcher and module.
SECTION code_user
ORG $6000
EXTERN _spxf_open_long
EXTERN _spxn_rom_error
PUBLIC boot, done, submit, wait, alloc, result, wire, _spxinfo_has_beta2
boot:
    ld sp,$ff00
    ld hl,$01a4                 ; mode, flags, path: callee pops all three
    push hl
    ld hl,1
    push hl
    ld hl,$7000
    push hl
    call _spxf_open_long
    ld (result),hl
    call _spxn_rom_error
    ld a,l
    ld (result+2),a
done: halt
_spxinfo_has_beta2:
    ld l,1
    ret
submit:                         ; A = controller operation
    ld (wire),a
    push hl
    push de
    push bc
    ld hl,$1000
    ld de,wire+1
    ld bc,$300
    ldir
    pop bc
    pop de
    pop hl
    ret
wait:                           ; the controller answers with handle 5
    ld a,5
    ld ($1004),a
    xor a
    ret
alloc:                          ; RESALLOC returns the descriptor slot in L
    ld hl,$0005
    or a
    ret
result: defs 3
wire: defs $301
