#include "spxf_members.h"

void spxf_close_all(void)
{
    while (spxf_private_open_count) {
        uint8_t handle = spxf_private_open_handles[spxf_private_open_count - 1];
        uint8_t kind = spxf_private_open_kinds[spxf_private_open_count - 1];
        spxf_private_open_count--;
        spxn_regs.a = handle;
        (void)spxn_rom_hlcall(kind == HANDLE_DIR ? ROM_CLOSEDIR : ROM_VCLOSE);
    }
}
