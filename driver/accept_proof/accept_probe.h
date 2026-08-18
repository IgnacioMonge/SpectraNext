#ifndef SPXN_ACCEPT_PROBE_H
#define SPXN_ACCEPT_PROBE_H

#include <stdint.h>
#include "spxn.h"

#define SPXN_ACCEPT_TRACE_SIZE 16

#define SPXN_ACCEPT_STAGE_DETECTED      0x01
#define SPXN_ACCEPT_STAGE_ANNOUNCED     0x02
#define SPXN_ACCEPT_STAGE_LISTENING     0x03
#define SPXN_ACCEPT_STAGE_WAITING       0x04
#define SPXN_ACCEPT_STAGE_LIVE          0x05
#define SPXN_ACCEPT_STAGE_ENTERED       0x06
#define SPXN_ACCEPT_STAGE_RETURNED      0x07

#define SPXN_ACCEPT_INVALID_DETECT      0xE1
#define SPXN_ACCEPT_INVALID_ANNOUNCE    0xE2
#define SPXN_ACCEPT_INVALID_LISTEN      0xE3
#define SPXN_ACCEPT_INVALID_BANK_COUNT  0xE4
#define SPXN_ACCEPT_INVALID_BANK_PAGE   0xE5
#define SPXN_ACCEPT_INVALID_PRE_SAVE    0xE6
#define SPXN_ACCEPT_INVALID_POST_SAVE   0xE7

#define SPXN_ACCEPT_FLAG_ENTERED        0x01
#define SPXN_ACCEPT_FLAG_RETURNED       0x02
#define SPXN_ACCEPT_FLAG_CARRY          0x04

enum spxn_accept_trace_offset {
    SPXN_ACCEPT_TRACE_STAGE = 4,
    SPXN_ACCEPT_TRACE_LISTEN_FD = 5,
    SPXN_ACCEPT_TRACE_BANK_PAGE = 6,
    SPXN_ACCEPT_TRACE_MAP_VALUE = 7,
    SPXN_ACCEPT_TRACE_PRE_IR = 8,
    SPXN_ACCEPT_TRACE_PRE_SR = 9,
    SPXN_ACCEPT_TRACE_LIVE_IR = 10,
    SPXN_ACCEPT_TRACE_LIVE_SR = 11,
    SPXN_ACCEPT_TRACE_FLAGS = 12,
    SPXN_ACCEPT_TRACE_RETURN_A = 13,
    SPXN_ACCEPT_TRACE_INVALID = 14,
    SPXN_ACCEPT_TRACE_STAGE_COPY = 15
};

/* Defined by spxn.c only when SPXN_ACCEPT_PROOF is set. It is intentionally
   absent from the public driver header and normal product builds. */
uint8_t spxn_proof_listen_fd(void);

/* Proof-only and deliberately unsafe. The implementation waits on the raw
   listener register, marks the border yellow, and enters ROM ACCEPT. It only
   returns if ACCEPT does. The deliverable backend never calls this function. */
uint8_t spxn_accept_probe(uint8_t trace[SPXN_ACCEPT_TRACE_SIZE]) SPXN_FASTCALL;
void spxn_probe_border(uint8_t colour) SPXN_FASTCALL;

#endif
