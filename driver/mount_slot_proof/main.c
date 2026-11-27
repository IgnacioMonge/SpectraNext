/* Real-ROM local/HTTP XFS slot alternation. Private, removable /MTS_* paths. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#undef spxn_rom_ixcall
#undef spxn_rom_hlcall
#include "spxf.h"
#include "spxmount.h"
#include "spxn_rom.h"

#ifndef SPXF_SLOT_REMOTE_HOST
#include "proof_http.h"
#define SPXF_SLOT_REMOTE_HOST SPX_PROOF_HTTP_HOST
#endif
#ifndef SPXF_SLOT_REMOTE_PATH
#define SPXF_SLOT_REMOTE_PATH "/"
#endif
static const struct spxmount_spec remote = {
    "http", SPXF_SLOT_REMOTE_HOST, SPXF_SLOT_REMOTE_PATH, "", ""
};
static uint16_t opendir_calls, closedir_calls, measured_open, measured_close;
static uint8_t ok = 1;
static char bytes[8];
static char line[80];
extern void con_putc(uint8_t c) SPXN_FASTCALL;
static void say(const char *text)
{
    printf("%s\n", text);
    while (*text) con_putc((uint8_t)*text++);
    con_putc('\n');
}

/* Compile the C storage driver with -Dspxn_rom_ixcall=spxf_count_ixcall and
   -Dspxn_rom_hlcall=spxf_count_hlcall. Production ASM keeps its real bridge. */
uint8_t spxf_count_ixcall(uint16_t entry) SPXN_FASTCALL
{
    if (entry == ROM_OPENDIR) ++opendir_calls;
    return spxn_rom_ixcall(entry);
}
uint8_t spxf_count_hlcall(uint16_t entry) SPXN_FASTCALL
{
    if (entry == ROM_CLOSEDIR) ++closedir_calls;
    return spxn_rom_hlcall(entry);
}
static void check(uint8_t passed, const char *label)
{
    if (!passed) {
        sprintf(line, "FAIL %s ROM %u", label, (unsigned)spxn_rom_error());
        say(line);
    }
    ok &= passed;
}
static uint8_t directory(const char *path)
{
    int16_t dir = spxf_opendir(path);
    if (dir < 0) return 0;
    check(spxf_closedir((uint8_t)dir) == 0, "DIR CLOSE");
    return 1;
}
static uint8_t file_is(const char *path, const char *value, uint8_t length)
{
    int16_t fd = spxf_open(path, SPXF_RDONLY, 0);
    int16_t count;
    if (fd < 0) return 0;
    memset(bytes, 0, sizeof bytes);
    count = spxf_read((uint8_t)fd, bytes, sizeof bytes);
    check(spxf_close((uint8_t)fd) == 0, "FILE CLOSE");
    return count == length && memcmp(bytes, value, length) == 0;
}
static uint8_t write_local(const char *path)
{
    int16_t fd = spxf_open(path, SPXF_WRONLY | SPXF_CREAT | SPXF_TRUNC, 0);
    int16_t count;
    if (fd < 0) return 0;
    count = spxf_write((uint8_t)fd, "LOCAL", 5);
    return spxf_close((uint8_t)fd) == 0 && count == 5;
}
static uint8_t file_absent(const char *path)
{
    int16_t fd = spxf_open(path, SPXF_RDONLY, 0);
    if (fd < 0) return 1;
    check(spxf_close((uint8_t)fd) == 0, "FILE CLOSE");
    return 0;
}
static uint8_t poison_remote(void)
{
    check(spxf_select_slot(3) == 0, "SELECT HTTP");
    if (!file_is("MTS_MARK", "REMOTE", 6)) {
        check(0, "HTTP MARKER");
        return 0;
    }
    check(spxf_select_slot(0) == 0, "SELECT LOCAL");
    return 1;
}
static int16_t mutation(uint8_t op, const char *path, const char *to)
{
    int16_t result;
    uint16_t before_open = opendir_calls, before_close = closedir_calls;
    switch (op) {
    case 0: result = spxf_mkdir(path); break;
    case 1: result = spxf_rmdir(path); break;
    case 2: result = spxf_unlink(path); break;
    default: result = spxf_rename(path, to); break;
    }
    measured_open += opendir_calls - before_open;
    measured_close += closedir_calls - before_close;
    return result;
}
static void cleanup(void)
{
    (void)spxf_select_slot(0);
    (void)spxf_unlink("/MTS_A");
    (void)spxf_unlink("/MTS_B");
    (void)spxf_unlink("/MTS_TMP");
    (void)spxf_unlink("/MTS_MARK");
    (void)spxf_rmdir("/MTS_D");
}
int main(void)
{
    uint8_t skip = 0, op;
    say("XFS MOUNT SLOT PROOF");
    if (spxn_rom_detect() != 1) { check(0, "DETECT"); return 1; }
#ifdef SPXF_MOUNT_PROFILE_1_6
    int16_t profile = spxf_mount_profile_init();
    sprintf(line, "PROFILE INIT %d", profile);
    say(line);
    skip = profile == SPXN_OK;
#endif
    sprintf(line, "SELF SELECT %u", (unsigned)skip);
    say(line);
    (void)spxmount_unmount(3);
    if (spxmount_mount(3, &remote) != 0) { check(0, "HTTP MOUNT"); return 1; }
    cleanup();
    check(write_local("/MTS_A"), "LOCAL FIXTURE");
    /* Four mutations, each preceded by a real successful remote XFS OPEN. */
    for (op = 0; op < 4; ++op) {
        const char *path = op < 2 ? "/MTS_D" : "/MTS_A";
        if (op == 3) check(write_local("/MTS_A"), "RENAME FIXTURE");
        if (!poison_remote()) goto done;
        check(mutation(op, path, "/MTS_B") == 0, "LOCAL MUTATION");
        switch (op) {
        case 0: check(directory("/MTS_D"), "MKDIR LOCAL TARGET"); break;
        case 1: check(!directory("/MTS_D"), "RMDIR LOCAL TARGET"); break;
        case 2: check(file_absent("/MTS_A"), "UNLINK LOCAL TARGET"); break;
        default:
            check(file_is("/MTS_B", "LOCAL", 5), "RENAME LOCAL TARGET");
            check(file_absent("/MTS_A"), "RENAME SOURCE GONE");
        }
    }
    sprintf(line, "NATIVE OPENDIR %u CLOSEDIR %u", measured_open, measured_close);
    say(line);
    check(measured_open == (skip ? 0 : 4) && measured_close == (skip ? 0 : 1), "EXACT PRIMER COUNTS");
    /* Inverse direction: a stale writable local mount must never receive a
       read-only HTTP mutation. Local markers make wrong-target success visible. */
    check(write_local("/MTS_MARK"), "INVERSE FIXTURE");
    for (op = 0; op < 4; ++op) {
        (void)spxf_select_slot(0);
        (void)spxf_rmdir("/MTS_D");
        if (op == 1) check(spxf_mkdir("/MTS_D") == 0, "INVERSE DIR");
        check(file_is("/MTS_MARK", "LOCAL", 5), "POISON LOCAL");
        (void)spxf_select_slot(3);
        check(mutation(op, op < 2 ? "/MTS_D" : "MTS_MARK", "MTS_B") < 0, "HTTP MUTATION REJECTED");
        (void)spxf_select_slot(0);
        check(file_is("/MTS_MARK", "LOCAL", 5), "LOCAL SENTINEL INTACT");
        check(directory("/MTS_D") == (op == 1), "LOCAL DIR INTACT");
    }
    if (poison_remote()) {
        check(spxf_replace_atomic("/MTS_B", "/MTS_TMP", "ATOM", 4) == 0, "ATOMIC AFTER HTTP");
        if (file_is("/MTS_B", "ATOM", 4)) say("OK /MTS_B READ 4 ATOM");
        else check(0, "ATOMIC LOCAL TARGET");
    }
done:
    cleanup();
    spxf_close_all();
    check(spxmount_unmount(3) == 0, "UNMOUNT HTTP");
    say(ok ? "PASS XFS MOUNT SLOT" : "FAIL XFS MOUNT SLOT");
    return ok ? 0 : 1;
}
