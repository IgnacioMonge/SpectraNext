/* Proof-only CTRLREG and W5100 register diagnostics. */

#ifndef SPXN_ROM_DIAG_H
#define SPXN_ROM_DIAG_H

#include <stdint.h>

#include "spxn.h"

uint16_t spxn_rom_probe(void);
void spxn_rom_dump(uint8_t *out) SPXN_FASTCALL;

#endif
