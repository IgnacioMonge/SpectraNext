/* Internal interface to the production ROM jump-table bridge.
 *
 * The C reference and optional Z80 TCP routines use the same bridge.
 * PC tests run the C state machine against a scripted ROM (tests/).
 *
 * Registers travel through one block instead of the C calling
 * convention: the ROM wants A, BC, DE and HL set in combinations no C
 * prototype expresses, and globals are the ABI-risk-free way to do it.
 */

#ifndef SPXN_ROM_H
#define SPXN_ROM_H

#include <stdint.h>
#include "spxn.h"

/* ROM entry points (include/spectranet.inc). */
#define ROM_SOCKET         0x3E00
#define ROM_CLOSE          0x3E03
#define ROM_LISTEN         0x3E06
#define ROM_ACCEPT         0x3E09
#define ROM_BIND           0x3E0C
#define ROM_CONNECT        0x3E0F
#define ROM_SEND           0x3E12
#define ROM_RECV           0x3E15
#define ROM_SENDTO         0x3E18  /* IXCALL */
#define ROM_RECVFROM       0x3E1B  /* IXCALL */
#define ROM_POLLFD         0x3E24
#define ROM_GETHOSTBYNAME  0x3E27  /* IXCALL */
#define ROM_SETPAGEA       0x3E33  /* HLCALL: A = page; writes the live byte at $3F06 */
#define ROM_SPECTRANEXT    0x3EF0  /* IXCALL: operation in A */

/* VFS (docs/storage.md). The ones taking a pointer in HL must go
   through IXCALL, because HLCALL needs HL for the entry point. */
#define ROM_MOUNT          0x3EA8  /* special: IX -> 10-byte mount struct */
#define ROM_UMOUNT         0x3EAB  /* HLCALL: A slot 0..3 */
#define ROM_OPENDIR        0x3EAE  /* IXCALL: HL path */
#define ROM_OPEN           0x3EB1  /* IXCALL: HL path, DE flags, BC mode */
#define ROM_UNLINK         0x3EB4  /* IXCALL: HL path */
#define ROM_MKDIR          0x3EB7  /* IXCALL: HL path */
#define ROM_RMDIR          0x3EBA  /* IXCALL: HL path */
#define ROM_SIZE           0x3EBD  /* slot ABI on reviewed beta only */
#define ROM_FREE           0x3EC0
#define ROM_STAT           0x3EC3  /* IXCALL: HL path, DE result */
#define ROM_CHMOD          0x3EC6  /* IXCALL: HL path, DE mode */
#define ROM_READ           0x3EC9  /* HLCALL: A fd, DE buf, BC max */
#define ROM_WRITE          0x3ECC  /* IXCALL: A fd, HL buf, BC len */
#define ROM_LSEEK          0x3ECF  /* IXCALL: A fd, C whence, DEHL offset */
#define ROM_VCLOSE         0x3ED2  /* HLCALL: A fd */
#define ROM_READDIR        0x3ED8  /* DE name buf, or DE=0 + IXCALL: HL cookie, C tell/seek */
#define ROM_CLOSEDIR       0x3EDB  /* HLCALL: A dir */
#define ROM_RENAME         0x3EE4  /* IXCALL: HL source, DE destination */
#define ROM_SETMOUNTPOINT  0x3EE7  /* HLCALL: A slot 0..3 */
#define ROM_MODULECALL     0x3FF8  /* IXCALL: HL = module ID << 8 | function */

#define SOCK_STREAM        0x01    /* include/sockdefs.inc */
#define SOCK_DGRAM         0x02    /* include/sockdefs.inc */

/* Flags returned by the primitives. */
#define ROM_CARRY          0x01    /* the ROM reported an error */
#define ROM_ZERO           0x40    /* POLLFD: nothing ready (Z80 F bit 6) */
#define ROM_ERR_ENOENT     0x02    /* include/errno.inc: no such file */
#define ROM_ERR_EIO        0x03    /* include/errno.inc: I/O error */
#define ROM_ERR_EOF        0x21    /* include/errno.inc: READDIR exhausted */

struct spxn_regs {
    uint8_t  a;
    uint16_t bc;
    uint16_t de;
    uint16_t hl;
};

#ifndef SPXN_HOST
#include <stddef.h>
typedef char spxn_regs_must_be_7_bytes[
    sizeof(struct spxn_regs) == 7u ? 1 : -1
];
typedef char spxn_regs_bc_must_start_at_1[
    offsetof(struct spxn_regs, bc) == 1u ? 1 : -1
];
typedef char spxn_regs_de_must_start_at_3[
    offsetof(struct spxn_regs, de) == 3u ? 1 : -1
];
typedef char spxn_regs_hl_must_start_at_5[
    offsetof(struct spxn_regs, hl) == 5u ? 1 : -1
];
#endif

extern struct spxn_regs spxn_regs;

/* Pass SPXN_ROM_HELD to the assembler (and C compiler when this declaration
   is needed). The caller must disable interrupts before PAGEIN and restore
   them only after PAGEOUT. A non-zero flag makes the bridges call mapped
   jump-table entries directly and leave paging ownership with that caller. */
#ifdef SPXN_ROM_HELD
extern uint8_t spxn_rom_held;
#endif

/* Both page the cart in, call, and return with it paged out. IX and IY
   are preserved. A, BC, DE and HL are written back into spxn_regs. The
   result is the ROM's raw F register: test it with ROM_CARRY and ROM_ZERO,
   never compare it whole. */
uint8_t spxn_rom_hlcall(uint16_t addr) SPXN_FASTCALL;
uint8_t spxn_rom_ixcall(uint16_t addr) SPXN_FASTCALL;

/* Identify the provider for an already validated source path without
   selecting a mount. Used only when a name exceeds an XFS field. */
uint8_t spxn_rom_tnfs_path(const char *source) SPXN_FASTCALL;

/* Cartridge probe on CTRLREG $033B (docs/cart.md): 1 Spectranext,
   0 classic Spectranet, -1 nothing. Preserves the SDK-compatible final
   CTRLREG write on a Spectranext match, restores the saved byte on other
   outcomes, and always restores the caller's interrupt state. */
int16_t spxn_rom_detect(void);

#endif
