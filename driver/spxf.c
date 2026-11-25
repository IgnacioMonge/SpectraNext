/* Spectranext storage backend — parameter marshalling and handle care.
 *
 * Thin on purpose: the ROM does the filesystem work, and everything here
 * exists because the register conventions are not uniform (docs/storage.md)
 * and because handles have to be tracked to be closed.
 */

#include "spxf.h"
#include "spxn_rom.h"
#ifdef SPXF_MOUNT_PROFILE_1_6
extern uint8_t spxf_mount_profile_ready;
#endif

#define MAX_OPEN 4          /* the cart's budget, files and dirs together */

typedef char spxf_stat_fixed_size_must_be_22[
    SPXF_STAT_FIXED_SIZE == 22u ? 1 : -1
];

enum handle_kind { HANDLE_FILE = 1, HANDLE_DIR = 2 };

static uint8_t open_handles[MAX_OPEN];
static uint8_t open_kinds[MAX_OPEN];
static uint8_t open_count;

static uint8_t rom_failed(uint8_t flags)
{
    return (uint8_t)(flags & ROM_CARRY);
}

/* Bound the ROM path and prevent its backwards trailing-space trim. */
static uint8_t path_bad(const char *path)
{
    uint8_t n = 0;

    if (!path || !path[0]) return 1u;
    while (path[n]) {
        if (n == 255u) return 1u;
        ++n;
    }
    return (uint8_t)(path[n - 1u] == ' ');
}

static void remember(uint8_t handle, uint8_t kind)
{
    if (open_count < MAX_OPEN) {
        open_handles[open_count] = handle;
        open_kinds[open_count] = kind;
        open_count++;
    }
}

static int16_t forget(uint8_t handle, uint8_t kind)
{
    uint8_t i;

    for (i = 0; i < open_count; i++) {
        if (open_handles[i] == handle && open_kinds[i] == kind) {
            open_handles[i] = open_handles[open_count - 1];
            open_kinds[i] = open_kinds[open_count - 1];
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

int16_t spxf_select_slot(uint8_t slot) SPXN_FASTCALL
{
    if (slot >= 4) return SPXN_EINVAL;
    spxn_regs.a = slot;
    if (rom_failed(spxn_rom_hlcall(ROM_SETMOUNTPOINT))) return SPXN_EROM;
    return SPXN_OK;
}

static int16_t open_words(const char *path, uint16_t flags, uint16_t mode)
{
    uint8_t fd;

    if (path_bad(path)) return SPXN_EINVAL;
    /* Refuse before the ROM does, so the caller gets a reason rather
       than a generic carry. */
    if (open_count >= MAX_OPEN) return SPXF_EMAXOPEN;

    spxn_regs.hl = (uint16_t)(uintptr_t)path;
    spxn_regs.de = flags;
    spxn_regs.bc = mode;
    if (rom_failed(spxn_rom_ixcall(ROM_OPEN))) return SPXN_EROM;

    fd = spxn_regs.a;
    remember(fd, HANDLE_FILE);
    return (int16_t)fd;
}

static uint8_t has_kind(uint8_t handle, uint8_t kind)
{
    uint8_t i;
    for (i = 0; i < open_count; i++)
        if (open_handles[i] == handle && open_kinds[i] == kind) return 1u;
    return 0;
}

int16_t spxf_open_raw(const char *path, uint16_t de) SPXN_CALLEE
{
    return open_words(path, de, 0);
}

int16_t spxf_open(const char *path, uint16_t flags, uint16_t mode) SPXN_CALLEE
{
    return open_words(path, flags, mode);
}

int16_t spxf_read(uint8_t fd, void *buf, uint16_t max) SPXN_CALLEE
{
    if (!buf || max > SPXN_MAX_IO_SIZE) return SPXN_EINVAL;
    if (!has_kind(fd, HANDLE_FILE)) return SPXF_EBADF;
    if (max == 0u) return 0;     /* XFS READ takes BC=0 as end of file */
    spxn_regs.a = fd;
    spxn_regs.de = (uint16_t)(uintptr_t)buf;    /* READ takes DE */
    spxn_regs.bc = max;
    if (rom_failed(spxn_rom_hlcall(ROM_READ))) {
        /* XFS reports end of file as carry with A = EOF ($21). */
        if (spxn_regs.a == ROM_ERR_EOF) return 0;
        return SPXN_EROM;
    }
    if (spxn_regs.bc > max) return SPXN_EPROTO;
    return (int16_t)spxn_regs.bc;
}

int16_t spxf_write(uint8_t fd, const void *buf, uint16_t len) SPXN_CALLEE
{
    if (!buf || len > SPXN_MAX_IO_SIZE) return SPXN_EINVAL;
    if (!has_kind(fd, HANDLE_FILE)) return SPXF_EBADF;
    spxn_regs.a = fd;
    spxn_regs.hl = (uint16_t)(uintptr_t)buf;    /* WRITE takes HL, not DE */
    spxn_regs.bc = len;
    if (rom_failed(spxn_rom_ixcall(ROM_WRITE))) return SPXN_EROM;
    if (spxn_regs.bc > len) return SPXN_EPROTO;
    return (int16_t)spxn_regs.bc;
}

int16_t spxf_seek(uint8_t fd, int32_t offset, uint8_t whence,
                  uint32_t *position) SPXN_CALLEE
{
    uint32_t bits;

    if (!position || whence > SPXF_SEEK_END) return SPXN_EINVAL;
    if (!has_kind(fd, HANDLE_FILE)) return SPXF_EBADF;

    bits = (uint32_t)offset;
    spxn_regs.a = fd;
    spxn_regs.bc = whence;                  /* C = whence, B = 0 */
    spxn_regs.de = (uint16_t)(bits >> 16);  /* signed offset, high word */
    spxn_regs.hl = (uint16_t)bits;          /* signed offset, low word */
    if (rom_failed(spxn_rom_ixcall(ROM_LSEEK))) return SPXN_EROM;

    *position = ((uint32_t)spxn_regs.de << 16) | spxn_regs.hl;
    return SPXN_OK;
}

int16_t spxf_close(uint8_t fd) SPXN_FASTCALL
{
    if (!has_kind(fd, HANDLE_FILE)) return SPXF_EBADF;
    (void)forget(fd, HANDLE_FILE);

    spxn_regs.a = fd;
    /* A failed close still forgets the handle: it is unusable either way
       and reusing it would be worse than leaking it. */
    if (rom_failed(spxn_rom_hlcall(ROM_VCLOSE))) return SPXN_EROM;
    return SPXN_OK;
}

void spxf_close_all(void)
{
    while (open_count) {
        uint8_t handle = open_handles[open_count - 1];
        uint8_t kind = open_kinds[open_count - 1];
        open_count--;
        spxn_regs.a = handle;
        (void)spxn_rom_hlcall(kind == HANDLE_DIR ? ROM_CLOSEDIR : ROM_VCLOSE);
    }
}

/* Through firmware 1.5, XFS UNLINK, MKDIR, RMDIR and RENAME reuse the mount
   of the previous XFS call (page 0B $27DA in 1.4). OPENDIR on the
   same path stores the slot before its command and writes no caller buffer;
   close the directory if it opened. */
static void prime_mount(const char *path)
{
#ifdef SPXF_MOUNT_PROFILE_1_6
    if (spxf_mount_profile_ready) return;
#endif
    spxn_regs.hl = (uint16_t)(uintptr_t)path;
    if (!rom_failed(spxn_rom_ixcall(ROM_OPENDIR)))
        (void)spxn_rom_hlcall(ROM_CLOSEDIR);
}

static int16_t path_ixcall(const char *path, uint16_t rom)
{
    if (path_bad(path)) return SPXN_EINVAL;
    prime_mount(path);
    spxn_regs.hl = (uint16_t)(uintptr_t)path;
    if (rom_failed(spxn_rom_ixcall(rom))) return SPXN_EROM;
    return SPXN_OK;
}

int16_t spxf_unlink(const char *path) SPXN_FASTCALL
{
    return path_ixcall(path, ROM_UNLINK);
}

int16_t spxf_mkdir(const char *path) SPXN_FASTCALL
{
    return path_ixcall(path, ROM_MKDIR);
}

int16_t spxf_rmdir(const char *path) SPXN_FASTCALL
{
    return path_ixcall(path, ROM_RMDIR);
}

int16_t spxf_rename(const char *source, const char *destination) SPXN_CALLEE
{
    /* RENAME does not parse an N: prefix on its destination. */
    if (path_bad(source) || path_bad(destination) || destination[1] == ':')
        return SPXN_EINVAL;
    prime_mount(source);
    spxn_regs.hl = (uint16_t)(uintptr_t)source;
    spxn_regs.de = (uint16_t)(uintptr_t)destination;
    if (rom_failed(spxn_rom_ixcall(ROM_RENAME))) return SPXN_EROM;
    return SPXN_OK;
}

int16_t spxf_commit(const char *path) SPXN_FASTCALL
{
    if (path_bad(path)) return SPXN_EINVAL;
    spxn_regs.hl = (uint16_t)(uintptr_t)path;
    spxn_regs.de = SPXF_COMMIT;
    if (rom_failed(spxn_rom_ixcall(ROM_CHMOD))) return SPXN_EROM;
    return SPXN_OK;
}

#ifdef SPXF_ENABLE_STAT
int16_t spxf_stat(const char *path, struct spxf_stat *out,
                  uint8_t *raw) SPXN_CALLEE
{
    /* include/stat.inc: mode 0, uid 2, gid 4, size 6, atime 10,
       mtime 14, ctime 18. Not static-hidden, so a host test can play the
       ROM's part and write into it. */
    uint8_t i;
    if (path_bad(path) || !out || !raw) return SPXN_EINVAL;

    for (i = 0; i < SPXF_STAT_FIXED_SIZE; i++) raw[i] = 0;

    spxn_regs.hl = (uint16_t)(uintptr_t)path;
    spxn_regs.de = (uint16_t)(uintptr_t)raw;
    if (rom_failed(spxn_rom_ixcall(ROM_STAT))) return SPXN_EROM;

    out->mode = (uint16_t)(raw[0] | (raw[1] << 8));
    out->size = (uint32_t)raw[6] | ((uint32_t)raw[7] << 8) |
                ((uint32_t)raw[8] << 16) | ((uint32_t)raw[9] << 24);
    out->mtime = (uint32_t)raw[14] | ((uint32_t)raw[15] << 8) |
                 ((uint32_t)raw[16] << 16) | ((uint32_t)raw[17] << 24);
    return SPXN_OK;
}
#endif

int16_t spxf_opendir(const char *path) SPXN_FASTCALL
{
    uint8_t dir;

    if (path_bad(path)) return SPXN_EINVAL;
    if (open_count >= MAX_OPEN) return SPXF_EMAXOPEN;
    spxn_regs.hl = (uint16_t)(uintptr_t)path;
    if (rom_failed(spxn_rom_ixcall(ROM_OPENDIR))) return SPXN_EROM;
    dir = spxn_regs.a;
    remember(dir, HANDLE_DIR);
    return (int16_t)dir;
}

int16_t spxf_readdir(uint8_t dir, char *name256) SPXN_CALLEE
{
    uint8_t flags;

    if (!name256) return SPXN_EINVAL;
    if (!has_kind(dir, HANDLE_DIR)) return SPXF_EBADF;
    spxn_regs.a = dir;
    spxn_regs.de = (uint16_t)(uintptr_t)name256;
    flags = spxn_rom_hlcall(ROM_READDIR);
    if (rom_failed(flags)) {
        /* The ROM's EOF errno is 0x21. Classify it from returned A now;
           spxn_rom_error() is shared by unrelated ROM calls. */
        if (spxn_regs.a == ROM_ERR_EOF) return SPXF_EOF;
        return SPXN_EROM;
    }
    return SPXN_OK;
}

int16_t spxf_closedir(uint8_t dir) SPXN_FASTCALL
{
    if (!has_kind(dir, HANDLE_DIR)) return SPXF_EBADF;
    (void)forget(dir, HANDLE_DIR);

    spxn_regs.a = dir;
    if (rom_failed(spxn_rom_hlcall(ROM_CLOSEDIR))) return SPXN_EROM;
    return SPXN_OK;
}
