#include "spxn_members.h"

#if defined(SPXN_ACCEPT_PROOF) || defined(SPXN_ACCEPT_DATA_PROOF)
uint8_t spxn_proof_listen_fd(void)
{
    return spxn_private_listen_fd;
}
#endif
