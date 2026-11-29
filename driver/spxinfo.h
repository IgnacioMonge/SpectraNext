/* Optional Spectranext controller message/version/string surface.
   Compile spxinfo.c with SPXINFO_STRING_ONLY to emit only spxinfo_string();
   the default emits the full surface. Public declarations stay available. */

#ifndef SPXINFO_H
#define SPXINFO_H

#include <stdint.h>

#include "spxn.h"

#define SPXINFO_TEXT_SIZE 128u
#define SPXINFO_VERSION_SIZE 32u

struct spxinfo {
    uint8_t status;
    char text[SPXINFO_TEXT_SIZE];
};

/* Read operation 7's opaque text and result byte. Older controllers supplied
   an identity banner; firmware 1.1 supplies a queued message (possibly empty)
   and a pending flag in status. Reading may consume a message. The driver
   guarantees text[127] == '\0'. Use spxinfo_version() for firmware identity. */
int16_t spxinfo_read(struct spxinfo *out) SPXN_FASTCALL;

/* Read the firmware build version through SPECTRANEXT operation 15, such as
   "1.0-35711222". out holds SPXINFO_VERSION_SIZE bytes outside Page B and is
   NUL-terminated on success. Firmware older than 1.0 lacks the operation and
   reports carry; that returns SPXN_ENOTSUP with out[0] == '\0'. */
int16_t spxinfo_version(char *out) SPXN_FASTCALL;

/* True for the reviewed beta 2.0 ABI (build 79607872). Unknown revisions
   return zero so callers can select their stable fallback safely. */
uint8_t spxinfo_has_beta2(void);

/* String IDs for SPECTRANEXT operation 21 (firmware 1.2, SDK 0.1.4). Serials
   are up to 64 characters and names up to 23, but an empty name falls back to
   the serial, so every ID needs SPXINFO_STRING_SIZE bytes. Peer and initiator
   values exist only while the matchmaking stream is established; both
   endpoints receive the same initiator serial. */
#define SPXINFO_STRING_SERIAL            0u
#define SPXINFO_STRING_VERSION           1u
#define SPXINFO_STRING_MATCH_NAME        2u
#define SPXINFO_STRING_MATCH_PEER_SERIAL 3u
#define SPXINFO_STRING_MATCH_PEER_NAME   4u
#define SPXINFO_STRING_MATCH_INITIATOR   5u
#define SPXINFO_STRING_SIZE 65u

/* Read one controller string through SPECTRANEXT operation 21. capacity
   counts the NUL (1..255); out must be writable, outside Page B
   ($2000-$2FFF) and must not wrap the address space. On success out is
   NUL-terminated. A null out or zero capacity returns SPXN_EINVAL without a
   ROM call. Carry returns SPXN_EROM with out[0] == '\0': an unknown ID, a
   value that does not fit, a peer value without an established match, or
   firmware before 1.2, which lacks the operation. */
int16_t spxinfo_string(uint8_t id, char *out, uint8_t capacity) SPXN_CALLEE;

#endif
