/* Spectranext matchmaking host through the controller mailbox
   (docs/firmware-1.2.md). Stateless: the driver owns the socket. */

#include "spxmatch.h"
#include "spxn_internal.h"
#include "spxn_rom.h"

/* Fixed cartridge addresses, readable only while the cartridge is held
   mapped. Host tests replace them with plain arrays. */
#ifndef SPXMATCH_MAILBOX
#define SPXMATCH_MAILBOX      ((volatile uint8_t *)0x1800u) /* page A $1800..$1FFF */
#endif
#ifndef SPXMATCH_PAGE_A
#define SPXMATCH_PAGE_A       (*(volatile uint8_t *)0x3F06u) /* live page-A byte */
#endif
#ifndef SPXMATCH_SOCKET_TABLE
#define SPXMATCH_SOCKET_TABLE ((volatile uint8_t *)0x3F00u) /* fd -> $14..$17 */
#endif

#define CONTROLLER_PAGE 0x48u
#define REQUEST_SIZE    29u     /* socket, action, index, revision u16, text[24] */
#define REQUEST_TEXT    5u
#define MB_COMMAND      0x7FEu  /* $1FFE */
#define MB_STATUS       0x7FFu  /* $1FFF: $FF busy, 0 done, 1 failure */
#define MB_BUSY         0xFFu

/* Non-zero if SETPAGEA reported carry. */
static uint8_t set_page_a(uint8_t page)
{
    spxn_regs.a = page;
    return (uint8_t)(spxn_rom_hlcall(ROM_SETPAGEA) & ROM_CARRY);
}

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

int16_t spxmatch_socket_index(void)
{
    int16_t fd = spxn_internal_stream_fd();
    uint8_t index;

    if (fd < 0) return fd;
    index = (uint8_t)(SPXMATCH_SOCKET_TABLE[(uint8_t)fd] - 0x14u);
    return index <= 3u ? (int16_t)index : SPXN_EPROTO;
}

int16_t spxmatch_send(uint8_t socket, uint8_t command, uint8_t action,
                      const char *text) SPXN_CALLEE
{
    volatile uint8_t *mb = SPXMATCH_MAILBOX;
    uint8_t saved = SPXMATCH_PAGE_A;
    int16_t result = SPXN_EROM;
    uint8_t i;

    if (!set_page_a(CONTROLLER_PAGE)) {
        result = SPXN_EBADSTATE;
        if (mb[MB_STATUS] != MB_BUSY) {
            for (i = 0; i < REQUEST_SIZE; ++i) mb[i] = 0u;
            mb[0] = socket;
            mb[1] = action;
            if (text)
                for (i = 0; i < SPXMATCH_NAME_MAX && text[i]; ++i)
                    mb[REQUEST_TEXT + i] = (uint8_t)text[i];
            /* Busy before the command: the controller may answer at once. */
            mb[MB_STATUS] = MB_BUSY;
            mb[MB_COMMAND] = command;
            result = SPXN_OK;
        }
    }
    (void)set_page_a(saved);  /* every path, even after a failed map */
    return result;
}

int16_t spxmatch_status(void)
{
    uint8_t saved = SPXMATCH_PAGE_A;
    int16_t result = SPXN_EROM;
    uint8_t status;

    if (!set_page_a(CONTROLLER_PAGE)) {
        status = SPXMATCH_MAILBOX[MB_STATUS];
        if (status == MB_BUSY) result = SPXMATCH_BUSY;
        else if (status == 0u) result = SPXMATCH_MAILBOX[0];  /* stage */
    }
    (void)set_page_a(saved);
    return result;
}
