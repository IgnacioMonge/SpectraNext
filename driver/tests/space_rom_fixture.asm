; A minimal mounted provider for the public capacity ABI. The Python runner
; also loads real OTA flash and substitutes just the mailbox and page I/O.
SECTION code_user
ORG 0
    defs $0D68-ASMPC
    ex (sp),hl
    push de
    push af
    ld de,$3F97
    add a,e
    ld e,a
    ld a,(de)
    and a
    jr nz,mounted
    pop af
    pop de
    pop hl
    ld a,$23
    scf
    ret
    defs $0D95-ASMPC
mounted:
    pop af
    ld ($1006),a
    ld a,l                ; low byte of return PC from the public vector
    cp $C0
    ld a,$14
    jr z,counter_ready
    inc a
counter_ready:
    call record_command
    pop de
    pop hl
    ld hl,($1300)
    ld de,($1302)
    or a
    ret
    defs $3E87-ASMPC
    jp push_provider
    jp pop_provider
    defs $3EBD-ASMPC
    call $0D68
    call $0D68
    defs $6000-ASMPC
EXTERN _spxf_space_dispatch
boot:
    ld sp,$FF00
    ld a,(slot)
    ld bc,(vector)
    call _spxf_space_dispatch
    ld (result_lo),hl
    ld (result_hi),de
    push af
    pop hl
    ld (result_af),hl
done:
    halt
slot:       defb 2
vector:     defw $3EBD
command:    defb 0
result_lo:  defw 0
result_hi:  defw 0
result_af:  defw 0
record_command:
    ld (command),a
    ret

; Exercise the provider lookup with TNFS on a nonstandard page. Each call
; must leave the original Page B header visible after inspection.
EXTERN _spxn_rom_tnfs_path
PUBLIC _spxn_regs
PUBLIC _spxn_rom_ixcall
provider_boot:
    ld sp,$FF00
    ld hl,provider_name
    call _spxn_rom_tnfs_path
    ld (result_lo),hl
    jp done
provider_name: defs 16
_spxn_regs: defs 7
_spxn_rom_ixcall:
    push hl
    pop ix
    ld hl,(_spxn_regs+5)
    call provider_jump
    ld (_spxn_regs+5),hl
    ret
provider_jump:
    jp (ix)
push_provider:
    pop de
    ld hl,($2000)
    push hl
    push de
    ld hl,$FAAA
    cp $6A                      ; placed here by the fixture's mount table
    jr z,provider_header
    ld hl,$3DAA
provider_header:
    ld ($2000),hl
    ret
pop_provider:
    pop de
    pop bc
    push de
    ld ($2000),bc
    ret

; For OTA runs, execute the ROM's real PUSHPAGEB and POPPAGEB. Only the
; SETPAGEB port is modeled here, using module headers from that OTA.
provider_set_page:
    ld ($3F07),a
    push hl
    ld hl,(provider_tnfs_header)
    cp $6A
    jr z,provider_set_header
    ld hl,(provider_xfs_header)
    cp $0B
    jr z,provider_set_header
    ld hl,$5958                 ; initial page's "XY" sentinel
provider_set_header:
    ld ($2000),hl
    pop hl
    ret
provider_tnfs_header: defw 0
provider_xfs_header: defw 0
