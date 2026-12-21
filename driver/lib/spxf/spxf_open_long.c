#include "spxf_members.h"
#include "../../spxinfo.h"
#include <string.h>

#define FIELD 128u            /* bytes ahead of the OPEN flags and mode words */
#define GAP 4u
#define LONG_FLAG 0x8000u     /* controller: more path follows the mode word */

/* The ROM copies the whole string into the mailbox, then stores flags and
   mode over bytes 128..131. A four-byte gap there puts the rest of the path
   where the controller expects it. */
int16_t spxf_open_long(char *path, uint16_t flags, uint16_t mode) SPXN_CALLEE
{
    char *tail;
    uint16_t length;
    uint8_t failed;

    if (!path) return SPXN_EINVAL;
    tail = path;
    if (path[0] >= '0' && path[0] <= '3' && path[1] == ':') tail += 2;
    length = (uint16_t)strlen(tail);
    if (length < FIELD || spxn_rom_tnfs_path(path))
        return spxf_private_open_words(path, flags, mode);
    /* Past 256 bytes the dispatcher trims spaces from the middle. */
    if (length > SPXF_LONG_NAME_MAX || strchr(tail, ' ')) return SPXN_EINVAL;
    if (!spxinfo_has_beta2()) return SPXN_ENOTSUP;
    if (spxf_private_open_count >= MAX_OPEN) return SPXF_EMAXOPEN;

    tail += FIELD;
    length -= FIELD - 1u;     /* what moves, with its NUL */
    memmove(tail + GAP, tail, length);
    memset(tail, '_', GAP);
    spxn_regs.hl = (uint16_t)(uintptr_t)path;
    spxn_regs.de = flags | LONG_FLAG;
    spxn_regs.bc = mode;
    failed = spxf_private_rom_failed(spxn_rom_ixcall(ROM_OPEN));
    memmove(tail, tail + GAP, length);
    if (failed) return SPXN_EROM;

    spxf_private_remember(spxn_regs.a, HANDLE_FILE);
    return (int16_t)spxn_regs.a;
}
