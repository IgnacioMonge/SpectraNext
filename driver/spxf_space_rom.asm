; HLCALL runs this Spectrum-RAM routine with the cartridge mapped and DI.
; BC = SIZE or FREE, A = mount slot. 1.5 enters the path parser at $0D62;
; 1.6-5fa04408 calls the A-indexed mount dispatcher at $0D68 directly.
SECTION code_user
PUBLIC _spxf_space_dispatch
_spxf_space_dispatch:
    push af
    push bc
    ld h,b
    ld l,c
    ld de,space_signature
    ld b,3
    call space_match
    jr nz,space_unknown
    ld hl,$0D68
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
space_signature:
    call $0D68
space_slot_entry:       ; slot in A indexes the mounted-module table
    ex (sp),hl
    push de
    push af
    ld de,$3F97
    add a,e
    ld e,a
    ld a,(de)
    and a
    defb $20,$21        ; JR NZ,$0D95
space_signature_end:
