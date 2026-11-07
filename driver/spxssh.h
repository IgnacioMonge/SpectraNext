/* Optional Spectranext SSH client offload, any destination port. */

#ifndef SPXSSH_H
#define SPXSSH_H

#include <stdint.h>

#include "spxn.h"

#define SPXSSH_PORT 22u

/* Resolve "user@host" immediately before connecting: the controller takes the
   user name and host for the session from its DNS cache by address. Port 22
   is SSH by port; any other port opens the socket with the SSH backend
   selector (DE = $FFF1), as the vendor's ssh-custom-port self-test does.

   The stream is not a raw shell. The controller first speaks a text control
   phase of CR/LF lines: "TRUST?" (answer to accept the host key),
   "PASSWORD?" (send the password line), then "CONNECTED" before shell bytes,
   or "ERROR ..." (for example "ERROR ssh_busy": one session at a time). Use
   spxn_poll/send/recv and spxn_close as for a connected TCP stream. */
int16_t spxssh_connect(const char *user_at_host, uint16_t port) SPXN_CALLEE;

#endif
