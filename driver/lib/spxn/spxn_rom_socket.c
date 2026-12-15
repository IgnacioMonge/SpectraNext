#include "spxn_members.h"

SPXN_PRIVATE int16_t spxn_private_rom_socket(uint8_t *fd, uint16_t selector) SPXN_IO_NAKED
{
#ifdef SPXN_USE_Z80_IO
    (void)fd;
    (void)selector;
    __asm
#ifndef SPXN_AGGREGATE
        GLOBAL spxn_socket_de
#endif
        ; Keep the caller-clean frame used by listen and split builds.
        pop hl
        pop bc
        pop de
        push de
        push bc
        push hl
        push bc
        call spxn_socket_de
        pop bc
        ld hl, SPXN_EROM
        ret c
        ld (bc), a
        inc hl
        ret

    spxn_socket_de:
        ld hl, SOCK_STREAM
        ld (_spxn_regs + 1), hl
        ld (_spxn_regs + 3), de
        ld hl, ROM_SOCKET
        jp _spxn_rom_hlcall
    __endasm;
#else
    spxn_regs.bc = SOCK_STREAM;          /* C = type */
    spxn_regs.de = selector;
    if (spxn_private_rom_failed(spxn_rom_hlcall(ROM_SOCKET))) return SPXN_EROM;
    *fd = spxn_regs.a;
    return SPXN_OK;
#endif
}
