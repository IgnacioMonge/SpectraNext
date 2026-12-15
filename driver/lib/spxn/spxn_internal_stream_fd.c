#include "spxn_members.h"

int16_t spxn_internal_stream_fd(void) SPXN_IO_NAKED
{
#ifdef SPXN_USE_Z80_IO
    __asm
        ; Also used by the Z80 callers below the C ABI. Carry returns
        ; the rejected state in A, otherwise A and HL both hold the fd.
        ld a, (_spxn_private_state)
        cp ST_CONNECTED
        ld hl, SPXN_EBADSTATE
        ret c
        ld a, (_spxn_private_conn_fd)
        ld l, a
        ld h, 0
        ret
    __endasm;
#else
    return spxn_private_state >= ST_CONNECTED ? (int16_t)spxn_private_conn_fd : SPXN_EBADSTATE;
#endif
}
