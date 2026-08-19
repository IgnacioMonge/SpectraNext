/* Portable SNTP clock service for Spectranext clients.
 *
 * The caller owns policy (server, timeout, buffer) and applies the UTC result.
 * This module owns DNS, temporary UDP, NTP validation and UTC calendar
 * conversion. Civil timezone policy deliberately stays in the application.
 */

#ifndef SPXTIME_H
#define SPXTIME_H

#include <stdint.h>

#include "spxn.h"

#define SPXTIME_EINVAL   -20
#define SPXTIME_ETIMEOUT -21
#define SPXTIME_EPACKET  -22

#define SPXTIME_SNTP_PORT         123u
#define SPXTIME_SNTP_PACKET_SIZE   48u

struct spxtime_result {
    uint8_t hour;
    uint8_t minute;
    uint8_t second;
    uint16_t fat_date;
    uint16_t fat_time;
};

struct spxtime_request {
    const char *host;
    uint8_t *scratch;
    uint16_t scratch_size;
    uint16_t timeout_ticks;
    struct spxtime_result *out;
};

/* Consumer-provided cooperative wait hook. A Spectrum program normally
   advances one frame and services its UI here. A host test may count calls. */
void spxtime_idle(void);

/* Decode a complete NTP era-zero response into UTC, from 2018 until its
   unsigned 32-bit rollover on 2036-02-07. */
int16_t spxtime_parse_sntp(const uint8_t *packet, uint16_t length,
                           struct spxtime_result *out) SPXN_CALLEE;

/* Resolve host, send the canonical 48-byte VN4 client request to UDP/123,
   receive and validate one server response, and close on every opened exit. */
int16_t spxtime_sntp(const struct spxtime_request *request) SPXN_FASTCALL;

#endif
