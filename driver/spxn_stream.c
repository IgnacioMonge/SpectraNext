#include "spxn_stream.h"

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
