/* Spectranext transparent TLS 1.2 client: port 443 by port, any other port
   through the SOCKET backend selector (DE = $FFF0). */

/* Direct-source compatibility: archive builds compile the members separately. */
#include "lib/spxtls/spxtls_connect_port.c"
#include "lib/spxtls/spxtls_connect.c"
