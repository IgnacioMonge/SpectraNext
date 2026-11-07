#include "spxmount.h"
#include "spxmount_rom.h"
#include "spxn_rom.h"

#ifndef SPXN_HOST
#include <stddef.h>
typedef char spxmount_spec_must_be_10_bytes[
    sizeof(struct spxmount_spec) == 10u ? 1 : -1
];
typedef char spxmount_host_must_start_at_2[
    offsetof(struct spxmount_spec, host) == 2u ? 1 : -1
];
typedef char spxmount_path_must_start_at_4[
    offsetof(struct spxmount_spec, path) == 4u ? 1 : -1
];
typedef char spxmount_user_must_start_at_6[
    offsetof(struct spxmount_spec, user) == 6u ? 1 : -1
];
typedef char spxmount_password_must_start_at_8[
    offsetof(struct spxmount_spec, password) == 8u ? 1 : -1
];
#endif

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

int16_t spxmount_unmount(uint8_t slot) SPXN_FASTCALL
{
    if (slot >= 4u) return SPXN_EINVAL;
    spxn_regs.a = slot;
    if (spxn_rom_hlcall(ROM_UMOUNT) & ROM_CARRY) return SPXN_EROM;
    return SPXN_OK;
}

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
