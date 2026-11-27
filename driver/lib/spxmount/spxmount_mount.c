#include "spxmount_members.h"

static uint8_t spec_valid(const struct spxmount_spec *spec)
{
    return (uint8_t)(spec && spec->protocol && spec->host && spec->path &&
                     spec->user && spec->password);
}

int16_t spxmount_mount(uint8_t slot,
                       const struct spxmount_spec *spec) SPXN_CALLEE
{
    uint8_t flags;

    if (slot >= 4u || !spec_valid(spec)) return SPXN_EINVAL;

    spxn_regs.a = slot;
    flags = spxmount_rom_mount(spec);
    if (flags & ROM_CARRY) {
        /* The page-0 dispatcher's own bytes, not module errno: $2B means no
           filesystem module claimed the protocol, $2A that the slot is
           already mounted. */
        if (spxn_rom_error() == 0x2Bu) return SPXN_ENOTSUP;
        if (spxn_rom_error() == 0x2Au) return SPXMOUNT_EBUSY;
        return SPXN_EROM;
    }
    if (flags & ROM_ZERO) return SPXN_ENOTSUP;
    return SPXN_OK;
}
