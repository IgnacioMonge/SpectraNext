#include "spxmatch_members.h"

int16_t spxmatch_status(void)
{
    uint8_t saved = SPXMATCH_PAGE_A;
    int16_t result = SPXN_EROM;
    uint8_t status;

    if (!spxmatch_private_set_page_a(CONTROLLER_PAGE)) {
        status = SPXMATCH_MAILBOX[MB_STATUS];
        if (status == MB_BUSY) result = SPXMATCH_BUSY;
        else if (status == 0u) result = SPXMATCH_MAILBOX[0];  /* stage */
    }
    (void)spxmatch_private_set_page_a(saved);
    return result;
}
