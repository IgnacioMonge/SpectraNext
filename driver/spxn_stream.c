#include "spxn_stream.h"

#if defined(SPXN_Z80_IO) && !defined(SPXN_HOST)
int16_t spxn_send_all(const void *buf, uint16_t len, uint16_t zero_budget) SPXN_CALLEE __naked
{
    (void)buf;
    (void)len;
    (void)zero_budget;
    __asm
        pop hl
        pop de                  ; next byte
        pop bc                  ; bytes left
        ex (sp), hl             ; leave the return address below the budget
        push hl

    spxn_all_next:
        ld a, b
        or c
        ld hl, 0
        jr z, spxn_all_return
        push de
        push bc
        push bc
        push de
        call _spxn_send         ; callee removes the second pair
        pop bc
        pop de
        bit 7, h
        jr nz, spxn_all_return
        ld a, h
        or l
        jr z, spxn_all_zero

        ex de, hl
        add hl, de
        ex de, hl
        ld a, c
        sub l
        ld c, a
        ld a, b
        sbc a, h
        ld b, a
        jr spxn_all_next

    spxn_all_zero:
        pop hl
        ld a, h
        or l
        jr z, spxn_all_stall
        dec hl
        push hl
        push de
        push bc
        call _spxn_send_idle
        pop bc
        pop de
        jr spxn_all_next

    spxn_all_stall:
        ld hl, SPXN_ESENDSTALL
        ret
    spxn_all_return:
        pop bc
        ret
    __endasm;
}
#else
int16_t spxn_send_all(const void *buf,
                      uint16_t len,
                      uint16_t zero_budget) SPXN_CALLEE
{
    const uint8_t *next = (const uint8_t *)buf;

    while (len != 0u) {
        int16_t sent = spxn_send(next, len);

        if (sent < 0) {
            return sent;
        }
        if (sent == 0) {
            if (zero_budget == 0u) {
                return SPXN_ESENDSTALL;
            }
            --zero_budget;
            spxn_send_idle();
        } else {
            /* spxn_send() guarantees 0 < sent <= len. */
            next += (uint16_t)sent;
            len = (uint16_t)(len - (uint16_t)sent);
        }
    }
    return SPXN_OK;
}
#endif
