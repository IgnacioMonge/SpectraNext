/* Direct-source compatibility: archive builds compile the members separately. */
#define SPXUDP_AGGREGATE
#include "lib/spxudp/spxudp_datagram_io.c"
#include "lib/spxudp/spxudp_open.c"
#include "lib/spxudp/spxudp_sendto.c"
#include "lib/spxudp/spxudp_poll.c"
#include "lib/spxudp/spxudp_recvfrom.c"
#include "lib/spxudp/spxudp_close.c"
