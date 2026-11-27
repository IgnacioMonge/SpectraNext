#include "spxf_members.h"

SPXF_PRIVATE void spxf_private_prime_mount(const char *path)
{
#ifdef SPXF_MOUNT_PROFILE_1_6
    if (spxf_mount_profile_ready) return;
#endif
    spxn_regs.hl = (uint16_t)(uintptr_t)path;
    if (!spxf_private_rom_failed(spxn_rom_ixcall(ROM_OPENDIR)))
        (void)spxn_rom_hlcall(ROM_CLOSEDIR);
}
