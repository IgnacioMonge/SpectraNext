/* SPECTRANEXT operation 8 (controller page $48 $21C0): HL -> a 139-byte
   request, copied to the mailbox; DEHL returns the byte count. */

#include "spxload.h"
#include "spxn_rom.h"

/* Request layout read by the controller (RP2350 0x10047f5e). */
#define REQ_OFFSET      0x80u   /* s32 file offset */
#define REQ_PAGE        0x84u   /* u8 first SRAM page */
#define REQ_PAGE_OFFSET 0x85u   /* u16 offset in that page */
#define REQ_LENGTH      0x87u   /* u32 byte count */
#define REQ_SIZE        0x8Bu

/* Static, not on the stack: the request must sit in Spectrum RAM outside
   Page B, and 139 bytes is a lot of stack for a Z80 consumer. */
static uint8_t request[REQ_SIZE];

static void put32(uint8_t *at, uint32_t value)
{
    at[0] = (uint8_t)value;
    at[1] = (uint8_t)(value >> 8);
    at[2] = (uint8_t)(value >> 16);
    at[3] = (uint8_t)(value >> 24);
}

int16_t spxload_pages(const char *path, uint32_t offset, uint8_t page,
                      uint16_t page_offset, uint32_t length,
                      uint32_t *loaded) SPXN_CALLEE
{
    uint8_t i;

    if (!path || path[0] != '/' || !loaded || length == 0u ||
        offset > 0x7FFFFFFFu || page < SPXLOAD_PAGE_FIRST ||
        page >= SPXLOAD_PAGE_END || page_offset >= SPXLOAD_PAGE_SIZE ||
        (uint32_t)page_offset + length >
            (uint32_t)(SPXLOAD_PAGE_END - page) * SPXLOAD_PAGE_SIZE)
        return SPXN_EINVAL;

    for (i = 0; path[i]; ++i)
        if (i == SPXLOAD_PATH_MAX - 1u) return SPXN_EINVAL;
    if (spxn_rom_detect() != 1) return SPXN_ENOTSUP;

    for (i = 0; i < SPXLOAD_PATH_MAX; ++i) {
        request[i] = (uint8_t)path[i];
        if (!path[i]) break;
    }
    put32(request + REQ_OFFSET, offset);
    request[REQ_PAGE] = page;
    request[REQ_PAGE_OFFSET] = (uint8_t)page_offset;
    request[REQ_PAGE_OFFSET + 1u] = (uint8_t)(page_offset >> 8);
    put32(request + REQ_LENGTH, length);

    spxn_regs.a = 8u;
    spxn_regs.hl = (uint16_t)(uintptr_t)request;
    if (spxn_rom_ixcall(ROM_SPECTRANEXT) & ROM_CARRY) return SPXN_EROM;
    *loaded = ((uint32_t)spxn_regs.de << 16) | spxn_regs.hl;
    return SPXN_OK;
}

#ifdef SPXN_HOST
/* Host tests inspect the packed request. */
const uint8_t *spxload_request(void)
{
    return request;
}
#endif
