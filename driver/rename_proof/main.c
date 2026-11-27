/* Three-boot hardware proof: public RENAME onto an existing destination. */

#include <stdint.h>
#include <stdio.h>

#include "spxf.h"
#include "spxn.h"
#include "spxn_rom.h"

#define PHASE_NONE    0u
#define PHASE_ARMED   1u
#define PHASE_RENAMED 2u
#define PHASE_BAD     255u

#ifdef SPXF_ATOMIC_PROOF
#define PROOF_TITLE "SPX ATOMIC Q14"
#define ACTION_LABEL "ATOMIC REPLACE"
extern uint8_t spxf_replace_last_stage;
static const char source[] = "/q14-ar-tmp";
static const char destination[] = "/q14-ar-dst";
static const char control[] = "/q14-ar-ctl";
static const char *const replace_stages[] = {
    "STAGE", "UNLINK", "OPEN", "WRITE", "VCLOSE", "CHMOD", "RENAME",
    "VERIFY TEMP", "VERIFY TARGET", "UNSHADOW"
};
#else
#define PROOF_TITLE "SPX RENAME Q13"
#define ACTION_LABEL "RENAME EXISTING"
static const char source[] = "/q13-rn-src";
static const char destination[] = "/q13-rn-dst";
static const char control[] = "/q13-rn-ctl";
#endif

/* Distinct lengths so LSEEK_END separates OLD from NEW without an EOF read. */
static const uint8_t old_payload[] = {
    'O', 'L', 'D', ':',
    '0', '1', '2', '3', '4', '5', '6', '7', '8', '9', 'A', 'B', 'C', 'D', 'E', 'F'
};
static const uint8_t new_payload[] = {
    'N', 'E', 'W', ':',
    'F', 'E', 'D', 'C', 'B', 'A', '9', '8', '7', '6', '5', '4', '3', '2', '1', '0',
    ':', 'C', 'O', 'M', 'P', 'L', 'E', 'T', 'E'
};
#ifdef SPXF_ATOMIC_PROOF
/* 'Q'^'1'^'4'^phase^0xFF in the last byte. */
static const uint8_t control_armed[] = { 'Q', '1', '4', 'A', 0xEA };
static const uint8_t control_renamed[] = { 'Q', '1', '4', 'R', 0xF9 };
#else
/* 'Q'^'1'^'3'^phase^0xFF in the last byte. */
static const uint8_t control_armed[] = { 'Q', '1', '3', 'A', 0xED };
static const uint8_t control_renamed[] = { 'Q', '1', '3', 'R', 0xFE };
#endif

static uint8_t scratch[32];

static uint8_t same_bytes(const uint8_t *left, const uint8_t *right,
                          uint16_t length)
{
    while (length != 0u) {
        if (*left++ != *right++) return 0u;
        --length;
    }
    return 1u;
}

static uint8_t require_idle(const char *label)
{
    uint8_t n = spxf_open_count();

    if (n == 0u) return 1u;
    printf("FAIL %s HANDLES %u\n", label, (unsigned)n);
    return 0u;
}

static void print_len(const char *label, uint32_t size, uint16_t expected)
{
    printf("FAIL %s LEN %04X:%04X EXPECT %u\n", label,
           (unsigned)(size >> 16), (unsigned)size, (unsigned)expected);
}

static uint8_t close_fd(uint8_t fd, const char *label)
{
    if (spxf_close(fd) != SPXN_OK) {
        printf("FAIL %s CLOSE ROM %u\n", label, (unsigned)spxn_rom_error());
        return 0u;
    }
    return require_idle(label);
}

/* Length comes from LSEEK_END. READ requests exactly that expected size. */
static uint8_t verify_exact(const char *path, const uint8_t *expected,
                            uint16_t length, const char *label)
{
    uint32_t position = 0xFFFFFFFFUL;
    int16_t fd;
    int16_t count;

    if (length > (uint16_t)sizeof scratch) {
        printf("FAIL %s BUFFER\n", label);
        return 0u;
    }
    if (!require_idle(label)) return 0u;

    fd = spxf_open(path, SPXF_RDONLY, 0);
    if (fd < 0) {
        printf("FAIL %s OPEN ROM %u\n", label, (unsigned)spxn_rom_error());
        return 0u;
    }
    if (spxf_open_count() != 1u) {
        printf("FAIL %s HANDLES %u\n", label, (unsigned)spxf_open_count());
        (void)spxf_close((uint8_t)fd);
        return 0u;
    }

    if (spxf_seek((uint8_t)fd, 0, SPXF_SEEK_END, &position) != SPXN_OK) {
        printf("FAIL %s LSEEK END ROM %u\n", label,
               (unsigned)spxn_rom_error());
        (void)spxf_close((uint8_t)fd);
        return 0u;
    }
    if (position != (uint32_t)length) {
        print_len(label, position, length);
        (void)spxf_close((uint8_t)fd);
        return 0u;
    }

    if (spxf_seek((uint8_t)fd, 0, SPXF_SEEK_SET, &position) != SPXN_OK) {
        printf("FAIL %s LSEEK SET ROM %u\n", label,
               (unsigned)spxn_rom_error());
        (void)spxf_close((uint8_t)fd);
        return 0u;
    }
    if (position != 0u) {
        printf("FAIL %s POS %04X:%04X\n", label,
               (unsigned)(position >> 16), (unsigned)position);
        (void)spxf_close((uint8_t)fd);
        return 0u;
    }

    count = spxf_read((uint8_t)fd, scratch, length);
    if (count < 0) {
        printf("FAIL %s READ ROM %u\n", label, (unsigned)spxn_rom_error());
        (void)spxf_close((uint8_t)fd);
        return 0u;
    }
    if (count != (int16_t)length) {
        printf("FAIL %s SHORT %u\n", label, (unsigned)count);
        (void)spxf_close((uint8_t)fd);
        return 0u;
    }
    if (!same_bytes(scratch, expected, length)) {
        printf("FAIL %s BYTES\n", label);
        (void)spxf_close((uint8_t)fd);
        return 0u;
    }
    return close_fd((uint8_t)fd, label);
}

static uint8_t path_present(const char *path, const char *label)
{
    int16_t fd;

    if (!require_idle(label)) return 1u;
    fd = spxf_open(path, SPXF_RDONLY, 0);
    if (fd < 0) return 0u;
    if (spxf_open_count() != 1u) {
        printf("FAIL %s HANDLES %u\n", label, (unsigned)spxf_open_count());
        (void)spxf_close((uint8_t)fd);
        return 1u;
    }
    if (!close_fd((uint8_t)fd, label)) return 1u;
    return 1u;
}

static uint8_t require_absent(const char *path, const char *label)
{
    if (path_present(path, label)) {
        printf("FAIL %s PRESENT\n", label);
        return 0u;
    }
    return require_idle(label);
}

static uint8_t write_committed(const char *path, const uint8_t *payload,
                               uint16_t length, const char *label)
{
    int16_t fd;
    int16_t count;

    if (!require_idle(label)) return 0u;
    fd = spxf_open(path, SPXF_WRONLY | SPXF_CREAT | SPXF_TRUNC, 0);
    if (fd < 0) {
        printf("FAIL CREATE %s ROM %u\n", label, (unsigned)spxn_rom_error());
        return 0u;
    }
    if (spxf_open_count() != 1u) {
        printf("FAIL CREATE %s HANDLES %u\n", label,
               (unsigned)spxf_open_count());
        (void)spxf_close((uint8_t)fd);
        return 0u;
    }
    count = spxf_write((uint8_t)fd, payload, length);
    if (count != (int16_t)length) {
        if (count < 0)
            printf("FAIL WRITE %s ROM %u\n", label,
                   (unsigned)spxn_rom_error());
        else
            printf("FAIL WRITE %s SHORT %u\n", label, (unsigned)count);
        (void)spxf_close((uint8_t)fd);
        return 0u;
    }
    if (!close_fd((uint8_t)fd, label)) return 0u;
    if (spxf_commit(path) != SPXN_OK) {
        printf("FAIL COMMIT %s ROM %u\n", label, (unsigned)spxn_rom_error());
        return 0u;
    }
    return 1u;
}

/* Flash-backed path: overwrite in place. A second commit is EIO ($03). */
static uint8_t rewrite_inplace(const char *path, const uint8_t *payload,
                               uint16_t length, const char *label)
{
    int16_t fd;
    int16_t count;

    if (!require_idle(label)) return 0u;
    fd = spxf_open(path, SPXF_WRONLY, 0);
    if (fd < 0) {
        printf("FAIL OPEN %s ROM %u\n", label, (unsigned)spxn_rom_error());
        return 0u;
    }
    if (spxf_open_count() != 1u) {
        printf("FAIL OPEN %s HANDLES %u\n", label,
               (unsigned)spxf_open_count());
        (void)spxf_close((uint8_t)fd);
        return 0u;
    }
    count = spxf_write((uint8_t)fd, payload, length);
    if (count != (int16_t)length) {
        if (count < 0)
            printf("FAIL WRITE %s ROM %u\n", label,
                   (unsigned)spxn_rom_error());
        else
            printf("FAIL WRITE %s SHORT %u\n", label, (unsigned)count);
        (void)spxf_close((uint8_t)fd);
        return 0u;
    }
    return close_fd((uint8_t)fd, label);
}

static uint8_t load_phase(void)
{
    uint32_t position = 0xFFFFFFFFUL;
    int16_t fd;
    int16_t count;

    if (!require_idle("CONTROL")) return PHASE_BAD;
    fd = spxf_open(control, SPXF_RDONLY, 0);
    if (fd < 0) return PHASE_NONE;
    if (spxf_open_count() != 1u) {
        printf("FAIL CONTROL HANDLES %u\n", (unsigned)spxf_open_count());
        (void)spxf_close((uint8_t)fd);
        return PHASE_BAD;
    }
    if (spxf_seek((uint8_t)fd, 0, SPXF_SEEK_END, &position) != SPXN_OK) {
        printf("FAIL CONTROL LSEEK END ROM %u\n",
               (unsigned)spxn_rom_error());
        (void)spxf_close((uint8_t)fd);
        return PHASE_BAD;
    }
    if (position != (uint32_t)sizeof control_armed) {
        print_len("CONTROL", position, (uint16_t)sizeof control_armed);
        (void)spxf_close((uint8_t)fd);
        return PHASE_BAD;
    }
    if (spxf_seek((uint8_t)fd, 0, SPXF_SEEK_SET, &position) != SPXN_OK ||
        position != 0u) {
        printf("FAIL CONTROL LSEEK SET ROM %u\n",
               (unsigned)spxn_rom_error());
        (void)spxf_close((uint8_t)fd);
        return PHASE_BAD;
    }
    count = spxf_read((uint8_t)fd, scratch, (uint16_t)sizeof control_armed);
    if (count != (int16_t)sizeof control_armed) {
        if (count < 0)
            printf("FAIL CONTROL READ ROM %u\n",
                   (unsigned)spxn_rom_error());
        else
            printf("FAIL CONTROL SHORT %u\n", (unsigned)count);
        (void)spxf_close((uint8_t)fd);
        return PHASE_BAD;
    }
    if (!close_fd((uint8_t)fd, "CONTROL")) return PHASE_BAD;
    if (same_bytes(scratch, control_armed, (uint16_t)sizeof control_armed))
        return PHASE_ARMED;
    if (same_bytes(scratch, control_renamed, (uint16_t)sizeof control_renamed))
        return PHASE_RENAMED;
    printf("FAIL CONTROL INVALID\n");
    return PHASE_BAD;
}

static uint8_t setup_proof(void)
{
    printf("PHASE SETUP\n");
    if (path_present(destination, "OLD") || path_present(source, "NEW")) {
        printf("FAIL STALE PROOF PATHS\n");
        return 0u;
    }
    if (!write_committed(destination, old_payload,
                         (uint16_t)sizeof old_payload, "OLD"))
        return 0u;
#ifndef SPXF_ATOMIC_PROOF
    if (!write_committed(source, new_payload,
                         (uint16_t)sizeof new_payload, "NEW"))
        return 0u;
#endif
    if (!write_committed(control, control_armed,
                         (uint16_t)sizeof control_armed, "CONTROL"))
        return 0u;
    if (!verify_exact(destination, old_payload,
                      (uint16_t)sizeof old_payload, "OLD") ||
        !verify_exact(control, control_armed,
                      (uint16_t)sizeof control_armed, "CONTROL")) {
        printf("FAIL SETUP VERIFY\n");
        return 0u;
    }
#ifdef SPXF_ATOMIC_PROOF
    if (!require_absent(source, "TEMP")) return 0u;
#else
    if (!verify_exact(source, new_payload,
                      (uint16_t)sizeof new_payload, "NEW")) return 0u;
#endif

    printf("SETUP PASS 1/3\n");
#ifdef SPXF_ATOMIC_PROOF
    printf("OLD+CONTROL COMMITTED\n");
#else
    printf("OLD+NEW+CONTROL COMMITTED\n");
#endif
    printf("POWER OFF SPECTRUM\n");
    printf("POWER ON; RUN AGAIN\n");
    return 1u;
}

static uint8_t replace_existing(void)
{
    int16_t result;

    printf("PHASE RENAME\n");
    if (!verify_exact(destination, old_payload,
                      (uint16_t)sizeof old_payload, "OLD") ||
        !verify_exact(control, control_armed,
                      (uint16_t)sizeof control_armed, "CONTROL")) {
        printf("FAIL PRECONDITION\n");
        return 0u;
    }
#ifdef SPXF_ATOMIC_PROOF
    if (!require_absent(source, "TEMP")) return 0u;
#else
    if (!verify_exact(source, new_payload,
                      (uint16_t)sizeof new_payload, "NEW")) return 0u;
#endif
    printf("PRECONDITION PASS\n");
    printf(ACTION_LABEL "\n");
    if (!require_idle("RENAME")) return 0u;
    spxn_rom_error_clear();
#ifdef SPXF_ATOMIC_PROOF
    result = spxf_replace_atomic(destination, source, new_payload,
                                 (uint16_t)sizeof new_payload);
#else
    result = spxf_rename(source, destination);
#endif
    if (result != SPXN_OK) {
#ifdef SPXF_ATOMIC_PROOF
        {
            uint8_t stage = spxf_replace_last_stage;
            if (stage >= sizeof replace_stages / sizeof replace_stages[0]) stage = 0;
            printf("FAIL %s ROM %u\n", replace_stages[stage], (unsigned)spxn_rom_error());
        }
#else
        printf("FAIL RENAME ROM %u\n", (unsigned)spxn_rom_error());
#endif
        return 0u;
    }
    if (!require_absent(source, "SOURCE")) return 0u;
    if (!verify_exact(destination, new_payload,
                      (uint16_t)sizeof new_payload, "TARGET")) {
        printf("FAIL POST-RENAME\n");
        return 0u;
    }
    if (!rewrite_inplace(control, control_renamed,
                         (uint16_t)sizeof control_renamed, "CONTROL") ||
        !verify_exact(control, control_renamed,
                      (uint16_t)sizeof control_renamed, "CONTROL")) {
        printf("FAIL CONTROL UPDATE\n");
        return 0u;
    }

#ifdef SPXF_ATOMIC_PROOF
    printf("ATOMIC PASS 2/3\n");
#else
    printf("RENAME PASS 2/3\n");
#endif
    printf("TARGET NEW EXACT\n");
    printf("SOURCE ABSENT\n");
    printf("POWER OFF SPECTRUM\n");
    printf("POWER ON; RUN AGAIN\n");
    return 1u;
}

static uint8_t verify_durable(void)
{
    printf("PHASE DURABLE\n");
    printf("VERIFY AFTER POWER CYCLE\n");
    if (!require_absent(source, "SOURCE")) return 0u;
    if (!verify_exact(destination, new_payload,
                      (uint16_t)sizeof new_payload, "TARGET") ||
        !verify_exact(control, control_renamed,
                      (uint16_t)sizeof control_renamed, "CONTROL")) {
        printf("FAIL DURABLE BYTES\n");
        return 0u;
    }
    printf("TARGET NEW EXACT\n");
    printf("SOURCE ABSENT\n");
    printf("DURABLE PASS 3/3\n");
    printf("PASS OBSERVED\n");
    return 1u;
}

int main(void)
{
    uint8_t phase;

    printf(PROOF_TITLE "\n");
    printf("FW MIN 0.9-6FC153A3\n");
    if (spxn_rom_detect() != 1) {
        printf("FAIL DETECT\n");
        return 1;
    }
    if (spxf_select_slot(0) != SPXN_OK) {
        printf("FAIL SELECT S0 ROM %u\n", (unsigned)spxn_rom_error());
        return 1;
    }
    if (!require_idle("START")) return 1;

    phase = load_phase();
    if (phase == PHASE_BAD) return 1;
    if (phase == PHASE_NONE) return setup_proof() ? 0 : 1;
    if (phase == PHASE_ARMED) return replace_existing() ? 0 : 1;
    if (phase == PHASE_RENAMED) return verify_durable() ? 0 : 1;

    printf("FAIL INCONSISTENT PATHS\n");
    return 1;
}
