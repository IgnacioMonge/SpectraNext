#include "spxf_members.h"

int16_t spxf_select_slot(uint8_t slot) SPXN_FASTCALL
{
    if (slot >= 4) return SPXN_EINVAL;
    spxn_regs.a = slot;
    if (spxf_private_rom_failed(spxn_rom_hlcall(ROM_SETMOUNTPOINT))) return SPXN_EROM;
    return SPXN_OK;
}
