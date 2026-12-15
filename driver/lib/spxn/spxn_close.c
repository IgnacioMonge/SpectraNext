#include "spxn_members.h"

void spxn_close(void) SPXN_IO_NAKED
{
#ifdef SPXN_USE_Z80_IO
    __asm
#ifndef SPXN_AGGREGATE
        GLOBAL spxn_close_a
#endif
        ld a, (_spxn_private_have_listen)
        or a
        jr z, spxn_close_stream
        ld a, (_spxn_private_listen_fd)
        call spxn_close_a
        xor a
        ld (_spxn_private_have_listen), a
    spxn_close_stream:
        call _spxn_internal_stream_fd
        call nc, spxn_close_a
        xor a
        ld (_spxn_private_poll_in), a
        ld (_spxn_private_state), a
        ret
    __endasm;
#else
    /* Listener first: closing any socket re-listens a deferred ($40)
       listener on the freed bank, which would only be closed again. */
    if (spxn_private_have_listen) {
        spxn_private_rom_close(spxn_private_listen_fd);
        spxn_private_have_listen = 0;
    }
    if (spxn_private_state >= ST_CONNECTED) spxn_private_rom_close(spxn_private_conn_fd);
    spxn_private_poll_in = 0;
    spxn_private_state = ST_CLOSED;
#endif
}
