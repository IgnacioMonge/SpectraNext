#ifndef SPXN_ACCEPT_DATA_PROOF_H
#define SPXN_ACCEPT_DATA_PROOF_H

#include <stdint.h>

/* Proof-build-only state accessors. Neither is part of spxn.h. */
uint8_t spxn_proof_listen_fd(void);
uint8_t spxn_proof_conn_fd(void);

#endif
