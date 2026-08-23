/* The only part of the backend that touches the ROM jump table.
 *
 * Everything above this line is ordinary C, so the driver's state
 * machine can be tested on a PC against a scripted ROM (tests/).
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
#define ROM_POLLFD         0x3E24
#define ROM_GETHOSTBYNAME  0x3E27  /* IXCALL */

/* VFS (docs/storage.md). The ones taking a pointer in HL must go
   through IXCALL, because HLCALL needs HL for the entry point. */
#define ROM_STAT           0x3EC3  /* IXCALL: HL path, DE result */
#define ROM_CHMOD          0x3EC6  /* IXCALL: HL path, DE mode */
#define ROM_READ           0x3EC9  /* HLCALL: A fd, DE buf, BC max */
#define ROM_WRITE          0x3ECC  /* IXCALL: A fd, HL buf, BC len */
#define ROM_VCLOSE         0x3ED2  /* HLCALL: A fd */
#define ROM_OPEN           0x3EB1  /* IXCALL: HL path, DE 16-bit flags on target */
#define ROM_UNLINK         0x3EB4  /* IXCALL: HL path */

#define SOCK_STREAM        0x01    /* include/sockdefs.inc */

/* Flags returned by the primitives. */
#define ROM_CARRY          0x01    /* the ROM reported an error */
#define ROM_ZERO           0x02    /* POLLFD: nothing ready */

struct spxn_regs {
    uint8_t  a;
    uint16_t bc;
    uint16_t de;
    uint16_t hl;
};

/* The assembly register block is seven packed bytes on the Z80 target.
   Host C uses its native alignment, so keep this assertion target-only. */
#ifndef SPXN_HOST
typedef char spxn_regs_must_be_7_bytes[(sizeof(struct spxn_regs) == 7) ? 1 : -1];
#endif

extern struct spxn_regs spxn_regs;

/* Internal diagnostic sink shared by the socket and VFS wrappers. */
void spxn_rom_error_set(uint8_t error);

/* Both page the cart in, call, and return with it paged out. IX and IY
   are preserved. A, BC, DE and HL are written back into spxn_regs. */
uint8_t spxn_rom_hlcall(uint16_t addr) SPXN_FASTCALL;
uint8_t spxn_rom_ixcall(uint16_t addr) SPXN_FASTCALL;

/* Cartridge probe on CTRLREG $033B (docs/cart.md): 1 Spectranext,
   0 classic Spectranet, -1 nothing. Restores the register and the caller's
   interrupt state using z88dk's NMOS-safe push_di/pop_ei pair. */
int16_t spxn_rom_detect(void);
uint16_t spxn_rom_probe(void);

/* Proof-only register snapshot: four sets of MR/CR/IR/SR followed by the
   five-byte fd map. Preserves the caller's interrupt state with the same
   NMOS-safe pair. */
void spxn_rom_dump(uint8_t *out) SPXN_FASTCALL;

#endif
