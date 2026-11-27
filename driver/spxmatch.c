/* Spectranext matchmaking host through the controller mailbox
   (docs/firmware-1.2.md). Stateless: the driver owns the socket. */

/* Direct-source compatibility: archive builds compile the members separately. */
#define SPXMATCH_AGGREGATE
#include "lib/spxmatch/spxmatch_channel1_owner.c"
#include "lib/spxmatch/spxmatch_set_page_a.c"
#include "lib/spxmatch/spxmatch_open.c"
#include "lib/spxmatch/spxmatch_socket_index.c"
#include "lib/spxmatch/spxmatch_match_request.c"
#include "lib/spxmatch/spxmatch_send.c"
#include "lib/spxmatch/spxmatch_select.c"
#include "lib/spxmatch/spxmatch_read.c"
#include "lib/spxmatch/spxmatch_status.c"
