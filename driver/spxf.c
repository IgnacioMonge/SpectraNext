/* Spectranext storage backend — parameter marshalling and handle care.
 *
 * Thin on purpose: the ROM does the filesystem work, and everything here
 * exists because the register conventions are not uniform (docs/storage.md)
 * and because handles have to be tracked to be closed.
 */

#include "spxf.h"
#include "spxn_rom.h"

#define MAX_OPEN 4          /* the cart's budget, files and dirs together */

uint8_t spxf_stat_buf[24];

static uint8_t open_fds[MAX_OPEN];
static uint8_t open_count;

static uint8_t rom_failed(uint8_t flags)
{
    return (uint8_t)(flags & ROM_CARRY);
}

static void remember(uint8_t fd)
{
    if (open_count < MAX_OPEN) open_fds[open_count++] = fd;
}

static int16_t forget(uint8_t fd)
{
    uint8_t i;

    for (i = 0; i < open_count; i++) {
        if (open_fds[i] == fd) {
            open_fds[i] = open_fds[open_count - 1];
            open_count--;
            return SPXN_OK;
        }
    }
    return SPXF_EBADF;
}

uint8_t spxf_open_count(void)
{
    return open_count;
}

int16_t spxf_open_raw(const char *path, uint16_t de) SPXN_CALLEE
{
    uint8_t fd;

    /* Refuse before the ROM does, so the caller gets a reason rather
       than a generic carry. */
    if (open_count >= MAX_OPEN) return SPXF_EMAXOPEN;

    spxn_regs.hl = (uint16_t)(uintptr_t)path;
    spxn_regs.de = de;
    if (rom_failed(spxn_rom_ixcall(ROM_OPEN))) return SPXN_EROM;

    fd = spxn_regs.a;
    remember(fd);
    return (int16_t)fd;
}

int16_t spxf_open(const char *path, uint16_t flags, uint16_t mode) SPXN_CALLEE
{
    /* D is the flags byte and E the mode byte. */
    return spxf_open_raw(path, (uint16_t)(((flags & 0xFFu) << 8) | (mode & 0xFFu)));
}

int16_t spxf_read(uint8_t fd, void *buf, uint16_t max) SPXN_CALLEE
{
    spxn_regs.a = fd;
    spxn_regs.de = (uint16_t)(uintptr_t)buf;    /* READ takes DE */
    spxn_regs.bc = max;
    if (rom_failed(spxn_rom_hlcall(ROM_READ))) return SPXN_EROM;
    return (int16_t)spxn_regs.bc;
}

int16_t spxf_write(uint8_t fd, const void *buf, uint16_t len) SPXN_CALLEE
{
    spxn_regs.a = fd;
    spxn_regs.hl = (uint16_t)(uintptr_t)buf;    /* WRITE takes HL, not DE */
    spxn_regs.bc = len;
    if (rom_failed(spxn_rom_ixcall(ROM_WRITE))) return SPXN_EROM;
    return (int16_t)spxn_regs.bc;
}

int16_t spxf_close(uint8_t fd) SPXN_FASTCALL
{
    int16_t known = forget(fd);

    spxn_regs.a = fd;
    /* A failed close still forgets the handle: it is unusable either way
       and reusing it would be worse than leaking it. */
    if (rom_failed(spxn_rom_hlcall(ROM_VCLOSE))) return SPXN_EROM;
    return known;
}

void spxf_close_all(void)
{
    while (open_count) {
        uint8_t fd = open_fds[open_count - 1];
        open_count--;
        spxn_regs.a = fd;
        (void)spxn_rom_hlcall(ROM_VCLOSE);
    }
}

int16_t spxf_unlink(const char *path) SPXN_FASTCALL
{
    spxn_regs.hl = (uint16_t)(uintptr_t)path;
    if (rom_failed(spxn_rom_ixcall(ROM_UNLINK))) return SPXN_EROM;
    return SPXN_OK;
}

int16_t spxf_commit(const char *path) SPXN_FASTCALL
{
    spxn_regs.hl = (uint16_t)(uintptr_t)path;
    spxn_regs.de = SPXF_COMMIT;
    if (rom_failed(spxn_rom_ixcall(ROM_CHMOD))) return SPXN_EROM;
    return SPXN_OK;
}

int16_t spxf_stat(const char *path, struct spxf_stat *out) SPXN_CALLEE
{
    /* include/stat.inc: mode 0, uid 2, gid 4, size 6, atime 10,
       mtime 14, ctime 18. Not static-hidden, so a host test can play the
       ROM's part and write into it. */
    uint8_t i;

    for (i = 0; i < sizeof spxf_stat_buf; i++) spxf_stat_buf[i] = 0;

    spxn_regs.hl = (uint16_t)(uintptr_t)path;
    spxn_regs.de = (uint16_t)(uintptr_t)spxf_stat_buf;
    if (rom_failed(spxn_rom_ixcall(ROM_STAT))) return SPXN_EROM;

    out->mode = (uint16_t)(spxf_stat_buf[0] | (spxf_stat_buf[1] << 8));
    out->size = (uint32_t)spxf_stat_buf[6] | ((uint32_t)spxf_stat_buf[7] << 8) |
                ((uint32_t)spxf_stat_buf[8] << 16) | ((uint32_t)spxf_stat_buf[9] << 24);
    out->mtime = (uint32_t)spxf_stat_buf[14] | ((uint32_t)spxf_stat_buf[15] << 8) |
                 ((uint32_t)spxf_stat_buf[16] << 16) | ((uint32_t)spxf_stat_buf[17] << 24);
    return SPXN_OK;
}
