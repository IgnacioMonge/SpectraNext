/* Optional Spectranext VFS mount management.
 *
 * This surface only creates and removes mount-slot bindings. It does not
 * select a slot or perform file I/O; use spxf_select_slot() and spxf_* for
 * those operations. Strings and the descriptor remain caller-owned and must
 * live in Spectrum RAM ($4000+).
 */

#ifndef SPXMOUNT_H
#define SPXMOUNT_H

#include <stdint.h>

#include "spxn.h"

/* Exact ten-byte VFS MOUNT structure: five little-endian Z80 pointers. Empty
   optional fields use an empty NUL-terminated string, never NULL. */
struct spxmount_spec {
    const char *protocol;
    const char *host;
    const char *path;
    const char *user;
    const char *password;
};

/* Bind protocol://host/path to slot 0..3. Unknown protocols return
   SPXN_ENOTSUP; a recognized protocol that cannot mount returns SPXN_EROM. */
int16_t spxmount_mount(uint8_t slot,
                       const struct spxmount_spec *spec) SPXN_CALLEE;

/* Remove a slot binding. Close its files/directories before calling. */
int16_t spxmount_unmount(uint8_t slot) SPXN_FASTCALL;

#endif
