#include "spxf.h"
#include "spxn_rom.h"

extern void spxf_space_dispatch(void);

int16_t spxf_space(uint8_t slot, uint8_t counter, uint32_t *kib) SPXN_CALLEE
{
    uint8_t flags;
    if (slot >= 4 || counter > SPXF_SPACE_FREE || !kib) return SPXN_EINVAL;
    spxn_regs.a = slot;
    spxn_regs.bc = counter == SPXF_SPACE_FREE ? ROM_FREE : ROM_SIZE;
    flags = spxn_rom_hlcall((uint16_t)(uintptr_t)spxf_space_dispatch);
    if (flags & ROM_ZERO) return SPXN_ENOTSUP;
    if (flags & ROM_CARRY) return SPXN_EROM;
    *kib = ((uint32_t)spxn_regs.de << 16) | spxn_regs.hl;
    return SPXN_OK;
}
