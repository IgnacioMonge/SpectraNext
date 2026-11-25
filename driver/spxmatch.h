/* Optional Spectranext matchmaking: register a stream socket in the
   firmware lobby through the controller mailbox, without the firmware menu
   (docs/driver.md, docs/firmware-1.2.md). */

#ifndef SPXMATCH_H
#define SPXMATCH_H

#include <stdint.h>

#include "spxn.h"

/* Mailbox commands and MATCH actions (firmware 1.2). */
#define SPXMATCH_CMD_MATCH       16u
#define SPXMATCH_CMD_GET_PEER    17u
#define SPXMATCH_CMD_CONNECT     18u
#define SPXMATCH_CMD_SET_NAME    19u
#define SPXMATCH_CMD_CODE        20u  /* host: generated joining code */
#define SPXMATCH_POLL             0u  /* MATCH: start, or refresh and poll */
#define SPXMATCH_CANCEL           1u
#define SPXMATCH_LEAVE            2u  /* MATCH: leave a connected match */
#define SPXMATCH_CODE_OFF         0u  /* CODE: public again */
#define SPXMATCH_CODE_ON          1u  /* CODE: the controller generates one */

/* Snapshot stages: 0 preparing, 1 waiting, 2 connecting, then these. */
#define SPXMATCH_STAGE_CONNECTED  3u
#define SPXMATCH_STAGE_CANCELLED  4u
#define SPXMATCH_STAGE_ERROR      5u

#define SPXMATCH_BUSY        0x0100  /* spxmatch_status(): reply pending */
#define SPXMATCH_NAME_MAX       23u  /* SET_NAME printable ASCII, no NUL */
#define SPXMATCH_MAX_PEERS       9u

/* Compact view of the controller snapshot. count is the highest occupied
   slot plus one, not a dense count. Empty device means an unused slot.
   code is your own generated joining code after CODE action 1 (empty while
   public); it lasts for that lobby registration only. */
struct spxmatch_snapshot {
    uint8_t stage;
    uint8_t count;
    uint16_t revision;
    char device[65];
    char name[24];
    uint8_t requires_code;
    char code[6];
};

/* Every call reads cartridge memory directly ($1800..$1FFF in page A and
   $3F00..$3FFF), so the caller must hold the cartridge mapped: a
   SPXN_ROM_HELD burst with spxn_rom_held set, interrupts disabled. Pointers
   lie outside Page B ($2000..$2FFF). The module keeps no state; one mailbox
   command is outstanding at a time. spxmatch.c needs a SPXN_ROM_HELD build
   of spxn_rom.asm to link; with spxn_rom_held clear its reads return
   SPXN_EROM (spxmatch_socket_index: SPXN_EBADSTATE) without touching memory.

   SPXMATCH_CHANNEL1 and spxengine_async reserve the same channel and are
   rejected together at link time (duplicate spxn_channel1_owner symbol).
   Mailbox exclusion (default channel 0; SPXMATCH_CHANNEL1 avoids it):
   requests return without waiting, and the controller's channel-0
   mailbox has no busy check. While spxmatch_status() reports
   SPXMATCH_BUSY, issue no other controller call: no SPECTRANEXT ($3EF0)
   operation (spxn_status, spxinfo, spxwifi, spxengine), no spxn_resolve()
   (GETHOSTBYNAME is controller op 5) and no XFS file read (op 8). Such a call
   returns when the match command completes, takes its reply as its own, and
   the controller then overwrites that reply. */

/* From the driver's CLOSED state (else SPXN_EBADSTATE before any ROM call),
   resolve service_host (such as "demoapp1@match.spx") into ip4be, then open
   a stream socket without ROM CONNECT and make it the driver's connected
   stream. Returns its hardware socket index 0..3 for the mailbox requests,
   or SPXN_*. A socket table entry outside $14..$17 closes the socket and
   returns SPXN_EPROTO. spxn_close() releases the socket. Do not use
   spxn_send()/spxn_recv() on it before spxmatch_status() reports
   SPXMATCH_STAGE_CONNECTED. */
int16_t spxmatch_open(const char *service_host, uint8_t *ip4be) SPXN_CALLEE;

/* Return the current driver's stream hardware index 0..3, including a
   guest's stream opened by ROM CONNECT. SPXN_EBADSTATE if closed/listening,
   SPXN_EPROTO for an invalid socket-table entry. No ROM call or state change;
   cartridge mapping requirements above still apply. This does not determine
   whether the stream belongs to MATCH: the caller owns that distinction. */
int16_t spxmatch_socket_index(void);

/* Issue one mailbox command for socket: text goes to the request's text
   field, truncated to SPXMATCH_NAME_MAX characters; NULL sends it empty.
   SPXN_EBADSTATE while the previous command is still busy, SPXN_EROM if page
   A cannot be mapped. Page A is restored on every path. */
int16_t spxmatch_send(uint8_t socket, uint8_t command, uint8_t action,
                      const char *text) SPXN_CALLEE;

/* Poll the outstanding command without blocking: SPXMATCH_BUSY, the
   snapshot stage once done, or SPXN_EROM on a controller failure or when
   page A cannot be mapped. Page A is restored on every path. */
int16_t spxmatch_status(void);

/* GET_PEER or CONNECT using the revision that produced the displayed slot.
   code is the joining code CONNECT sends for a peer whose requires_code is
   set (NULL or empty for public peers; GET_PEER ignores it). Same mapping,
   busy and page-restoration contract as spxmatch_send(). */
int16_t spxmatch_select(uint8_t socket, uint8_t command, uint8_t index,
                        uint16_t revision, const char *code) SPXN_CALLEE;

/* Copy a completed MATCH/GET_PEER/CONNECT snapshot, omitting service and
   error strings. Returns stage, BUSY, or SPXN_*; output is untouched on
   mailbox/map failure. Strings are bounded and terminated, invalid stage
   or count returns EPROTO. Never read a SET_NAME reply with this function. */
int16_t spxmatch_read(struct spxmatch_snapshot *out) SPXN_CALLEE;

#endif
