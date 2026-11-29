#include "../../spxicmp.h"
#include "../../spxinfo.h"
#include "../../spxudp.h"
#include "../../spxn_rom.h"
#include "../../spxicmp_packet.h"

/* The SDK f62819b1's AF_INET/SOCK_RAW/IPPROTO_ICMP register values. */
#define SPXICMP_SOCK_RAW 3u
#define SPXICMP_IPPROTO 1u
#define SPXICMP_GET_INET 0x3E6Fu

/* Same internal diagnostic setter used by the native file cleanup paths. */
void spxn_rom_error_set(uint8_t error) SPXN_FASTCALL;

int16_t spxicmp_ping(const struct spxicmp_request *request) SPXN_FASTCALL
{
    struct spxudp_endpoint endpoint;
    uint8_t local[4], packet[ICMP_ECHO_SIZE];
    uint8_t fd, flags, i, saved_error;
    uint16_t start, capacity;
    int16_t result;

    if (!request || !request->ip4be || !request->scratch || !request->out ||
        request->scratch_size < SPXICMP_SCRATCH_SIZE ||
        !request->timeout_ticks || request->timeout_ticks > 32767u ||
        !request->ip4be[0] || request->ip4be[0] == 127u ||
        request->ip4be[0] >= 224u)
        return SPXN_EINVAL;

    request->out->elapsed_ticks = 0u;
    request->out->received_bytes = 0u;
    request->out->ignored_packets = 0u;
    capacity = request->scratch_size < 2048u ? request->scratch_size : 2047u;
    if (!spxinfo_has_beta2()) return SPXN_ENOTSUP;

    spxn_regs.de = (uint16_t)(uintptr_t)local;
    if (spxn_rom_hlcall(SPXICMP_GET_INET) & ROM_CARRY) return SPXN_EROM;
    for (i = 0u; i < 4u; ++i) endpoint.ip4be[i] = request->ip4be[i];
    endpoint.port = endpoint.local_port = 0u;
    icmp_echo_make(packet, request->identifier, request->sequence);

    spxn_regs.bc = SPXICMP_SOCK_RAW;
    spxn_regs.de = SPXICMP_IPPROTO;
    flags = spxn_rom_hlcall(ROM_SOCKET);
    if (flags & ROM_CARRY) return SPXN_EROM;
    fd = spxn_regs.a;
    start = spxicmp_ticks();

    spxn_regs.a = fd;
    spxn_regs.de = (uint16_t)(uintptr_t)packet;
    spxn_regs.bc = ICMP_ECHO_SIZE;
    spxn_regs.hl = (uint16_t)(uintptr_t)&endpoint;
    flags = spxn_rom_ixcall(ROM_SENDTO);
    result = SPXN_EROM;
    if (flags & ROM_CARRY) goto close_socket;
    result = SPXN_EPROTO;
    if (spxn_regs.bc != ICMP_ECHO_SIZE) goto close_socket;

    for (;;) {
        request->out->elapsed_ticks = (uint16_t)(spxicmp_ticks() - start);
        result = SPXICMP_ETIMEOUT;
        if (request->out->elapsed_ticks >= request->timeout_ticks) break;
        spxn_regs.a = fd;
        flags = spxn_rom_hlcall(ROM_POLLFD);
        result = SPXN_EROM;
        if (flags & ROM_CARRY) break;
        if (!(flags & ROM_ZERO)) {
            if (spxn_regs.bc & (SPXN_POLLNVAL | SPXN_POLLHUP)) break;
            if (spxn_regs.bc & SPXN_POLLIN) {
                /* Never accept a stale endpoint if the ROM leaves it alone. */
                for (i = 0u; i < 4u; ++i) endpoint.ip4be[i] = 0u;
                endpoint.port = endpoint.local_port = 0u;
                spxn_regs.a = fd;
                spxn_regs.de = (uint16_t)(uintptr_t)request->scratch;
                spxn_regs.bc = capacity;
                spxn_regs.hl = (uint16_t)(uintptr_t)&endpoint;
                flags = spxn_rom_ixcall(ROM_RECVFROM);
                if (flags & ROM_CARRY) break;
                result = SPXN_EPROTO;
                if (spxn_regs.bc > capacity) break;
                request->out->elapsed_ticks = (uint16_t)(spxicmp_ticks() - start);
                result = SPXICMP_ETIMEOUT;
                if (request->out->elapsed_ticks >= request->timeout_ticks) break;
                for (i = 0u; i < 4u; ++i)
                    if (endpoint.ip4be[i] != request->ip4be[i]) break;
                if (i == 4u && icmp_echo_reply(request->scratch, spxn_regs.bc,
                                             packet, request->ip4be, local)) {
                    request->out->received_bytes = spxn_regs.bc;
                    result = SPXN_OK;
                    break;
                }
                ++request->out->ignored_packets;
            }
        }
        spxicmp_idle();
    }

close_socket:
    saved_error = spxn_rom_error();
    spxn_regs.a = fd;
    flags = spxn_rom_hlcall(ROM_CLOSE);
    if (result == SPXN_OK) {
        if (flags & ROM_CARRY) result = SPXN_EROM;
    } else {
        spxn_rom_error_set(saved_error);
    }
    return result;
}
