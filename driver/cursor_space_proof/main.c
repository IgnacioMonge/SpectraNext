/* Same TAP on the reviewed stable and beta cartridge, using a private RAM XFS directory. */
#include <string.h>
#include "spxf.h"
#include "spxengine_async.h"
#include "spxinfo.h"
#include "spxmount.h"

extern void con_putc(uint8_t c) SPXN_FASTCALL;
#define DIR "/SPX016"
#define ZIP DIR "/in.zip"
#define PNG DIR "/in.png"
#define EXTRACT DIR "/out.png"
#define SCR DIR "/out.scr"

/* Stored ZIP member a.png: an 8x8 black/white striped PNG at offset 35. */
static const uint8_t archive[] = {
    0x50, 0x4b, 0x03, 0x04, 0x14, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x21, 0x5c, 0x13, 0x77,
    0x2c, 0xc5, 0x47, 0x00, 0x00, 0x00, 0x47, 0x00, 0x00, 0x00, 0x05, 0x00, 0x00, 0x00, 0x61, 0x2e,
    0x70, 0x6e, 0x67, 0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0x00, 0x00, 0x00, 0x0d, 0x49,
    0x48, 0x44, 0x52, 0x00, 0x00, 0x00, 0x08, 0x00, 0x00, 0x00, 0x08, 0x08, 0x00, 0x00, 0x00, 0x00,
    0xe1, 0x64, 0xe1, 0x57, 0x00, 0x00, 0x00, 0x0e, 0x49, 0x44, 0x41, 0x54, 0x78, 0x9c, 0x63, 0x60,
    0xf8, 0x0f, 0x85, 0x94, 0x31, 0x00, 0x6c, 0x14, 0x1f, 0xe1, 0xb4, 0x01, 0x2d, 0x06, 0x00, 0x00,
    0x00, 0x00, 0x49, 0x45, 0x4e, 0x44, 0xae, 0x42, 0x60, 0x82, 0x50, 0x4b, 0x01, 0x02, 0x14, 0x00,
    0x14, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x21, 0x5c, 0x13, 0x77, 0x2c, 0xc5, 0x47, 0x00,
    0x00, 0x00, 0x47, 0x00, 0x00, 0x00, 0x05, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x80, 0x01, 0x00, 0x00, 0x00, 0x00, 0x61, 0x2e, 0x70, 0x6e, 0x67, 0x50, 0x4b, 0x05,
    0x06, 0x00, 0x00, 0x00, 0x00, 0x01, 0x00, 0x01, 0x00, 0x33, 0x00, 0x00, 0x00, 0x6a, 0x00, 0x00,
    0x00, 0x00, 0x00,
};
#define PNG_DATA (archive + 35)
#define PNG_SIZE 71
static char name[256], other[256];

static void line(const char *s)
{
    while (*s) con_putc((uint8_t)*s++);
    con_putc(10);
}

static int write_file(const char *path, const void *data, uint16_t size)
{
    int16_t fd = spxf_open(path, SPXF_WRONLY | SPXF_CREAT | SPXF_TRUNC, 0);
    int16_t written;
    if (fd < 0) return 0;
    written = spxf_write((uint8_t)fd, data, size);
    return spxf_close((uint8_t)fd) == SPXN_OK && written == size;
}

static int replay(void)
{
    struct spxf_dirpos pos;
    int16_t d = spxf_opendir(DIR);
    int ok;
    if (d < 0) return 0;
    ok = spxf_readdir(d, name) == SPXN_OK && spxf_telldir(d, &pos) == SPXN_OK &&
         spxf_readdir(d, other) == SPXN_OK && strcmp(name, other) != 0 &&
         spxf_seekdir(d, &pos) == SPXN_OK && spxf_readdir(d, name) == SPXN_OK &&
         strcmp(name, other) == 0;
    return spxf_closedir(d) == SPXN_OK && ok;
}

static int16_t engine(const char *in, const char *out, const char *op)
{
    uint16_t budget = 500;
    int16_t r = spxengine_async(in, out, op);
    if (r != SPXN_OK) return r;
    while (budget--) {
        r = spxengine_result();
        if (r != SPXENGINE_PENDING) return r;
        __asm
            halt
        __endasm;
    }
    return SPXENGINE_PENDING;
}

static int check_output(const char *path, uint32_t size, const uint8_t *expected)
{
    uint32_t end;
    int16_t fd = spxf_open(path, SPXF_RDONLY, 0);
    int ok;
    if (fd < 0) return 0;
    ok = spxf_seek(fd, 0, SPXF_SEEK_END, &end) == SPXN_OK && end == size;
    if (ok && expected)
        ok = spxf_seek(fd, 0, SPXF_SEEK_SET, &end) == SPXN_OK &&
             spxf_read(fd, name, PNG_SIZE) == PNG_SIZE && !memcmp(name, expected, PNG_SIZE);
    return spxf_close(fd) == SPXN_OK && ok;
}

int main(void)
{
    uint32_t total = 0, avail = 0;
    int beta;
    int16_t fd;
    if (spxinfo_version(name) != SPXN_OK) goto fail;
    line(name);
    /* The 1.6 OTA embeds the earlier controller identity in operation 15. */
    beta = !strcmp(name, "1.5-64bb0624") || !strcmp(name, "2.0-79607872");
    if (!beta && strcmp(name, "1.5-540277fd")) goto fail;
    if (spxf_select_slot(0) || spxmount_info(0, name) || strcmp(name, "xfs://ram/"))
        goto fail;
    fd = spxf_opendir(DIR);
    if (fd >= 0) {
        spxf_closedir(fd);
        line("PROOF DIRECTORY ALREADY EXISTS");
        goto fail;
    }
    if (spxf_mkdir(DIR) || !write_file(ZIP, archive, sizeof archive) ||
        !write_file(PNG, PNG_DATA, PNG_SIZE) || !replay()) goto fail;
    line("OK CURSOR");
    if (beta) {
        if (spxf_space(0, SPXF_SPACE_TOTAL, &total) || !total ||
            spxf_space(0, SPXF_SPACE_FREE, &avail) || avail > total) goto fail;
        line("OK CAPACITY");
        if (engine("0:" ZIP, EXTRACT, "zip extract 'a.png'") != SPXENGINE_DONE ||
            !check_output(EXTRACT, PNG_SIZE, PNG_DATA)) goto fail;
        line("OK ZIP CONTENT");
        if (engine("0:" EXTRACT, SCR, SPXENGINE_IMAGE_SCR) != SPXENGINE_DONE ||
            !check_output(SCR, 6912, 0)) goto fail;
        line("OK IMAGE SCR");
        if (spxf_unlink(SCR) || spxf_unlink(EXTRACT)) goto fail;
    } else {
        if (spxf_space(0, SPXF_SPACE_TOTAL, &total) != SPXN_ENOTSUP ||
            spxf_space(0, SPXF_SPACE_FREE, &avail) != SPXN_ENOTSUP ||
            engine("0:" PNG, SCR, SPXENGINE_IMAGE_SCR) != SPXENGINE_EENGINE) goto fail;
        line("OK STABLE FALLBACK");
    }
    if (spxf_unlink(ZIP) || spxf_unlink(PNG) || spxf_rmdir(DIR)) goto fail;
    line("PASS XFS CURSOR AND ENGINE");
    return 0;
fail:
    line("FAIL XFS CURSOR AND ENGINE");
    return 1;
}
