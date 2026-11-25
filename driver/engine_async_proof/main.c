/* Channel-1 proof with local XFS or an optional delayed HTTP fixture. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "spxengine_async.h"
#include "spxf.h"
#include "spxn_rom.h"
#ifdef SPXENGINE_ASYNC_LATENCY
#include "spxmount.h"
#endif

#define INPUT "async-in.json"
#define OUTPUT "async-out.bin"
#ifndef SPXENGINE_ASYNC_LATENCY
static const char json[] = "{\"answer\":42}";
#endif
static const uint8_t expected[] = { 2,0,'1',0,3,0,'4','2',0 };
static uint8_t data[16];
#ifndef SPXENGINE_ASYNC_LATENCY
static uint8_t ip[4];
#endif
extern void con_putc(uint8_t c) SPXN_FASTCALL;

static void say(const char *s)
{
    printf("%s\n", s);
    while (*s) con_putc((uint8_t)*s++);
    con_putc('\n');
}

static int fail(const char *where)
{
    say(where);
#ifdef SPXENGINE_ASYNC_LATENCY
    say("FAIL ENGINE ASYNC LATENCY");
#else
    say("FAIL ENGINE ASYNC");
#endif
    return 1;
}

#ifndef SPXENGINE_ASYNC_LATENCY
static int16_t finish(void)
{
    uint16_t budget = 500u;
    int16_t result;
    while (budget--) {
        result = spxengine_result();
        if (result != SPXENGINE_PENDING) return result;
        /* The application resumes between polls, with the cart out and IM1
           running. Deadline bounds this proof; API itself never waits. */
        __asm
            halt
        __endasm;
    }
    return SPXN_ESENDSTALL;
}

int main(void)
{
    int16_t fd, result;

    say("SPXENGINE ASYNC PROOF");
    if (spxn_rom_detect() != 1) return fail("DETECT");
    if (spxengine_result() != SPXN_EBADSTATE) return fail("IDLE");
    if (spxf_select_slot(0) != SPXN_OK) return fail("SELECT");
    (void)spxf_unlink(INPUT);
    (void)spxf_unlink(OUTPUT);
    fd = spxf_open(INPUT, SPXF_WRONLY | SPXF_CREAT | SPXF_TRUNC, 0);
    if (fd < 0) return fail("INPUT OPEN");
    result = spxf_write((uint8_t)fd, json, sizeof json - 1u);
    if (spxf_close((uint8_t)fd) != SPXN_OK || result != sizeof json - 1u)
        return fail("INPUT WRITE");
    result = spxengine_async("0:" INPUT, OUTPUT, "jsonpath $.answer");
    if (result != SPXN_OK) return fail("SUBMIT");
    if (spxengine_async("0:" INPUT, OUTPUT, "cp") != SPXN_EBADSTATE)
        return fail("DOUBLE SUBMIT");
    /* Channel 0 may overwrite its whole payload while channel 1 owns a job. */
    spxn_regs.a = 0;
    spxn_regs.de = (uint16_t)(uintptr_t)ip;
    if (spxn_rom_ixcall(ROM_SPECTRANEXT) & ROM_CARRY)
        return fail("CHANNEL0 STATUS");
    say("OK CHANNEL0 WHILE CHANNEL1 OWNED");
    if (finish() != SPXENGINE_DONE || spxengine_result() != SPXENGINE_DONE)
        return fail("COMPLETE/CACHE");
    fd = spxf_open(OUTPUT, SPXF_RDONLY, 0);
    if (fd < 0) return fail("OUTPUT OPEN");
    result = spxf_read((uint8_t)fd, data, sizeof data);
    if (spxf_close((uint8_t)fd) != SPXN_OK || result != sizeof expected ||
        memcmp(data, expected, sizeof expected) != 0) return fail("OUTPUT 42");
    say("OK ASYNC OUTPUT 42");
    if (spxengine_async("0:" INPUT, OUTPUT, "no-such-engine") != SPXN_OK)
        return fail("ERROR SUBMIT");
    if (finish() != SPXENGINE_EENGINE || spxn_rom_error() != 0xFFu)
        return fail("ERROR RESULT");
    say("OK ASYNC ENGINE ERROR");
    if (spxengine_async("0:" INPUT, OUTPUT, "jsonpath $.answer") != SPXN_OK ||
        finish() != SPXENGINE_DONE) return fail("REPEAT");
    (void)spxf_unlink(INPUT);
    (void)spxf_unlink(OUTPUT);
    say("PASS ENGINE ASYNC");
    return 0;
}
#else

/* Opt-in emulator diagnostic. One HTTP engine request, with the host serving
   /delayed.json after a one-second delay. Never deploy this loopback mount as
   a hardware test. Mount slot 3 is owned by this standalone proof. */
static const char empty[] = "";
static const struct spxmount_spec remote = {
    "http", "127.0.0.1:18765", "/", empty, empty
};

/* Atomic low-16-bit FRAMES snapshot without DI. The ten-second proof budget
   is far below its wrap period; unsigned differences remain valid at wrap. */
static uint16_t frames(void)
{
    volatile uint8_t *clock = (volatile uint8_t *)0x5C78;
    uint8_t high, low;
    do {
        high = clock[1];
        low = clock[0];
    } while (high != clock[1]);
    return ((uint16_t)high << 8) | low;
}

static void metric(const char *name, uint16_t value)
{
    char line[48];
    sprintf(line, "%s %u", name, (unsigned)value);
    say(line);
}

int main(void)
{
    uint16_t start, submitted, first_started, first_finished = 0u;
    uint16_t now, previous, gap, max_gap = 0u;
    uint16_t first_pending = 0u, last_pending = 0u;
    uint16_t polls = 0u, pending_polls = 0u, foreground_ticks = 0u;
    int16_t fd, result;

    say("SPXENGINE ASYNC LATENCY PROOF");
    if (spxn_rom_detect() != 1) return fail("DETECT");
    if (spxengine_result() != SPXN_EBADSTATE) return fail("IDLE");
    if (spxf_select_slot(0) != SPXN_OK) return fail("SELECT S0");
    (void)spxf_unlink(OUTPUT);
    (void)spxmount_unmount(3u);
    if (spxmount_mount(3u, &remote) != SPXN_OK) return fail("HTTP MOUNT S3");
    say("START SINGLE DELAYED HTTP ENGINE");
    start = frames();
    result = spxengine_async("3:delayed.json", OUTPUT, "jsonpath $.answer");
    submitted = frames();
    if (result != SPXN_OK) {
        (void)spxmount_unmount(3u);
        return fail("SUBMIT");
    }
    previous = submitted;
    first_started = frames();
    do {
        result = spxengine_result();
        now = frames();
        ++polls;
        if (polls == 1u) first_finished = now;
        gap = (uint16_t)(now - previous);
        if (gap > max_gap) max_gap = gap;
        previous = now;
        if (result != SPXENGINE_PENDING) break;
        if (pending_polls == 0u) first_pending = now;
        last_pending = now;
        ++pending_polls;
        /* Actual application work between polls, followed by one IM1 tick. */
        ++foreground_ticks;
        __asm
            halt
        __endasm;
    } while (polls < 500u && (uint16_t)(frames() - submitted) < 500u);

    metric("SUBMIT_FRAMES", (uint16_t)(submitted - start));
    metric("FIRST_POLL_FRAMES", (uint16_t)(first_finished - first_started));
    metric("FIRST_OBSERVATION_FRAMES", (uint16_t)(first_finished - start));
    metric("TOTAL_FRAMES", (uint16_t)(now - start));
    metric("POLLS", polls);
    metric("PENDING_POLLS", pending_polls);
    metric("FOREGROUND_TICKS", foreground_ticks);
    metric("PENDING_FRAMES", (uint16_t)(last_pending - first_pending));
    metric("MAX_FRAME_GAP", max_gap);
    /* A timeout retains channel ownership; avoid controller cleanup then. */
    if (result == SPXENGINE_PENDING) return fail("PENDING DEADLINE");
    (void)spxmount_unmount(3u);
    if (result != SPXENGINE_DONE) return fail("ENGINE RESULT");
    fd = spxf_open(OUTPUT, SPXF_RDONLY, 0u);
    if (fd < 0) return fail("OUTPUT OPEN");
    result = spxf_read((uint8_t)fd, data, sizeof data);
    if (spxf_close((uint8_t)fd) != SPXN_OK || result != sizeof expected ||
        memcmp(data, expected, sizeof expected) != 0) return fail("OUTPUT 42");
    (void)spxf_unlink(OUTPUT);
    say("OK ASYNC LATENCY OUTPUT 42");
    if (pending_polls < 10u || (uint16_t)(last_pending - first_pending) < 10u)
        return fail("MODEL: NO MEANINGFUL PENDING FOREGROUND OBSERVED");
    if ((uint16_t)(submitted - start) > 2u ||
        (uint16_t)(first_finished - first_started) > 2u || max_gap > 2u)
        return fail("FOREGROUND GAP EXCEEDED TWO FRAMES");
    say("PASS ENGINE ASYNC LATENCY");
    return 0;
}
#endif
