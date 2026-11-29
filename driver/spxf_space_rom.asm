; HLCALL runs this Spectrum-RAM routine with the cartridge mapped and DI.
; BC = SIZE or FREE, A = mount slot. 1.5 enters the path parser at $0D62;
; 1.6 and 2.0 call the A-indexed dispatcher at $0D68 and $0D8A.
SECTION code_user
PUBLIC _spxf_space_dispatch
_spxf_space_dispatch:
    push af
    push bc
    ld h,b
    ld l,c
    ld a,(hl)
    cp $CD              ; CALL nn, as opposed to a jump or inline code
    jr nz,space_unknown
    inc hl
    ld a,(hl)
    cp $68
    jr z,space_address
    cp $8A
    jr nz,space_unknown
space_address:
    ld e,a
    inc hl
    ld a,(hl)
    cp $0D
    jr nz,space_unknown
    ld d,a
    ex de,hl
    ld de,space_slot_entry
    ld b,space_signature_end-space_slot_entry
    call space_match
    jr nz,space_unknown
    pop hl
    pop af
    call space_jump
    ld b,0
    inc b               ; NZ marks dispatch. Preserve ROM carry, A and DEHL.
    ret
space_jump:
    jp (hl)
space_unknown:
    pop bc
    pop af
    xor a               ; Z, no carry: incompatible ABI, no ROM error
    ret

space_match:
    ld a,(de)
    cp (hl)
    ret nz
    inc de
    inc hl
    djnz space_match
    ret
space_slot_entry:       ; slot in A indexes the mounted-module table
    ex (sp),hl
    push de
    push af
    ld de,$3F97
    add a,e
    ld e,a
    ld a,(de)
    and a
    defb $20,$21        ; skip the unmounted-slot path
space_signature_end:
