#include "spxmatch_members.h"

SPXMATCH_PRIVATE uint8_t spxmatch_private_set_page_a(uint8_t page)
{
    if (!spxn_rom_held) return 1u;
    spxn_regs.a = page;
    return (uint8_t)(spxn_rom_hlcall(ROM_SETPAGEA) & ROM_CARRY);
}
