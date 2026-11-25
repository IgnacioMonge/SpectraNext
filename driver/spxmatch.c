/* Spectranext matchmaking host through the controller mailbox
   (docs/firmware-1.2.md). Stateless: the driver owns the socket. */

#include "spxmatch.h"
#include "spxn_internal.h"
#include "spxn_rom.h"
#include <stddef.h>

/* Without a held burst every bridge call returns through PAGEOUT, so the
   reads of $1800, $3F06 and $3F00 below would see the Spectrum ROM. The flag
   exists only in a SPXN_ROM_HELD build of spxn_rom.asm (or from the consumer
   with SPXN_ROM_HELD_EXTERNAL), so a non-held build fails to link, and a
   clear flag refuses every cartridge read at run time. */
extern uint8_t spxn_rom_held;

#ifdef SPXMATCH_CHANNEL1
/* Strong symbol collision rejects simultaneous independent engine ownership. */
uint8_t spxn_channel1_owner = 2u;
#endif

/* Fixed cartridge addresses, readable only while the cartridge is held
   mapped. Host tests replace them with plain arrays. */
/* SPXMATCH_CHANNEL1 moves the requests to controller mailbox channel 1 (its
   own RP2350 task, workspace $1C00, command/status $1FFC/$1FFD), so a match
   command never shares channel 0 with SPECTRANEXT, DNS or XFS reads. The
   firmware 1.4 controller serves it; FuseX support is not established. */
#ifndef SPXMATCH_MAILBOX
#ifdef SPXMATCH_CHANNEL1
#define SPXMATCH_MAILBOX      ((volatile uint8_t *)0x1C00u) /* page A $1C00..$1FFF */
#else
#define SPXMATCH_MAILBOX      ((volatile uint8_t *)0x1800u) /* page A $1800..$1FFF */
#endif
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
#ifdef SPXMATCH_CHANNEL1
#define MB_COMMAND      0x3FCu  /* $1FFC */
#define MB_STATUS       0x3FDu  /* $1FFD: $FF busy, 0 done, 1 failure */
#else
#define MB_COMMAND      0x7FEu  /* $1FFE */
#define MB_STATUS       0x7FFu  /* $1FFF: $FF busy, 0 done, 1 failure */
#endif
#define MB_BUSY         0xFFu

/* Non-zero if SETPAGEA reported carry. */
static uint8_t set_page_a(uint8_t page)
{
    if (!spxn_rom_held) return 1u;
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
    if (!spxn_rom_held) return SPXN_EBADSTATE;
    index = (uint8_t)(SPXMATCH_SOCKET_TABLE[(uint8_t)fd] - 0x14u);
    return index <= 3u ? (int16_t)index : SPXN_EPROTO;
}

static int16_t match_request(uint8_t socket, uint8_t command, uint8_t action,
                              const char *text, uint8_t index,
                              uint16_t revision)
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
            mb[2] = index;
            mb[3] = (uint8_t)revision;
            mb[4] = (uint8_t)(revision >> 8);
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

int16_t spxmatch_send(uint8_t socket, uint8_t command, uint8_t action,
                      const char *text) SPXN_CALLEE
{
    return match_request(socket, command, action, text, 0u, 0u);
}

int16_t spxmatch_select(uint8_t socket, uint8_t command, uint8_t index,
                        uint16_t revision, const char *code) SPXN_CALLEE
{
    if ((command != SPXMATCH_CMD_GET_PEER && command != SPXMATCH_CMD_CONNECT)
        || index >= SPXMATCH_MAX_PEERS) return SPXN_EINVAL;
    return match_request(socket, command, 0u, code, index, revision);
}

int16_t spxmatch_read(struct spxmatch_snapshot *out) SPXN_CALLEE
{
    volatile uint8_t *mb = SPXMATCH_MAILBOX;
    uint8_t saved = SPXMATCH_PAGE_A;
    int16_t result = SPXN_EROM;
    uint8_t i;
    uint8_t *peer = (uint8_t *)out + offsetof(struct spxmatch_snapshot, device);

    if (!set_page_a(CONTROLLER_PAGE)) {
        if (mb[MB_STATUS] == MB_BUSY) result = SPXMATCH_BUSY;
        else if (mb[MB_STATUS] == 0u) {
            result = SPXN_EPROTO;
            if (mb[0] <= SPXMATCH_STAGE_ERROR && mb[1] <= SPXMATCH_MAX_PEERS) {
                out->stage = mb[0];
                out->count = mb[1];
                out->revision = (uint16_t)mb[2] | ((uint16_t)mb[3] << 8);
                for (i = 0; i < 90u; ++i) peer[i] = mb[130u + i];
                /* code follows requires_code; peer[] keeps zsdcc's loop
                   small (out->code[i] costs 43 more bytes). */
                for (i = 0; i < 5u; ++i) peer[90u + i] = mb[28u + i];
                out->device[64] = '\0';
                out->name[23] = '\0';
                peer[95] = '\0';
                result = out->stage;
            }
        }
    }
    (void)set_page_a(saved);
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
