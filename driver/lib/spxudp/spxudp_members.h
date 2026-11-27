#ifndef SPXUDP_MEMBERS_H
#define SPXUDP_MEMBERS_H

#include "../../spxudp.h"

#include "../../spxn_rom.h"

typedef char spxudp_endpoint_must_be_8_bytes[
    sizeof(struct spxudp_endpoint) == 8u ? 1 : -1
];

#ifdef SPXUDP_AGGREGATE
#define SPXUDP_PRIVATE static
#else
#define SPXUDP_PRIVATE
#endif

SPXUDP_PRIVATE int16_t spxudp_private_datagram_io(struct spxudp_socket *socket, void *buffer,
                           uint16_t length, struct spxudp_endpoint *endpoint,
                           uint16_t rom_call, uint8_t receive);

#endif
