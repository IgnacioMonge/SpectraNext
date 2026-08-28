/* Standalone native XFS replace transaction. */

#include "spxf.h"
#include "spxn_rom.h"

static uint8_t same_cstr(const char *left, const char *right)
{
    while (*left == *right) {
        if (*left == '\0') return 1u;
        ++left;
        ++right;
    }
    return 0u;
}

int16_t spxf_replace_atomic(const char *target, const char *temp,
                            const void *buf, uint16_t len) SPXN_CALLEE
{
    const uint8_t *bytes;
    uint8_t flags;
    uint8_t fd;
    int16_t rc;
    uint16_t done;
    uint16_t want;

    if (!target || !temp || same_cstr(target, temp)) return SPXN_EINVAL;
    if (len > SPXN_MAX_IO_SIZE) return SPXN_EINVAL;
    if (len != 0u && !buf) return SPXN_EINVAL;

    bytes = (const uint8_t *)buf;
    spxn_rom_error_clear();
    spxn_regs.hl = (uint16_t)(uintptr_t)temp;
    flags = spxn_rom_ixcall(ROM_UNLINK);
    if ((flags & ROM_CARRY) && spxn_rom_error() != ROM_ERR_ENOENT)
        return SPXN_EROM;

    spxn_regs.hl = (uint16_t)(uintptr_t)temp;
    spxn_regs.de = SPXF_WRONLY | SPXF_CREAT | SPXF_TRUNC;
    spxn_regs.bc = 0u;
    flags = spxn_rom_ixcall(ROM_OPEN);
    if (flags & ROM_CARRY) return SPXN_EROM;
    fd = spxn_regs.a;

    done = 0u;
    while (done < len) {
        want = (uint16_t)(len - done);
        spxn_regs.a = fd;
        spxn_regs.hl = (uint16_t)(uintptr_t)(bytes + done);
        spxn_regs.bc = want;
        flags = spxn_rom_ixcall(ROM_WRITE);
        if (flags & ROM_CARRY) {
            rc = SPXN_EROM;
            goto discard_open;
        }
        if (spxn_regs.bc == 0u || spxn_regs.bc > want) {
            rc = SPXN_EPROTO;
            goto discard_open;
        }
        done = (uint16_t)(done + spxn_regs.bc);
    }

    spxn_regs.a = fd;
    flags = spxn_rom_hlcall(ROM_VCLOSE);
    if (flags & ROM_CARRY) {
        rc = SPXN_EROM;
        goto discard;
    }

    spxn_regs.hl = (uint16_t)(uintptr_t)temp;
    spxn_regs.de = SPXF_COMMIT;
    flags = spxn_rom_ixcall(ROM_CHMOD);
    if (flags & ROM_CARRY) {
        rc = SPXN_EROM;
        goto discard;
    }

    spxn_regs.hl = (uint16_t)(uintptr_t)temp;
    spxn_regs.de = (uint16_t)(uintptr_t)target;
    if (spxn_rom_ixcall(ROM_RENAME) & ROM_CARRY) return SPXN_EROM;
    return SPXN_OK;

discard_open:
    spxn_regs.a = fd;
    (void)spxn_rom_hlcall(ROM_VCLOSE);
discard:
    spxn_regs.hl = (uint16_t)(uintptr_t)temp;
    (void)spxn_rom_ixcall(ROM_UNLINK);
    return rc;
}
