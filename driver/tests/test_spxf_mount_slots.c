/* State model: a different selected VFS slot and stale XFS module slot.
   This deliberately cannot pass by just checking mutation return codes. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../spxf.h"
#include "../spxn_rom.h"

struct spxn_regs spxn_regs;
#ifdef SPXF_MOUNT_PROFILE_1_6
uint8_t spxf_mount_profile_ready;
#endif
static unsigned selected, module_slot, saving, opens, closes;
static unsigned exists[4], renamed[4], is_dir;
static const char a_path[] = "/A";
static const char b_path[] = "/B";
static const char root[] = "/";

uint8_t spxn_rom_tnfs_path(const char *source)
{
    (void)source;
    assert(0);  /* Short paths never need a provider lookup. */
    return 0;
}

uint8_t spxn_rom_hlcall(uint16_t entry) SPXN_FASTCALL
{
    if (entry == ROM_SETMOUNTPOINT) selected = spxn_regs.a;
    else { assert(entry == ROM_CLOSEDIR); ++closes; }
    return 0;
}

uint8_t spxn_rom_ixcall(uint16_t entry) SPXN_FASTCALL
{
    unsigned target;
    if (entry == ROM_OPENDIR) {
        ++opens;
        module_slot = selected; /* stored even when OPENDIR fails */
        spxn_regs.a = 9;
        return spxn_regs.hl == (uint16_t)(uintptr_t)root ||
               (exists[selected] && is_dir) ? 0 : ROM_CARRY;
    }
    assert(spxn_regs.hl == (uint16_t)(uintptr_t)a_path);
    if (saving) module_slot = selected;
    target = module_slot;
    if (entry == ROM_MKDIR) { exists[target] = 1; }
    else if (entry == ROM_UNLINK || entry == ROM_RMDIR) { exists[target] = 0; }
    else {
        assert(entry == ROM_RENAME);
        assert(spxn_regs.de == (uint16_t)(uintptr_t)b_path);
        exists[target] = 0;
        renamed[target] = 1;
    }
    return 0;
}

static void exercise(unsigned fixed, unsigned ready)
{
    unsigned op, slot;
    saving = fixed;
#ifdef SPXF_MOUNT_PROFILE_1_6
    spxf_mount_profile_ready = (uint8_t)ready;
#else
    (void)ready;
#endif
    for (slot = 0; slot <= 3; slot += 3) {
        for (op = 0; op < 4; ++op) {
            unsigned other = 3 - slot;
            unsigned before_open, before_close;
            int16_t dir;
            memset(renamed, 0, sizeof renamed);
            exists[0] = exists[3] = op != 0;
            is_dir = op == 1;
            assert(spxf_select_slot((uint8_t)other) == 0);
            dir = spxf_opendir(root); /* poison the actual XFS module state */
            assert(dir == 9);
            assert(spxf_closedir((uint8_t)dir) == 0);
            assert(spxf_select_slot((uint8_t)slot) == 0);
            before_open = opens;
            before_close = closes;
            switch (op) {
            case 0: assert(spxf_mkdir(a_path) == 0); break;
            case 1: assert(spxf_rmdir(a_path) == 0); break;
            case 2: assert(spxf_unlink(a_path) == 0); break;
            default: assert(spxf_rename(a_path, b_path) == 0); break;
            }
            assert(exists[slot] == (op == 0));
            assert(exists[other] == (op != 0));
            assert(renamed[slot] == (op == 3));
            assert(renamed[other] == 0);
#ifdef SPXF_MOUNT_PROFILE_1_6
            assert(opens - before_open == !ready);
            assert(closes - before_close == (!ready && is_dir));
#else
            assert(opens - before_open == 1);
            assert(closes - before_close == is_dir);
#endif
            assert(spxf_open_count() == 0);
        }
    }
}

int main(void)
{
    exercise(0, 0); /* old and unknown: fallback, even in the opt-in binary */
    exercise(1, 0); /* not initialized: fallback on candidate too */
#ifdef SPXF_MOUNT_PROFILE_1_6
    exercise(1, 1); /* verified handler prologues: omit exactly 8/2 primers */
    puts("mount slots opt-in: target isolation PASS; primers 8/2 -> 0/0");
#else
    puts("mount slots default: target isolation PASS; primers 8/2");
#endif
    return 0;
}
