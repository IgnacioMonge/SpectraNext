/* SPXN_OMIT_STATUS and SPXN_OMIT_ACCEPT leave those calls out of spxn.c.
 *
 *   make test
 *
 * This file defines both itself: the link fails with a duplicate symbol if
 * spxn.c still compiles either one. The rest of the API stays linked.
 */

#include <assert.h>
#include <stdio.h>

#include "fake_rom.h"

int16_t spxn_status(struct spxn_status *out) SPXN_FASTCALL
{
    (void)out;
    return 7;
}

int16_t spxn_accept(void)
{
    return 8;
}

int main(void)
{
    struct spxn_status status;

    assert(spxn_status(&status) == 7);
    assert(spxn_accept() == 8);
    assert(spxn_accept_single() == SPXN_EBADSTATE);
    puts("spxn omit options: ok");
    return 0;
}
