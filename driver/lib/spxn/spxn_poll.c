#include "spxn_members.h"

int16_t spxn_poll(void) SPXN_IO_NAKED
{
#ifdef SPXN_USE_Z80_IO
    __asm
        call _spxn_internal_stream_fd
        jr nc, spxn_poll_fd
        or a                    ; CLOSED or LISTENING
        ret z
        ld a, (_spxn_private_listen_fd)
    spxn_poll_fd:
        ld (_spxn_regs), a
        xor a
        ld (_spxn_private_poll_in), a
        ld hl, ROM_POLLFD
        call _spxn_rom_hlcall
        ld hl, SPXN_EROM
        ret c
        inc hl                  ; -1 to 0 without changing ROM Z
        ret z

        ld a, (_spxn_private_state)
        dec a
        ld a, (_spxn_regs + 1)
        ld l, a
        ret z                   ; listener, no grant or masking
        res 0, l                ; ignore stale POLLCON
        bit 2, l                ; one POLLIN grants one read
        ret z
        ld a, 1
        ld (_spxn_private_poll_in), a
        ret
    __endasm;
#else
    uint8_t fd;
    uint8_t flags;
    uint8_t bits;

    if (spxn_private_state == ST_LISTENING) fd = spxn_private_listen_fd;
    else if (spxn_private_state >= ST_CONNECTED) fd = spxn_private_conn_fd;
    else return SPXN_EBADSTATE;

    spxn_private_poll_in = 0;
    spxn_regs.a = fd;
    flags = spxn_rom_hlcall(ROM_POLLFD);
    if (spxn_private_rom_failed(flags)) return SPXN_EROM;
    if (flags & ROM_ZERO) return 0;      /* nothing ready */

    bits = (uint8_t)(spxn_regs.bc & 0xFFu);
    /* POLLFD does not clear CON; stale connection notices must not prevent idle. */
    if (spxn_private_state >= ST_CONNECTED) bits &= (uint8_t)~SPXN_POLLCON;
    if (spxn_private_state >= ST_CONNECTED && (bits & SPXN_POLLIN)) spxn_private_poll_in = 1;
    return (int16_t)bits;
#endif
}
