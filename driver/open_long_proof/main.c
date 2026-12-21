/* Read files behind long signed-style URLs without copying them to XFS.
   The fixture answers with the length and byte sum of the path it received. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "spxf.h"
#include "spxinfo.h"
#include "spxmount.h"
#include "spxn_rom.h"
#include "proof_http.h"

#define BASE "http://" SPX_PROOF_HTTP_HOST
#define QUERY "/signed?key="

static const struct spxmount_spec remote = {"http", SPX_PROOF_HTTP_HOST, "/", "", ""};
static const uint16_t sizes[] = {100, 127, 128, 131, 132, 255, 256, 400, 507};
static char url[SPXF_LONG_PATH_SIZE], line[64], got[16], want[16];

extern void con_putc(uint8_t c) SPXN_FASTCALL;
static void say(const char *text)
{
    printf("%s\n", text);
    while (*text) con_putc((uint8_t)*text++);
    con_putc('\n');
}

/* Build prefix + an n-byte absolute URL, or a name relative to the mount.
   Return the byte sum of the path the server must receive. */
static uint16_t build(const char *prefix, uint16_t n, uint8_t relative)
{
    uint16_t i, sum = relative ? '/' : 0;
    char *name = url + strlen(prefix);

    strcpy(url, prefix);
    strcpy(name, relative ? &QUERY[1] : BASE QUERY);
    for (i = (uint16_t)strlen(name); i < n; ++i) name[i] = (char)('A' + i % 23u);
    name[n] = 0;
    for (i = relative ? 0 : sizeof BASE - 1u; i < n; ++i) sum += (uint8_t)name[i];
    return sum;
}

static uint8_t try_open(const char *prefix, uint16_t n, uint8_t relative)
{
    uint16_t sum = build(prefix, n, relative), again;
    int16_t fd = spxf_open_long(url, SPXF_RDONLY, 0), count;

    if (fd < 0) {
        sprintf(line, "FAIL OPEN %u ERR %d ROM %u", n, fd, (unsigned)spxn_rom_error());
        say(line);
        return 0;
    }
    memset(got, 0, sizeof got);
    count = spxf_read((uint8_t)fd, got, sizeof got - 1u);
    if (spxf_close((uint8_t)fd) != 0) { say("FAIL CLOSE"); return 0; }
    sprintf(want, "%05u %05u", (unsigned)(relative ? n + 1u : n - (sizeof BASE - 1u)), sum);
    for (again = 0; url[again]; ++again) ;
    if (count != 11 || strcmp(got, want) || again != n + strlen(prefix)) {
        sprintf(line, "FAIL READ %u GOT %s", n, got);
        say(line);
        return 0;
    }
    sprintf(line, "OK %u %s", n, got);
    say(line);
    return 1;
}

int main(void)
{
    char version[SPXINFO_VERSION_SIZE];
    uint8_t i, ok = 1;

    say("LONG OPEN PROOF");
    if (spxinfo_version(version) != SPXN_OK) { say("FAIL FIRMWARE QUERY"); return 1; }
    say(version);
    (void)spxmount_unmount(3);
    if (spxmount_mount(3, &remote) != SPXN_OK) { say("FAIL HTTP MOUNT"); return 1; }
    if (!spxinfo_has_beta2()) {
        (void)build("3:", 128, 0);
        ok = spxf_open_long(url, SPXF_RDONLY, 0) == SPXN_ENOTSUP;
        say(ok ? "PASS LONG OPEN REFUSED" : "FAIL LONG OPEN REFUSAL");
        (void)spxmount_unmount(3);
        return !ok;
    }
    for (i = 0; i < sizeof sizes / sizeof sizes[0]; ++i) ok &= try_open("3:", sizes[i], 0);
    ok &= try_open("3:", 128, 1);
    ok &= try_open("3:", 254, 1);      /* 255 with the leading slash */
    if (spxf_select_slot(3) != SPXN_OK || !try_open("", 507, 0)) ok = 0;
    (void)spxf_select_slot(0);
    if (spxmount_unmount(3) != SPXN_OK) { say("FAIL UNMOUNT"); ok = 0; }
    say(ok ? "PASS LONG OPEN" : "FAIL LONG OPEN");
    return !ok;
}
