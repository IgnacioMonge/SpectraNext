#ifndef SPXN_MEMBERS_H
#define SPXN_MEMBERS_H

#include "../../spxn.h"
#include "../../spxn_internal.h"
#include "../../spxn_rom.h"

#define ST_CLOSED     0
#define ST_LISTENING  1
#define ST_CONNECTED  2
#define ST_SINGLE     3

#if defined(SPXN_Z80_IO) && !defined(SPXN_HOST)
#define SPXN_USE_Z80_IO
#define SPXN_IO_NAKED __naked
#else
#define SPXN_IO_NAKED
#endif

#ifdef SPXN_AGGREGATE
#define SPXN_PRIVATE static
#else
#define SPXN_PRIVATE
extern uint8_t spxn_private_state;
extern uint8_t spxn_private_listen_fd;
extern uint8_t spxn_private_conn_fd;
extern uint8_t spxn_private_have_listen;
extern uint8_t spxn_private_poll_in;
#endif

SPXN_PRIVATE void spxn_private_rom_close(uint8_t fd);
SPXN_PRIVATE int16_t spxn_private_rom_socket(uint8_t *fd, uint16_t selector);
SPXN_PRIVATE int16_t spxn_private_connect_stream(const uint8_t *ip4be, uint16_t port,
                              uint16_t selector);

#ifdef SPXN_AGGREGATE
static uint8_t spxn_private_rom_failed(uint8_t flags)
{
    return (uint8_t)(flags & ROM_CARRY);
}
#else
#define spxn_private_rom_failed(flags) ((uint8_t)((flags) & ROM_CARRY))
#endif

#endif
