#include "spxmount_members.h"

int16_t spxmount_unmount(uint8_t slot) SPXN_FASTCALL
{
    if (slot >= 4u) return SPXN_EINVAL;
    spxn_regs.a = slot;
    if (spxn_rom_hlcall(ROM_UMOUNT) & ROM_CARRY) return SPXN_EROM;
    return SPXN_OK;
}
