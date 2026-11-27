#include "spxmatch_members.h"

int16_t spxmatch_open(const char *service_host, uint8_t *ip4be) SPXN_CALLEE
{
    int16_t result = spxn_internal_require_closed();
    uint8_t fd;

    if (result != SPXN_OK) return result;
    result = spxn_resolve(service_host, ip4be);
    if (result != SPXN_OK) return result;

    /* SOCKET here, not in the resident driver. GETHOSTBYNAME leaves DE at
       ip4be; D = $FF would make E a backend selector. */
    spxn_regs.bc = SOCK_STREAM;
    spxn_regs.de = 0u;
    if ((spxn_rom_hlcall(ROM_SOCKET) & ROM_CARRY) != 0u) return SPXN_EROM;
    fd = spxn_regs.a;
    spxn_internal_adopt_stream(fd);

    result = spxmatch_socket_index();
    if (result < 0) spxn_close();
    return result;
}
