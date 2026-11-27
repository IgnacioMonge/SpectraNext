#include "spxf_members.h"

int16_t spxf_readdir(uint8_t dir, char *name256) SPXN_CALLEE
{
    uint8_t flags;

    if (!name256) return SPXN_EINVAL;
    if (!spxf_private_has_kind(dir, HANDLE_DIR)) return SPXF_EBADF;
    spxn_regs.a = dir;
    spxn_regs.de = (uint16_t)(uintptr_t)name256;
    flags = spxn_rom_hlcall(ROM_READDIR);
    if (spxf_private_rom_failed(flags)) {
        /* The ROM's EOF errno is 0x21. Classify it from returned A now;
           spxn_rom_error() is shared by unrelated ROM calls. */
        if (spxn_regs.a == ROM_ERR_EOF) return SPXF_EOF;
        return SPXN_EROM;
    }
    return SPXN_OK;
}
