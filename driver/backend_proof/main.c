/* Classic 48K regression TAP. Use a fresh local XFS volume. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "spxengine.h"
#include "spxf.h"
#include "spxload.h"
#include "spxn_rom.h"

extern void con_putc(uint8_t c) SPXN_FASTCALL;
extern void spxn_xfs_init(void);
extern uint8_t esx_handle;
extern uint16_t esx_result;
extern void esx_freplace(const char *path) SPXN_FASTCALL;
extern uint8_t esx_fclose(void);

static const char temp[] = "/spx-guard.tmp";
static const char relative[] = "spx-guard.cfg";
static char long_path[257];

static void say(const char *line)
{
    printf("%s\n", line);
    while (*line) con_putc((uint8_t)*line++);
    con_putc('\n');
}

static int stop(const char *stage)
{
    say(stage);
    return 1;
}

int main(void)
{
    uint32_t loaded = 123u;
    char keep = 0;
    int16_t fd, zip;

    if (spxn_rom_detect() != 1 || spxf_select_slot(0u) != SPXN_OK)
        return stop("FAIL LOCAL XFS");
    if (spxload_pages("/spx-absent", 0u, 0xDFu, 1u, 0xFFFFFFFFUL,
                      &loaded) != SPXN_EINVAL || loaded != 123u)
        return stop("FAIL SRAM SPAN");
    say("OK SRAM SPAN");

    memset(long_path, 'a', sizeof(long_path) - 1u);
    if (spxf_open(long_path, SPXF_RDONLY, 0u) != SPXN_EINVAL ||
        spxf_opendir("") != SPXN_EINVAL || spxf_commit("x ") != SPXN_EINVAL)
        return stop("FAIL VFS GUARDS");
    long_path[128] = '\0';
    if (spxf_open(long_path, SPXF_RDONLY, 0u) != SPXN_EINVAL)
        return stop("FAIL XFS FIELD LIMIT");
    fd = spxf_open(temp, SPXF_WRONLY | SPXF_CREAT | SPXF_TRUNC, 0u);
    if (fd < 0 || spxf_write((uint8_t)fd, "K", 1u) != 1 ||
        spxf_close((uint8_t)fd) != SPXN_OK)
        return stop("FAIL TEMP SETUP");
    zip = spxengine_call("0:/spx-guard.tmp", "spx-guard.out", "zip list");
    if (zip == SPXENGINE_EENGINE && spxn_rom_error() == 0xFFu)
        say("OK ZIP UNKNOWN ENGINE");
    else if (zip == SPXENGINE_EARCHIVE && spxn_rom_error() == 0xFDu)
        say("OK ZIP INVALID ARCHIVE");
    else
        return stop("FAIL ZIP DIAGNOSTIC");
    (void)spxf_unlink("/spx-guard.out");
    if (spxf_replace_atomic("0:invalid", temp, "N", 1u) != SPXN_EINVAL)
        return stop("FAIL RENAME DESTINATION");
    fd = spxf_open(temp, SPXF_RDONLY, 0u);
    if (fd < 0 || spxf_read((uint8_t)fd, &keep, 1u) != 1 || keep != 'K' ||
        spxf_close((uint8_t)fd) != SPXN_OK || spxf_unlink(temp) != SPXN_OK)
        return stop("FAIL TEMP CONTENTS");
    say("OK INVALID TARGET PRESERVED TEMP");

    spxn_xfs_init();
    esx_freplace(relative);
    if (!esx_handle || esx_result != 0u || esx_fclose())
        return stop("FAIL RELATIVE CREATE");
    esx_freplace("0:spx-guard.cfg");
    if (!esx_handle || esx_result != 1u || esx_fclose() ||
        spxf_unlink(relative) != SPXN_OK)
        return stop("FAIL PREFIXED RELATIVE OVERWRITE");
    esx_freplace("/spx-prefix.cfg");
    if (!esx_handle || esx_result != 0u || esx_fclose())
        return stop("FAIL ROOT CREATE");
    esx_freplace("0:/spx-prefix.cfg");
    if (!esx_handle || esx_result != 1u || esx_fclose() ||
        spxf_unlink("/spx-prefix.cfg") != SPXN_OK)
        return stop("FAIL PREFIXED ROOT OVERWRITE");
    say("OK LOCAL PREFIX OVERWRITES");
    say("PASS BACKEND GUARDS");
    return 0;
}
