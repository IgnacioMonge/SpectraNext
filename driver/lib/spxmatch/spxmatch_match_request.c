#include "spxmatch_members.h"

SPXMATCH_PRIVATE int16_t spxmatch_private_match_request(uint8_t socket, uint8_t command, uint8_t action,
                              const char *text, uint8_t index,
                              uint16_t revision)
{
    volatile uint8_t *mb = SPXMATCH_MAILBOX;
    uint8_t saved = SPXMATCH_PAGE_A;
    int16_t result = SPXN_EROM;
    uint8_t i;

    if (!spxmatch_private_set_page_a(CONTROLLER_PAGE)) {
        result = SPXN_EBADSTATE;
        if (mb[MB_STATUS] != MB_BUSY) {
            for (i = 0; i < REQUEST_SIZE; ++i) mb[i] = 0u;
            mb[0] = socket;
            mb[1] = action;
            mb[2] = index;
            mb[3] = (uint8_t)revision;
            mb[4] = (uint8_t)(revision >> 8);
            if (text)
                for (i = 0; i < SPXMATCH_NAME_MAX && text[i]; ++i)
                    mb[REQUEST_TEXT + i] = (uint8_t)text[i];
            /* Busy before the command: the controller may answer at once. */
            mb[MB_STATUS] = MB_BUSY;
            mb[MB_COMMAND] = command;
            result = SPXN_OK;
        }
    }
    (void)spxmatch_private_set_page_a(saved);  /* every path, even after a failed map */
    return result;
}
