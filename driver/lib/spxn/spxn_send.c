#include "spxn_members.h"

#ifdef SPXN_USE_Z80_IO
#include "spxn_transfer.h"
#endif

int16_t spxn_send(const void *buf, uint16_t len) SPXN_CALLEE SPXN_IO_NAKED
{
#ifdef SPXN_USE_Z80_IO
    (void)buf;
    (void)len;
    __asm
        pop hl
        pop de
        pop bc
        push hl
        call _spxn_internal_stream_fd
        ret c

        ; SPXN_SEND_MAX is 0x0400, including the exact boundary.
        ld a, b
        cp 4
        jr c, spxn_send_ready
        ld bc, 1024
    spxn_send_ready:
        ld hl, ROM_SEND
        jp _spxn_transfer
    __endasm;
#else
    if (spxn_private_state < ST_CONNECTED) return SPXN_EBADSTATE;
    /* The firmware queues the TX copy and reports $0800 free at once, so a
       back-to-back 2047-byte SEND can overwrite unsent bytes. 1 KiB per
       call leaves the worker milliseconds instead of ~0.1 ms. */
    if (len > SPXN_SEND_MAX) len = SPXN_SEND_MAX;

    spxn_regs.a = spxn_private_conn_fd;
    spxn_regs.de = (uint16_t)(uintptr_t)buf;
    spxn_regs.bc = len;
    if (spxn_private_rom_failed(spxn_rom_hlcall(ROM_SEND))) return SPXN_EROM;
    if (spxn_regs.bc > len) return SPXN_EPROTO;

    /* Short send is success. The caller sends the rest. */
    return (int16_t)spxn_regs.bc;
#endif
}
