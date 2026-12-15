#include "spxn_members.h"

#ifdef SPXN_USE_Z80_IO
#include "spxn_transfer.h"
#endif

int16_t spxn_recv(void *buf, uint16_t max) SPXN_CALLEE SPXN_IO_NAKED
{
#ifdef SPXN_USE_Z80_IO
    (void)buf;
    (void)max;
    __asm
        pop hl
        pop de
        pop bc
        push hl
        call _spxn_internal_stream_fd
        ret c

        ; Never pass BC=0 to RECV. Leave a pending grant intact.
        ld a, b
        or c
        ld hl, 0
        ret z
        ld a, (_spxn_private_poll_in)
        or a
        ld hl, SPXN_EPOLLIN
        ret z
        xor a
        ld (_spxn_private_poll_in), a
        ld hl, ROM_RECV
        jp _spxn_transfer
    __endasm;
#else
    if (spxn_private_state < ST_CONNECTED) return SPXN_EBADSTATE;
    /* ROM RECV has no zero-length check: BC=0 reaches LDIR and copies
       64 KiB. Keep the poll grant for the next real read. */
    if (max == 0u) return 0;
    /* RECV blocks until data arrives, so it is only safe once poll has
       said there is some. */
    if (!spxn_private_poll_in) return SPXN_EPOLLIN;
    spxn_private_poll_in = 0;

    spxn_regs.a = spxn_private_conn_fd;
    spxn_regs.de = (uint16_t)(uintptr_t)buf;
    spxn_regs.bc = max;
    if (spxn_private_rom_failed(spxn_rom_hlcall(ROM_RECV))) return SPXN_EROM;
    if (spxn_regs.bc > max) return SPXN_EPROTO;

    return (int16_t)spxn_regs.bc;
#endif
}
