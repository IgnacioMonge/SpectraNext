#include "spxn_members.h"

SPXN_PRIVATE void spxn_private_rom_close(uint8_t fd) SPXN_IO_NAKED
{
#ifdef SPXN_USE_Z80_IO
    (void)fd;
    __asm
#ifndef SPXN_AGGREGATE
        GLOBAL spxn_close_a
#endif
        ; Private C entry: one byte at SP+2, popped by the caller.
        ld hl, 2
        add hl, sp
        ld a, (hl)
    spxn_close_a:
        ld (_spxn_regs), a
        ld hl, ROM_CLOSE
        jp _spxn_rom_hlcall
    __endasm;
#else
    spxn_regs.a = fd;
    /* A failed CLOSE still forgets the handle: it is unusable either
       way, and reusing it would be worse than leaking it. */
    (void)spxn_rom_hlcall(ROM_CLOSE);
#endif
}
