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

extern struct spxn_regs spxn_regs;

/* Both page the cart in, call, and return with it paged out. IX and IY
   are preserved. A, BC, DE and HL are written back into spxn_regs. */
uint8_t spxn_rom_hlcall(uint16_t addr) SPXN_FASTCALL;
uint8_t spxn_rom_ixcall(uint16_t addr) SPXN_FASTCALL;

/* Cartridge probe on CTRLREG $033B (docs/cart.md): 1 Spectranext,
   0 classic Spectranet, -1 nothing. Restores the register. */
int16_t spxn_rom_detect(void);

#endif
