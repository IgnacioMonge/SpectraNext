/* Spectranext DNS resolver.
 *
 * The public resolver is kept separate from the TCP state machine. The ROM
 * contact surface remains spxn_rom.asm; this file only prepares its register
 * block and preserves the existing public behavior.
 */

#include "spxn.h"
#include "spxn_rom.h"

int16_t spxn_resolve(const char *name, uint8_t *ip4be) SPXN_CALLEE
{
    uint8_t n = 0;

    /* Controller op 5 copies exactly 64 bytes: a longer name would reach
       the controller without its terminator. */
    while (name[n])
        if (++n > SPXN_HOST_MAX) return SPXN_EINVAL;
    if (spxn_rom_detect() != 1) return SPXN_ENOTSUP;

    spxn_regs.hl = (uint16_t)(uintptr_t)name;
    spxn_regs.de = (uint16_t)(uintptr_t)ip4be;
    if ((spxn_rom_ixcall(ROM_GETHOSTBYNAME) & ROM_CARRY) != 0u)
        return SPXN_EROM;
    return SPXN_OK;
}
