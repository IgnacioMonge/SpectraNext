#include "spxvault_members.h"

int16_t spxvault_exists(const char *name) SPXN_FASTCALL
{
    if (!spxvault_private_string(name, SPXVAULT_NAME_MAX)) return SPXVAULT_INVALID;
    spxn_regs.a = 29u;
    spxn_regs.hl = (uint16_t)(uintptr_t)name;
    spxn_regs.de = 0x4000u;
    spxn_regs.bc = 0;
    return spxvault_private_call();
}
