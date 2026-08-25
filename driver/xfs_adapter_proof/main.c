#include "../spxf.h"
#include "../spxn.h"
#include "../spxn_rom.h"

#include <stdint.h>
#include <stdio.h>

extern uint8_t esx_handle;
extern uint16_t esx_buf;
extern uint16_t esx_count;
extern uint16_t esx_result;

void esx_freplace(const char *path) __z88dk_fastcall;
void esx_fwrite(void);
uint8_t esx_fclose(void);
void esx_funlink(const char *path) __z88dk_fastcall;
void esx_opendir(const char *path) __z88dk_fastcall;
void esx_mkdir(const char *path) __z88dk_fastcall;
void esx_commit(const char *path) __z88dk_fastcall;

static const char proof_dir[] = "/q10-adapter";
static const char proof_file[] = "/q10-adapter/child";
static const uint8_t payload[] = { 'X', 'F', 'S', '1' };

static void cleanup(void)
{
    esx_funlink(proof_file);
    if (spxf_select_slot(0u) == SPXN_OK) {
        (void)spxf_rmdir(proof_dir);
    }
}

static int fail(const char *phase, uint8_t error)
{
    printf("FAIL %s ROM %02X\n", phase, (unsigned)error);
    cleanup();
    return 1;
}

int main(void)
{
    uint8_t error;

    if (spxn_rom_detect() != 1) {
        puts("FAIL DETECT");
        return 1;
    }

    cleanup();
    esx_mkdir(proof_dir);
    if (!esx_result) {
        return fail("MKDIR", spxn_rom_error());
    }
    esx_commit(proof_dir);
    if (!esx_result) {
        return fail("PARENT COMMIT", spxn_rom_error());
    }
    puts("FLASH PARENT OK");
    esx_opendir(proof_dir);
    if (esx_handle == 0u) {
        return fail("DIR VERIFY", spxn_rom_error());
    }
    if (esx_fclose()) {
        return fail("DIR CLOSE", spxn_rom_error());
    }
    puts("DIR VERIFY OK");

    esx_freplace(proof_file);
    if (esx_handle == 0u || esx_result != 0u) {
        return fail("CREATE", spxn_rom_error());
    }
    esx_buf = (uint16_t)payload;
    esx_count = sizeof(payload);
    esx_fwrite();
    if (esx_result != sizeof(payload)) {
        error = spxn_rom_error();
        (void)esx_fclose();
        return fail("WRITE", error);
    }
    if (esx_fclose()) {
        return fail("FILE CLOSE", spxn_rom_error());
    }
    esx_commit(proof_file);
    if (!esx_result) {
        return fail("CHILD COMMIT", spxn_rom_error());
    }
    puts("FLASH CHILD OK");

    esx_freplace(proof_file);
    if (esx_handle == 0u || esx_result != 1u) {
        return fail("REPLACE EXISTING", spxn_rom_error());
    }
    if (esx_fclose()) {
        return fail("REPLACE CLOSE", spxn_rom_error());
    }
    puts("DIR SCAN EXIST OK");

    cleanup();
    puts("PASS");
    return 0;
}
