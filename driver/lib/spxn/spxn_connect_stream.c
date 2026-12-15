#include "spxn_members.h"

SPXN_PRIVATE int16_t spxn_private_connect_stream(const uint8_t *ip4be, uint16_t port,
                              uint16_t selector) SPXN_IO_NAKED
{
#ifdef SPXN_USE_Z80_IO
    (void)ip4be;
    (void)port;
    (void)selector;
    __asm
#ifndef SPXN_AGGREGATE
        GLOBAL spxn_socket_de
        GLOBAL spxn_close_a
#endif
        ; Caller-clean: return address, IP pointer, port, selector.
        ld hl, 6
        add hl, sp
        ld e, (hl)
        inc hl
        ld d, (hl)
        call spxn_socket_de
        jr c, spxn_connect_error

        ; SOCKET left the fd in both A and spxn_regs.a. Keep a copy
        ; across CONNECT for success and rollback, even if ROM changes A.
        pop hl
        pop de
        pop bc
        push bc
        push de
        push hl
        ld (_spxn_regs + 3), de
        ld (_spxn_regs + 1), bc
        push af
        ld hl, ROM_CONNECT
        call _spxn_rom_hlcall
        pop bc
        ld a, b
        jr c, spxn_connect_failed
        ld (_spxn_private_conn_fd), a
        ld a, ST_CONNECTED
        ld (_spxn_private_state), a
        ld hl, SPXN_OK
        ret

    spxn_connect_failed:
        call spxn_close_a
    spxn_connect_error:
        ld hl, SPXN_EROM
        ret
    __endasm;
#else
    uint8_t fd;
    int16_t err = spxn_private_rom_socket(&fd, selector);

    if (err != SPXN_OK) return err;

    spxn_regs.a = fd;
    spxn_regs.de = (uint16_t)(uintptr_t)ip4be;
    spxn_regs.bc = port;
    if (spxn_private_rom_failed(spxn_rom_hlcall(ROM_CONNECT))) {
        spxn_private_rom_close(fd);
        return SPXN_EROM;
    }

    spxn_private_conn_fd = fd;
    spxn_private_state = ST_CONNECTED;
    return SPXN_OK;
#endif
}
