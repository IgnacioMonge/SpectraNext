; Synthetic XFS prerequisite layout for a fail-closed fingerprint gate.
; This is test code assembled from the documented instruction shapes.
SECTION code_user
ORG 0
    defs $2000-ASMPC
    defb $AA,$3D
    defs $201C-ASMPC
    jp unlink
    jp mkdir
    jp rmdir
    defs $204C-ASMPC
    jp rename
    defs $20AC-ASMPC
map_workspace:
    push hl
    ld a,($3F06)
    push af
    ld a,$49
    call $3E33
    pop af
    ld hl,$1005
    ld (hl),a
    pop hl
    or a
    ret
    defs $27DA-ASMPC
unlink:
    push hl
    push de
    push bc
    push af
    call map_workspace
    pop af
    ld ($1006),a
    ld de,$1008
    defs $2808-ASMPC
mkdir:
    push hl
    push de
    push bc
    push af
    call map_workspace
    pop af
    ld ($1006),a
    ld de,$1008
    defs $2836-ASMPC
rmdir:
    push hl
    push de
    push bc
    push af
    call map_workspace
    pop af
    ld ($1006),a
    ld de,$1008
    defs $2911-ASMPC
rename:
    push hl
    push de
    push bc
    push af
    call map_workspace
    pop af
    ld ($1006),a
    ld bc,$1008
    defs $3000-ASMPC
