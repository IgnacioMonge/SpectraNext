#ifndef SPXN_ACCEPT_LOGIC_H
#define SPXN_ACCEPT_LOGIC_H

#include <stdint.h>

#define SPXN_ACCEPT_DUMP_SIZE 21
#define SPXN_ACCEPT_BANK_COUNT 4
#define SPXN_ACCEPT_LISTEN_SR 0x14

/* Returns the number of banks in LISTEN. bank_page is $14..$17 only when
   exactly one bank matches; otherwise it is $FF. Pure and host-testable. */
uint8_t spxn_accept_find_listener(
    const uint8_t dump[SPXN_ACCEPT_DUMP_SIZE], uint8_t *bank_page
);

#endif
