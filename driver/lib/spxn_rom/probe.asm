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

IFNDEF SPXN_AGGREGATE
defc SPXN_LIB_MEMBER = 1
INCLUDE "common.inc"
ENDIF
spxn_ctrlreg_probe_locked:
IFDEF SPXN_LIB_MEMBER
PUBLIC spxn_ctrlreg_probe_locked
ENDIF
    ld   bc, CTRLREG
    in   a, (c)
    and  $F8                ; low three readback bits report the border
    ld   d, a               ; writable control state for the fallback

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
