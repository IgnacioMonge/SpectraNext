/* Spectranext storage backend — public API.
 *
 * The file half of the jump table (docs/storage.md). Separate from the
 * comms driver on purpose: different handles, different namespace, and a
 * tree can want one without the other.
 *
 * Handles are 8-bit and live in A, exactly like socket fds, so they must
 * never be crossed: files close with VCLOSE, sockets with CLOSE.
 *
 * Every call returns with the cart paged out. Buffers must live in
 * Spectrum RAM ($4000+), never in the cart window $0000-$3FFF.
 * The consumer must establish spxn_detect() == 1 before its first spxf_*
 * call. This surface assumes the supported cart and does not detect per call.
 */

#ifndef SPXF_H
#define SPXF_H

#include <stdint.h>

#include "spxn.h"   /* SPXN_OK, SPXN_EROM, SPXN_ENOTSUP, calling macros */

#define SPXF_EMAXOPEN -10  /* the cart allows four handles at once */
#define SPXF_EBADF    -11  /* not a handle this backend handed out */
#define SPXF_EOF      -12  /* READDIR reached the end of the directory */
#define SPXF_STAT_FIXED_SIZE 22u
/* Fixed numeric prefix plus one maximum 255-byte ROM string and its NUL. */
#define SPXF_STAT_RAW_SIZE (SPXF_STAT_FIXED_SIZE + 256u)

#ifdef SPXF_MOUNT_PROFILE_1_6
/* Optional verified-XFS profile: link spxf_mount_profile.asm and pass the same
   define to C and ASM. Before init, or for every unrecognized identity, retain
   the conservative mount primer. init verifies the module header, page-mapping
   helper, and the four jump-table-dispatched XFS slot-saving prologues shared
   by 1.6, 2.0 and 2.1, with no controller-version dependency. Returns OK or
   ENOTSUP; restores page B, cart mapping, IX/IY and IFF. Reinitialize after
   any firmware change. */
int16_t spxf_mount_profile_init(void);
#endif

/* include/fcntl.inc */
#define SPXF_RDONLY  0x0001
#define SPXF_WRONLY  0x0002
#define SPXF_RDWR    0x0003
#define SPXF_ACCMODE 0x0003  /* mask compatible with the SDK's spdos.h */
#define SPXF_APPEND  0x0008
#define SPXF_CREAT   0x0100
#define SPXF_TRUNC   0x0200
#define SPXF_EXCL    0x0400

#define SPXF_SEEK_SET 0u
#define SPXF_SEEK_CUR 1u
#define SPXF_SEEK_END 2u

/* include/stat.inc: the bit that makes an XFS file survive power-off. */
#define SPXF_COMMIT  0x8000

struct spxf_stat {
    uint16_t mode;
    uint32_t size;
    uint32_t mtime;
};

/* Paths must fit the 255-byte ROM scan and have a nonempty name without a
   trailing ASCII space. OPEN, RENAME and atomic replace allow 127 name bytes,
   COMMIT allows 253 on XFS. Native OPEN, RENAME and COMMIT retain the
   255-byte total on positively identified TNFS mounts. An accepted 0:..3:
   source prefix is outside the XFS name.
   Invalid paths return SPXN_EINVAL before filesystem dispatch.
   Returns a file descriptor (0..255) or a negative error. Hardware binds
   the complete POSIX flags word to DE and the mode word to BC. */
int16_t spxf_open(const char *path, uint16_t flags, uint16_t mode) SPXN_CALLEE;

/* DE reaches the ROM exactly as given; BC is zero. Kept for proof code. */
int16_t spxf_open_raw(const char *path, uint16_t de) SPXN_CALLEE;

/* OPEN for names up to 507 bytes, such as a signed URL on an HTTP(S) mount.
   Pass the absolute URL, with the mount's own scheme, to have it used
   unchanged; the controller normalizes other names and limits them to 255.
   path is writable RAM with four spare bytes after its NUL
   (SPXF_LONG_PATH_SIZE holds any case). The call edits it and restores it
   before returning. Names over 127 bytes contain no spaces and need a
   reviewed 2.0 or 2.1 build, else SPXN_ENOTSUP. Shorter names and TNFS
   mounts follow spxf_open(). The archive links this call only when used;
   direct-source builds define SPXF_ENABLE_LONG_OPEN and add spxinfo.c. */
#define SPXF_LONG_NAME_MAX 507u
#define SPXF_LONG_PATH_SIZE (2u + SPXF_LONG_NAME_MAX + 4u + 1u)
int16_t spxf_open_long(char *path, uint16_t flags, uint16_t mode) SPXN_CALLEE;

/* Both return the byte count, which may be short, or a negative error.
   spxf_read returns 0 at end of file (ROM carry with A = EOF $21) and for
   max == 0 without calling the ROM. */
int16_t spxf_read(uint8_t fd, void *buf, uint16_t max) SPXN_CALLEE;
int16_t spxf_write(uint8_t fd, const void *buf, uint16_t len) SPXN_CALLEE;

/* LSEEK uses the ROM's signed 32-bit DEHL offset. On success, position
   receives the resulting unsigned file position returned in DEHL. */
int16_t spxf_seek(uint8_t fd, int32_t offset, uint8_t whence,
                  uint32_t *position) SPXN_CALLEE;

/* Consumes the file handle even if the backend reports a close error. */
int16_t spxf_close(uint8_t fd) SPXN_FASTCALL;

/* Through firmware 1.5, XFS UNLINK, MKDIR, RMDIR and RENAME reuse the last
   mount. Each call runs OPENDIR/CLOSEDIR on the same path (RENAME: source) to
   point the XFS module at the right slot. On failure the carry is the
   result; A is the caller's page-A number, not an errno. */
int16_t spxf_unlink(const char *path) SPXN_FASTCALL;
int16_t spxf_mkdir(const char *path) SPXN_FASTCALL;
int16_t spxf_rmdir(const char *path) SPXN_FASTCALL;

/* Public RENAME vector, hardware-proven on the platform minimum firmware
   0.9-6fc153a3. The destination is not prefix-parsed: an N: prefix there
   returns SPXN_EINVAL. */
int16_t spxf_rename(const char *source, const char *destination) SPXN_CALLEE;

/* Moves a visible RAM file/directory into flash on local XFS. Older accepted
   firmware writes committed files in place; 1.1 can create a new RAM/USB
   replacement. Existence or a previous commit does not establish the layer
   of a later write. USB files are not copied to onboard flash by this call.
   Carry remains an error: EIO alone does not prove existing durability. */
int16_t spxf_commit(const char *path) SPXN_FASTCALL;

/* Write buf to temp, close, commit, verify, then RENAME temp over target.
   Success requires reopening target with the exact supplied length and bytes.
   A mismatching visible entry is unlinked once only after a successful rename
   and a confirmed absent temp. The newly visible target is verified again.
   Target is never truncated. OLD stays until NEW is durable. temp must be
   a distinct caller-owned path on the current slot. Both paths are validated
   before the initial best-effort UNLINK of temp. OPEN $0302 reports any
   error preparing the temporary. A failed rename leaves the committed temp
   for retry. A failure after rename can leave NEW published. Power loss
   inside a firmware mutation is outside this guarantee. */
int16_t spxf_replace_atomic(const char *target, const char *temp,
                            const void *buf, uint16_t len) SPXN_CALLEE;

/* Disabled by default: ROM STAT takes no destination capacity and its exact
   variable-output bound is not proven by the available primary sources.
   SPXF_ENABLE_STAT is reserved for the bounded target canary described in
   docs/storage.md; do not enable it in a production consumer before that. */
#ifdef SPXF_ENABLE_STAT
int16_t spxf_stat(const char *path, struct spxf_stat *out,
                  uint8_t *raw) SPXN_CALLEE;
#endif

/* READDIR returns one NUL-terminated filename, not an esxDOS dirent.
   The ROM may copy up to 255 characters, so name256 must address at least
   256 bytes. It returns SPXF_EOF at end of directory and SPXN_EROM for
   other ROM carry errors. On any carry, name256 contents are indeterminate;
   callers must not inspect the buffer. */
int16_t spxf_opendir(const char *path) SPXN_FASTCALL;
int16_t spxf_readdir(uint8_t dir, char *name256) SPXN_CALLEE;
/* An opaque position from this open directory. Restore it on the same
   handle, while the directory is unchanged. On ROM error discard the cookie
   supplied to telldir. Keep the four bytes in Spectrum RAM. */
struct spxf_dirpos { uint8_t bytes[4]; };
int16_t spxf_telldir(uint8_t dir, struct spxf_dirpos *pos) SPXN_CALLEE;
int16_t spxf_seekdir(uint8_t dir, const struct spxf_dirpos *pos) SPXN_CALLEE;
int16_t spxf_closedir(uint8_t dir) SPXN_FASTCALL;

/* Select the mount used by subsequent path lookups; no implicit slot. */
int16_t spxf_select_slot(uint8_t slot) SPXN_FASTCALL;

#define SPXF_SPACE_TOTAL 0u
#define SPXF_SPACE_FREE  1u
/* Read the selected capacity counter for slot 0..3 in KiB. Zero is valid.
   An unrecognized slot-based ROM ABI returns SPXN_ENOTSUP before dispatch.
   Provider errors return SPXN_EROM with the raw error in spxn_rom_error().
   The output is written only on success. Direct builds add spxf_space.c
   and spxf_space_rom.asm when using this operation. */
int16_t spxf_space(uint8_t slot, uint8_t counter, uint32_t *kib) SPXN_CALLEE;

/* How many handles this backend currently holds open. */
uint8_t spxf_open_count(void);

/* Closes every handle it handed out. For a clean exit, since the cart
   does not close them when a program returns to BASIC. */
void spxf_close_all(void);

#endif
