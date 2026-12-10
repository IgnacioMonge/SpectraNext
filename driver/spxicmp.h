/* Optional IPv4 ICMP Echo service. Foreground only; all caller objects live
   in Spectrum RAM ($4000+). No resident socket or packet buffer. */
#ifndef SPXICMP_H
#define SPXICMP_H

#include "spxn.h"

#define SPXICMP_ETIMEOUT -23
#define SPXICMP_SCRATCH_SIZE 512u

struct spxicmp_result {
    uint16_t elapsed_ticks;
    uint16_t received_bytes;
    uint16_t ignored_packets;
};

struct spxicmp_request {
    const uint8_t *ip4be;
    uint8_t *scratch;
    uint16_t scratch_size;
    uint16_t identifier;
    uint16_t sequence;
    uint16_t timeout_ticks;
    struct spxicmp_result *out;
};

/* Consumer clock and cooperative wait. ticks() is a monotonic modulo-65536
   clock (normally Spectrum frames); idle() lets that clock advance and may
   service UI. Neither hook may enter this API or change its borrowed objects.
   The clock must not advance by 32768 ticks between observations. */
uint16_t spxicmp_ticks(void);
void spxicmp_idle(void);

/* Send one 16-byte Echo Request to one supplied IPv4 address. Requires the
   reviewed 2.0 or 2.1 firmware; older/unknown firmware returns SPXN_ENOTSUP before
   opening a socket. timeout_ticks is 1..32767. Scratch capacity must be at
   least SPXICMP_SCRATCH_SIZE and must be disjoint
   from the request, address and result. No DNS, scan or raw-packet API.

   The caller chooses identifier/sequence; use a fresh pair for each exchange
   to reject delayed replies. Source, checksum, ID, sequence and exact payload
   must match; unrelated packets are ignored within the original deadline.
   The reviewed raw ROM preserves datagram boundaries and discards an excess
   tail. Receive capacity is clamped to 2047; a truncated oversized packet
   cannot match this service's Echo Reply (at most 76 bytes with IPv4 options).
   out is cleared after argument validation, records elapsed/ignored values,
   and received_bytes is nonzero only after a matching reply. Returns SPXN_OK,
   SPXICMP_ETIMEOUT or SPXN_*; every successful SOCKET receives one CLOSE.
   A close failure turns success into SPXN_EROM; an earlier error takes
   precedence and its spxn_rom_error() byte is preserved across cleanup.
   Timeout bounds polling/waiting, not blocking ROM calls. No ISR/NMI use. */
int16_t spxicmp_ping(const struct spxicmp_request *request) SPXN_FASTCALL;

#endif
