/* Exercise the Q15 verdict across boots using explicit legacy/overlay models.
 * These models validate the proof, not the cartridge implementation. */
#include <assert.h>
#include <stdio.h>
#include <string.h>

#define main persistence_main
#include "../persistence_proof/main.c"
#undef main

struct entry { uint8_t exists, size; uint8_t bytes[32]; };
static struct entry ram[PATH_COUNT], flash[PATH_COUNT];
static uint8_t overlay, error, active, opened_path, writable, dir_position;
static uint16_t file_position;
static unsigned mutations, commit_calls, commit_failure;
static uint8_t short_io, zero_write, zero_read, over_read, over_write;
static uint8_t dir_error, close_error, detection, atomic_volatile, write_error;

void con_putc(uint8_t c) { (void)c; }
int16_t spxn_rom_detect(void) { return detection; }
uint8_t spxn_rom_error(void) { return error; }
void spxn_rom_error_clear(void) { error = 0u; }

static int index_of(const char *path)
{
    int i;
    for (i = 0; i < PATH_COUNT; ++i) if (!strcmp(paths[i], path)) return i;
    assert(!"proof escaped its isolated paths");
    return -1;
}

static int16_t rejected(uint8_t code) { error = code; return SPXN_EROM; }
static struct entry *visible(uint8_t path)
{
    return ram[path].exists ? &ram[path] : &flash[path];
}

uint8_t spxf_open_count(void) { return active != 0u; }
int16_t spxf_select_slot(uint8_t slot) { assert(slot == 0u); return SPXN_OK; }
int16_t spxf_opendir(const char *path)
{
    assert(!strcmp(path, "/") && !active);
    if (dir_error == 1u) return rejected(3u);
    active = 2u; dir_position = 0u;
    return 42;
}
int16_t spxf_readdir(uint8_t fd, char *out)
{
    assert(fd == 42u && active == 2u);
    if (dir_error == 2u) return rejected(3u);
    while (dir_position < PATH_COUNT) {
        uint8_t i = dir_position++;
        if (visible(i)->exists) { strcpy(out, paths[i] + 1); return SPXN_OK; }
    }
    return SPXF_EOF;
}
int16_t spxf_closedir(uint8_t fd)
{
    assert(fd == 42u && active == 2u);
    active = 0u;
    return dir_error == 3u ? rejected(3u) : SPXN_OK;
}
int16_t spxf_open(const char *path, uint16_t flags, uint16_t mode)
{
    uint8_t i = (uint8_t)index_of(path);
    struct entry *e;
    assert(!active && mode == 0u);
    writable = (flags & SPXF_WRONLY) != 0u;
    e = visible(i);
    if (writable) {
        /* 1.1 writes select the writable layer; no implicit copy-up. */
        if (overlay || !flash[i].exists) e = &ram[i];
        if (!e->exists && !(flags & SPXF_CREAT)) return rejected(2u);
        ++mutations;
        e->exists = 1u;
        if (flags & SPXF_TRUNC) e->size = 0u;
    } else if (!e->exists) return rejected(2u);
    active = 1u; opened_path = i; file_position = 0u;
    return 7;
}
static struct entry *opened(void)
{
    if (writable && (overlay || !flash[opened_path].exists)) return &ram[opened_path];
    return visible(opened_path);
}
int16_t spxf_seek(uint8_t fd, int32_t offset, uint8_t whence, uint32_t *position)
{
    assert(fd == 7u && active == 1u && offset >= 0);
    assert(whence == SPXF_SEEK_END || whence == SPXF_SEEK_SET);
    file_position = (uint16_t)offset + (whence == SPXF_SEEK_END ? opened()->size : 0u);
    *position = file_position;
    return SPXN_OK;
}
int16_t spxf_write(uint8_t fd, const void *bytes, uint16_t length)
{
    struct entry *e = opened();
    assert(fd == 7u && active == 1u && writable);
    if (write_error == opened_path + 1u) return rejected(3u);
    if (zero_write) return 0;
    if (over_write) return (int16_t)(length + 1u);
    if (short_io && length > 1u) length = 1u;
    assert(file_position + length <= sizeof e->bytes);
    memcpy(e->bytes + file_position, bytes, length);
    file_position += length;
    if (file_position > e->size) e->size = (uint8_t)file_position;
    return (int16_t)length;
}
int16_t spxf_read(uint8_t fd, void *bytes, uint16_t length)
{
    struct entry *e = opened();
    assert(fd == 7u && active == 1u && !writable);
    /* Proof must never request an extra byte to discover EOF. */
    assert(file_position + length <= e->size);
    if (zero_read) return 0;
    if (over_read) return (int16_t)(length + 1u);
    if (short_io && length > 1u) length = 1u;
    memcpy(bytes, e->bytes + file_position, length);
    file_position += length;
    return (int16_t)length;
}
int16_t spxf_close(uint8_t fd)
{
    assert(fd == 7u && active == 1u);
    active = 0u;
    return close_error ? rejected(3u) : SPXN_OK;
}
int16_t spxf_commit(const char *path)
{
    uint8_t i = (uint8_t)index_of(path);
    assert(!active);
    ++commit_calls; ++mutations;
    if (commit_calls == commit_failure) return rejected(3u);
    if (!ram[i].exists) return rejected(3u);
    flash[i] = ram[i]; ram[i].exists = 0u;
    return SPXN_OK;
}
int16_t spxf_unlink(const char *path)
{
    uint8_t i = (uint8_t)index_of(path);
    assert(i == SHADOW && !active);
    ++mutations;
    if (!ram[i].exists) return rejected(3u);
    ram[i].exists = 0u;
    return SPXN_OK;
}
int16_t spxf_replace_atomic(const char *target, const char *temp,
                           const void *bytes, uint16_t length)
{
    uint8_t i = (uint8_t)index_of(target), t = (uint8_t)index_of(temp);
    assert(i == ATOMIC && t == TEMP && !visible(t)->exists);
    /* The real helper/ROM bridge has a separate existing executable Z80 gate. */
    if (!create_committed(t, bytes, length)) return SPXN_EROM;
    ++mutations;
    if (atomic_volatile) { ram[i] = flash[t]; flash[t].exists = 0u; }
    else { flash[i] = flash[t]; flash[t].exists = 0u; }
    return SPXN_OK;
}

static void reset(uint8_t use_overlay)
{
    memset(ram, 0, sizeof ram); memset(flash, 0, sizeof flash);
    overlay = use_overlay; active = error = 0u; detection = 1u;
    mutations = commit_calls = commit_failure = 0u;
    short_io = zero_write = zero_read = over_read = over_write = 0u;
    dir_error = close_error = atomic_volatile = write_error = 0u;
}
static void boot(void) { assert(!active); memset(ram, 0, sizeof ram); }
static void run(int expected)
{
    assert(persistence_main() == expected);
    assert(!active);
}
static void prepared(uint8_t use_overlay)
{
    reset(use_overlay); run(0); boot();
    assert(flash[ARMED].exists && !flash[RUNNING].exists);
}
static void finished(uint8_t use_overlay)
{
    prepared(use_overlay); run(0); boot();
    assert(flash[DONE].exists);
}

int main(void)
{
    uint8_t mode, i;
    unsigned before;
    for (mode = 0u; mode < 2u; ++mode) {
        reset(mode); short_io = 1u;
        run(0); boot(); run(0); boot(); run(0);
        assert(record[3] == (mode ? 0u : 3u));
        assert(record[4] == (mode ? 0u : 3u));
        assert(record[5] == (mode ? 2u : 0u));
        assert(record[6] == (mode ? 255u : 3u));
        before = mutations; run(0);
        assert(mutations == before);  /* final phase is read-only */
    }
    reset(1u); detection = 0u; run(1); assert(!mutations);
    reset(1u); active = 1u; assert(persistence_main() == 1); assert(active == 1u);
    for (i = 1u; i <= 3u; ++i) {
        reset(1u); dir_error = i; run(1); assert(!mutations);
    }
    reset(1u); ram[OVERWRITE].exists = 1u; run(1); assert(!mutations);
    reset(1u); commit_failure = 1u; run(1); assert(!flash[ARMED].exists);
    /* Failure after RUNNING has been persisted cannot be retried as a new run. */
    prepared(1u); write_error = 1u; run(1); assert(!flash[DONE].exists);
    write_error = 0u; before = mutations; run(1); assert(mutations == before);
    prepared(1u); commit_failure = commit_calls + 2u; run(0);
    boot(); run(1);  /* failed overwrite commit must not become a durable PASS */
    prepared(1u); atomic_volatile = 1u; run(0); boot(); run(1);
    finished(1u); flash[OVERWRITE].bytes[0] ^= 1u; run(1);
    finished(1u); flash[ATOMIC].size++; run(1);
    finished(1u); flash[DONE].bytes[7] ^= 1u; run(1);
    finished(1u); flash[DONE].bytes[3] = 4u; flash[DONE].bytes[7] ^= 4u; run(1);
    finished(1u); flash[ARMED].bytes[0] ^= 1u; run(1);
    prepared(1u); zero_write = 1u; run(1);
    prepared(1u); over_write = 1u; run(1);
    prepared(1u); zero_read = 1u; run(1);
    prepared(1u); over_read = 1u; run(1);
    prepared(1u); close_error = 1u; run(1);
    puts("persistence proof verdicts: PASS");
    return 0;
}
