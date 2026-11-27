#include "spxn_members.h"

SPXN_PRIVATE void spxn_private_rom_close(uint8_t fd)
{
    spxn_regs.a = fd;
    /* A failed CLOSE still forgets the handle: it is unusable either
       way, and reusing it would be worse than leaking it. */
    (void)spxn_rom_hlcall(ROM_CLOSE);
}
