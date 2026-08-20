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
    if (flags & ROM_CARRY) return SPXN_EROM;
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
