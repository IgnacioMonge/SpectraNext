/* Spectranext comms backend — state machine and rules.
 *
 * The default C implementation also runs on a PC (tests/). SPXN_Z80_IO
 * selects smaller SDCC routines for the resident TCP paths. Both use
 * spxn_rom.asm to reach the cartridge.
 *
 * docs/driver.md is the contract this file implements.
 */

/* Direct-source compatibility: archive builds compile the members separately. */
#define SPXN_AGGREGATE
#include "lib/spxn/spxn_state_data.c"
#include "lib/spxn/spxn_listen_fd_data.c"
#include "lib/spxn/spxn_conn_fd_data.c"
#include "lib/spxn/spxn_have_listen_data.c"
#include "lib/spxn/spxn_poll_in_data.c"
#include "lib/spxn/spxn_proof_listen_fd.c"
#include "lib/spxn/spxn_proof_conn_fd.c"
#include "lib/spxn/spxn_rom_close.c"
#include "lib/spxn/spxn_rom_socket.c"
#include "lib/spxn/spxn_connect_stream.c"
#include "lib/spxn/spxn_detect.c"
#ifndef SPXN_OMIT_STATUS
#include "spxn_status.c"
#endif
#include "lib/spxn/spxn_connect.c"
#include "lib/spxn/spxn_internal_require_closed.c"
#include "lib/spxn/spxn_internal_connect_offload.c"
#include "lib/spxn/spxn_internal_adopt_stream.c"
#include "lib/spxn/spxn_internal_stream_fd.c"
#include "lib/spxn/spxn_listen.c"
#include "lib/spxn/spxn_accept.c"
#include "lib/spxn/spxn_accept_single.c"
#include "lib/spxn/spxn_poll.c"
#include "lib/spxn/spxn_send.c"
#include "lib/spxn/spxn_recv.c"
#include "lib/spxn/spxn_close.c"
