/* Optional bulk loader: an installed file straight into cartridge SRAM pages
   through SPECTRANEXT operation 8, with no VFS handle and no Z80 copy. */

#ifndef SPXLOAD_H
#define SPXLOAD_H

#include <stdint.h>

#include "spxn.h"

#define SPXLOAD_PATH_MAX   128u   /* request path field, NUL included */
#define SPXLOAD_PAGE_FIRST 0xC0u  /* cartridge SRAM pages op 8 accepts */
#define SPXLOAD_PAGE_END   0xE0u  /* one past the last ($DF) */
#define SPXLOAD_PAGE_SIZE  0x1000u

/* Copy up to length bytes of path, from byte offset, into SRAM starting at
   page_offset in page and continuing through the following pages (at most to
   the end of $DF). *loaded receives the byte count, short at end of file.

   path is an absolute local XFS path ("/..."): the controller reads its RAM
   XFS (xfs://ram/) only, never HTTP(S) or TNFS mounts. The caller must own
   every page the span touches (RESERVEPAGE): the controller does not check
   ownership. Map a loaded page with SETPAGEA/PUSHPAGEA to use it. The call
   blocks with interrupts disabled until the controller finishes, and it uses
   the channel-0 mailbox (see spxmatch.h for the exclusion rule). Returns
   SPXN_OK, SPXN_EINVAL for a bad path or span, SPXN_ENOTSUP without a
   Spectranext, or SPXN_EROM. */
int16_t spxload_pages(const char *path, uint32_t offset, uint8_t page,
                      uint16_t page_offset, uint32_t length,
                      uint32_t *loaded) SPXN_CALLEE;

#endif
