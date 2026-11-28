#ifndef SPXF_MEMBERS_H
#define SPXF_MEMBERS_H

#include "../../spxf.h"
#include "../../spxn_rom.h"
#ifdef SPXF_MOUNT_PROFILE_1_6
extern uint8_t spxf_mount_profile_ready;
#endif

#define MAX_OPEN 4          /* the cart's budget, files and dirs together */

typedef char spxf_stat_fixed_size_must_be_22[
    SPXF_STAT_FIXED_SIZE == 22u ? 1 : -1
];

enum handle_kind { HANDLE_FILE = 1, HANDLE_DIR = 2 };
enum path_status { SPXF_PATH_INVALID = 1, SPXF_PATH_LONG = 2 };

#ifdef SPXF_AGGREGATE
#define SPXF_PRIVATE static
#else
#define SPXF_PRIVATE
extern uint8_t spxf_private_open_handles[MAX_OPEN];
extern uint8_t spxf_private_open_kinds[MAX_OPEN];
extern uint8_t spxf_private_open_count;
#endif

SPXF_PRIVATE uint8_t spxf_private_path_bad(const char *path, uint8_t limit);
SPXF_PRIVATE void spxf_private_remember(uint8_t handle, uint8_t kind);
SPXF_PRIVATE int16_t spxf_private_forget(uint8_t handle, uint8_t kind);
SPXF_PRIVATE int16_t spxf_private_open_words(const char *path, uint16_t flags, uint16_t mode);
SPXF_PRIVATE uint8_t spxf_private_has_kind(uint8_t handle, uint8_t kind);
SPXF_PRIVATE void spxf_private_prime_mount(const char *path);
SPXF_PRIVATE int16_t spxf_private_dirpos(uint8_t dir, const struct spxf_dirpos *pos, uint8_t seek);
SPXF_PRIVATE int16_t spxf_private_path_ixcall(const char *path, uint16_t rom);

#ifdef SPXF_AGGREGATE
static uint8_t spxf_private_rom_failed(uint8_t flags)
{
    return (uint8_t)(flags & ROM_CARRY);
}
#else
#define spxf_private_rom_failed(flags) ((uint8_t)((flags) & ROM_CARRY))
#endif

#endif
