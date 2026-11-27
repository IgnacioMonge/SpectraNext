#include "spxmatch_members.h"

int16_t spxmatch_read(struct spxmatch_snapshot *out) SPXN_CALLEE
{
    volatile uint8_t *mb = SPXMATCH_MAILBOX;
    uint8_t saved = SPXMATCH_PAGE_A;
    int16_t result = SPXN_EROM;
    uint8_t i;
    uint8_t *peer = (uint8_t *)out + offsetof(struct spxmatch_snapshot, device);

    if (!spxmatch_private_set_page_a(CONTROLLER_PAGE)) {
        if (mb[MB_STATUS] == MB_BUSY) result = SPXMATCH_BUSY;
        else if (mb[MB_STATUS] == 0u) {
            result = SPXN_EPROTO;
            if (mb[0] <= SPXMATCH_STAGE_ERROR && mb[1] <= SPXMATCH_MAX_PEERS) {
                out->stage = mb[0];
                out->count = mb[1];
                out->revision = (uint16_t)mb[2] | ((uint16_t)mb[3] << 8);
                for (i = 0; i < 90u; ++i) peer[i] = mb[130u + i];
                /* code follows requires_code; peer[] keeps zsdcc's loop
                   small (out->code[i] costs 43 more bytes). */
                for (i = 0; i < 5u; ++i) peer[90u + i] = mb[28u + i];
                out->device[64] = '\0';
                out->name[23] = '\0';
                peer[95] = '\0';
                result = out->stage;
            }
        }
    }
    (void)spxmatch_private_set_page_a(saved);
    return result;
}
