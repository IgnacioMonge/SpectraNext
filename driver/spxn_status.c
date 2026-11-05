/* spxn_status() on its own. spxn.c includes this file, so default builds are
 * unchanged. A consumer that reads the controller state only on a cold path
 * builds spxn.c with SPXN_OMIT_STATUS and compiles this file there instead
 * (docs/driver.md). It needs no driver state, only the ROM register block.
 */

#include "spxn.h"
#include "spxn_rom.h"

int16_t spxn_status(struct spxn_status *out) SPXN_FASTCALL
{
    if (spxn_detect() != 1) return SPXN_ENOTSUP;

    spxn_regs.a = 0;                    /* controller status */
    spxn_regs.de = (uint16_t)(uintptr_t)out->ip4host;
    if (spxn_rom_ixcall(ROM_SPECTRANEXT) & ROM_CARRY) return SPXN_EROM;

    out->controller = (uint8_t)(spxn_regs.bc >> 8); /* B */
    out->wifi = (uint8_t)spxn_regs.bc;              /* C */
    return SPXN_OK;
}
