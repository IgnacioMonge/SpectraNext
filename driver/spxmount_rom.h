#ifndef SPXMOUNT_ROM_H
#define SPXMOUNT_ROM_H

#include <stdint.h>

#include "spxmount.h"

/* MOUNT is the one VFS call whose argument must be in IX. IXCALL therefore
   cannot invoke it: IXCALL itself consumes IX as the target address. This
   optional bridge pages in explicitly, calls ROM_MOUNT, and pages out. */
uint8_t spxmount_rom_mount(const struct spxmount_spec *spec) SPXN_FASTCALL;

#endif
