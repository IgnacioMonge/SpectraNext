#include "../../spxtls.h"
#include "../../spxn_internal.h"

int16_t spxtls_connect(const char *hostname) SPXN_FASTCALL
{
    return spxtls_connect_port(hostname, SPXTLS_PORT);
}
