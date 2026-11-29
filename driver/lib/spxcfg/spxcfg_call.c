#include "spxcfg_members.h"

SPXCFG_PRIVATE int16_t spxcfg_private_call(uint16_t function)
{
    /* MODULECALL owns its paging, just like spxmount_info(). */
#ifdef SPXN_ROM_HELD
    if (spxn_rom_held) return SPXN_EBADSTATE;
#endif
    spxn_regs.hl = function;
    return spxn_rom_ixcall(ROM_MODULECALL) & ROM_CARRY ? SPXN_EROM : SPXN_OK;
}
