#ifndef SPXMATCH_MEMBERS_H
#define SPXMATCH_MEMBERS_H

#include "../../spxmatch.h"
#include "../../spxn_internal.h"
#include "../../spxn_rom.h"
#include <stddef.h>

/* Without a held burst every bridge call returns through PAGEOUT, so the
   reads of $1800, $3F06 and $3F00 below would see the Spectrum ROM. The flag
   exists only in a SPXN_ROM_HELD build of spxn_rom.asm (or from the consumer
   with SPXN_ROM_HELD_EXTERNAL), so a non-held build fails to link, and a
   clear flag refuses every cartridge read at run time. */
#if defined(SPXMATCH_CHANNEL1) && !defined(SPXMATCH_AGGREGATE) && !defined(SPXN_HOST)
/* The alias reads the same byte and pulls the exclusive channel owner. */
extern uint8_t spxmatch_channel1_held;
#define spxn_rom_held spxmatch_channel1_held
#else
extern uint8_t spxn_rom_held;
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

#ifdef SPXMATCH_AGGREGATE
#define SPXMATCH_PRIVATE static
#else
#define SPXMATCH_PRIVATE
#endif

SPXMATCH_PRIVATE uint8_t spxmatch_private_set_page_a(uint8_t page);
SPXMATCH_PRIVATE int16_t spxmatch_private_match_request(uint8_t socket, uint8_t command, uint8_t action,
                              const char *text, uint8_t index,
                              uint16_t revision);

#endif
