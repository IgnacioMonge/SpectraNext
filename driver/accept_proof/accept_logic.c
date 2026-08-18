#include "accept_logic.h"

uint8_t spxn_accept_find_listener(
    const uint8_t dump[SPXN_ACCEPT_DUMP_SIZE], uint8_t *bank_page
)
{
    uint8_t bank;
    uint8_t count = 0;
    uint8_t selected = 0xFF;

    for (bank = 0; bank < SPXN_ACCEPT_BANK_COUNT; ++bank) {
        if (dump[(uint8_t)(bank * 4u + 3u)] == SPXN_ACCEPT_LISTEN_SR) {
            selected = (uint8_t)(0x14u + bank);
            ++count;
        }
    }
    *bank_page = count == 1u ? selected : 0xFF;
    return count;
}
