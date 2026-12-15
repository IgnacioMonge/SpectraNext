#include "spxn_members.h"

int16_t spxn_connect(const uint8_t *ip4be, uint16_t port) SPXN_CALLEE SPXN_IO_NAKED
{
#ifdef SPXN_USE_Z80_IO
    (void)ip4be;
    (void)port;
    __asm
        ld a, (_spxn_private_state)
        or a
        ld hl, SPXN_EBADSTATE
        jr nz, spxn_connect_drop
        call _spxn_detect
        dec hl
        ld a, h
        or l
        ld hl, SPXN_ENOTSUP
        jr nz, spxn_connect_drop

        pop hl
        pop de
        pop bc
        push hl
        ld hl, SPXN_EPORT
        ld a, c
        sub 22
        or b
        ret z
        ld a, c
        cp 187                 ; 443 = 0x01bb
        jr nz, spxn_connect_raw
        ld a, b
        dec a
        ret z

    spxn_connect_raw:
        ld hl, 0
        push hl
        push bc
        push de
        call _spxn_private_connect_stream
        pop bc
        pop bc
        pop bc
        ret

    spxn_connect_drop:
        pop bc
        pop de
        pop de
        push bc
        ret
    __endasm;
#else
    if (spxn_private_state != ST_CLOSED) return SPXN_EBADSTATE;
    if (spxn_detect() != 1) return SPXN_ENOTSUP;
    /* Destination 22 is the cart's SSH offload and 443 its TLS client;
       neither is the raw byte stream this call promises. */
    if (port == 22u || port == 443u) return SPXN_EPORT;

    return spxn_private_connect_stream(ip4be, port, 0u);
#endif
}
