#include "spxvault_members.h"

int16_t spxvault_read(const char *name, void *out, uint16_t capacity) SPXN_CALLEE
{
    if (!spxvault_private_string(name, SPXVAULT_NAME_MAX) ||
        !spxvault_private_range(out, capacity)) return SPXVAULT_INVALID;
    spxn_regs.a = 25u;
    spxn_regs.hl = (uint16_t)(uintptr_t)name;
    spxn_regs.de = (uint16_t)(uintptr_t)out;
    spxn_regs.bc = capacity;
    return spxvault_private_call();
}
