; Jump-table primitives for the Spectranext comms backend.
;
; docs/sockets.md for the ABI, docs/memory.md for the trampolines.
; The cart is paged in by HLCALL/IXCALL and paged out on return, so no
; PAGEIN/PAGEOUT appears here.
;
; Define SPXN_ROM_HELD for a consumer that owns a PAGEIN/PAGEOUT window.  The
; define exports _spxn_rom_held; while it is non-zero the two bridges jump to
; the ROM entries directly and leave the cart mapped.  The caller must keep
; interrupts disabled from before PAGEIN until after PAGEOUT.  The default
; build keeps the original HLCALL/IXCALL paths and has no extra data or code.
;
; With z88dk's sdcc_iy library IX is SDCC's frame pointer and IY is reserved.
; The ROM promises neither, and IXCALL also consumes IX, so preserve both.

INCLUDE "lib/spxn_rom/common.inc"

PUBLIC _spxn_rom_hlcall
PUBLIC _spxn_rom_ixcall
PUBLIC _spxn_rom_detect
PUBLIC _spxn_rom_error
PUBLIC _spxn_rom_error_clear
PUBLIC _spxn_rom_error_set
PUBLIC _spxn_rom_last_error
PUBLIC _spxn_regs
PUBLIC spxn_ctrlreg_probe_locked
IFDEF SPXN_ROM_HELD
IFDEF SPXN_ROM_HELD_EXTERNAL
EXTERN _spxn_rom_held
ELSE
PUBLIC _spxn_rom_held
ENDIF
ENDIF

; uint8_t spxn_rom_hlcall(uint16_t addr) __z88dk_fastcall   ; HL = entry
; ASM callers also receive the ROM's AF unchanged; both bridges share this
; contract. L returns ROM F and H is zero. BC and DE remain clobbered.
;
; HL carries the entry point because that is what HLCALL jumps to, so no
; ROM call reached this way can take an argument in HL. The ones that do
; (GETHOSTBYNAME) go through IXCALL below.
;
; HLCALL/IXCALL page the cart over $0000-$3FFF, including the IM1 vector
; at $0038. Blocking entries (ACCEPT, RECV, CONNECT) may spin while paged
; in; an enabled interrupt then fetches cart flash instead of the ROM ISR.
; Disable interrupts around the trampoline and restore the caller's IFF.
IFNDEF SPXN_AGGREGATE
defc SPXN_AGGREGATE=1
ENDIF
INCLUDE "lib/spxn_rom/hlcall.asm"
INCLUDE "lib/spxn_rom/ixcall.asm"
INCLUDE "lib/spxn_rom/store.asm"
INCLUDE "lib/spxn_rom/error.asm"
INCLUDE "lib/spxn_rom/error_clear.asm"
INCLUDE "lib/spxn_rom/error_set.asm"
INCLUDE "lib/spxn_rom/tnfs_path.asm"
INCLUDE "lib/spxn_rom/probe.asm"
INCLUDE "lib/spxn_rom/detect.asm"
INCLUDE "lib/spxn_rom/regs.asm"
INCLUDE "lib/spxn_rom/held.asm"
INCLUDE "lib/spxn_rom/last_error.asm"
