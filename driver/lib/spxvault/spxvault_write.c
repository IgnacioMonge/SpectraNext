#include "spxvault_members.h"

int16_t spxvault_write(const char *name, const void *source, uint16_t length) SPXN_CALLEE
{
    if (!spxvault_private_string(name, SPXVAULT_NAME_MAX) ||
        !spxvault_private_range(source, length)) return SPXVAULT_INVALID;
    spxn_regs.a = 26u;
    spxn_regs.hl = (uint16_t)(uintptr_t)name;
    spxn_regs.de = (uint16_t)(uintptr_t)source;
    spxn_regs.bc = length;
    return spxvault_private_call();
}
