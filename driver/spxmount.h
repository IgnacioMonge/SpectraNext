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
   optional fields use an empty NUL-terminated string, never NULL.
   On HTTPS with firmware 2.1, user is the HTTP Authorization scheme
   (1..63 token characters), password the ready-to-send credential
   (1..255 printable ASCII bytes). Firmware before 2.1 silently truncates
   user/password to 63 bytes and does not support arbitrary-scheme HTTPS
   authorization. Leave both empty for anonymous mounts. */
struct spxmount_spec {
    const char *protocol;
    const char *host;
    const char *path;
    const char *user;
    const char *password;
};

#define SPXMOUNT_EBUSY -13  /* the slot already holds a mount */

/* Bind protocol://host/path to slot 0..3. Unknown protocols return
   SPXN_ENOTSUP; an occupied slot returns SPXMOUNT_EBUSY; a recognized
   protocol that cannot mount returns SPXN_EROM. */
int16_t spxmount_mount(uint8_t slot,
                       const struct spxmount_spec *spec) SPXN_CALLEE;

/* Remove a slot binding. Close its files/directories before calling. */
int16_t spxmount_unmount(uint8_t slot) SPXN_FASTCALL;

#define SPXMOUNT_URI_MAX 128u

/* Copy the URI of a slot mounted by the XFS module (xfs://, http(s)://,
   sftp://) into uri128, NUL-terminated; for example check that slot 0 is
   xfs://ram/ before writing, or find the launch mount. Other modules' slots
   and empty slots return SPXN_EROM. uri128 lives in Spectrum RAM outside
   Page B. Not for use inside a SPXN_ROM_HELD burst: MODULECALL manages the
   cartridge mapping itself. */
int16_t spxmount_info(uint8_t slot, char *uri128) SPXN_CALLEE;

#endif
