#include "spxmount_members.h"

/* The XFS module ($3D, page 0B $2050) answers MODULECALL function $FF with the
   URI of a slot it owns: A = C = slot, DE -> 128 bytes. IXCALL reaches
   MODULECALL with HL as the module/function selector. */
int16_t spxmount_info(uint8_t slot, char *uri128) SPXN_CALLEE
{
    if (slot >= 4u || !uri128) return SPXN_EINVAL;
    spxn_regs.a = slot;
    spxn_regs.bc = slot;
    spxn_regs.de = (uint16_t)(uintptr_t)uri128;
    spxn_regs.hl = 0x3DFFu;
    if (spxn_rom_ixcall(ROM_MODULECALL) & ROM_CARRY) return SPXN_EROM;
    uri128[SPXMOUNT_URI_MAX - 1u] = '\0';
    return SPXN_OK;
}
