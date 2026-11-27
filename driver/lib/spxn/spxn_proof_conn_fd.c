#include "spxn_members.h"

#ifdef SPXN_ACCEPT_DATA_PROOF
uint8_t spxn_proof_conn_fd(void)
{
    return spxn_private_conn_fd;
}
#endif
