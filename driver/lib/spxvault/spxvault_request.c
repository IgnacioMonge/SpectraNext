#include "spxvault_members.h"

int16_t spxvault_request(const char *name, const char *description, void *out,
                         uint16_t capacity) SPXN_CALLEE
{
    const char *descriptor[2];
    if (!spxvault_private_string(name, SPXVAULT_NAME_MAX) ||
        !spxvault_private_string(description, SPXVAULT_DESCRIPTION_MAX) ||
        !spxvault_private_range(out, capacity)) return SPXVAULT_INVALID;
    descriptor[0] = description;
    descriptor[1] = name;
    spxn_regs.a = 0x9Fu;
    spxn_regs.hl = (uint16_t)(uintptr_t)descriptor;
    spxn_regs.de = (uint16_t)(uintptr_t)out;
    spxn_regs.bc = capacity;
    return spxvault_private_call();
}
