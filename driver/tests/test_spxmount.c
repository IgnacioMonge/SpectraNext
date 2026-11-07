#include <assert.h>
#include <string.h>
#include <stdint.h>
#include <stdio.h>

#include "../spxmount.h"
#include "../spxn_rom.h"
#include "fake_rom.h"

static const char protocol[] = "https";
static const char host[] = "example.com";
static const char path[] = "/assets";
static const char empty[] = "";
static const struct spxmount_spec spec = {
    protocol, host, path, empty, empty
};

static void reset(void)
{
    fake_rom_reset(1);
}

static void test_mount_passes_slot_and_exact_descriptor(void)
{
    struct rom_step s = { 0 };

    reset();
    s.addr = ROM_MOUNT;
    s.check_a = 1;
    s.want_a = 3;
    s.check_hl = 1;
    s.want_hl = (uint16_t)(uintptr_t)&spec;
    fake_rom_expect(s);

    assert(spxmount_mount(3, &spec) == SPXN_OK);
    assert(spec.protocol == protocol);
    assert(spec.host == host);
    assert(spec.path == path);
    assert(spec.user == empty);
    assert(spec.password == empty);
    assert(fake_rom_drained());
}

static void test_mount_distinguishes_unknown_protocol_and_rom_error(void)
{
    struct rom_step s = { 0 };

    reset();
    s.addr = ROM_MOUNT;
    s.zero = 1;
    fake_rom_expect(s);
    assert(spxmount_mount(3, &spec) == SPXN_ENOTSUP);

    s.zero = 0;
    s.carry = 1;
    s.out_a = 0x23;
    fake_rom_expect(s);
    assert(spxmount_mount(3, &spec) == SPXN_EROM);
    assert(spxn_rom_error() == 0x23u);

    /* Firmware 1.4 reports both through carry from the page-0 dispatcher. */
    s.out_a = 0x2B;
    fake_rom_expect(s);
    assert(spxmount_mount(3, &spec) == SPXN_ENOTSUP);
    s.out_a = 0x2A;
    fake_rom_expect(s);
    assert(spxmount_mount(3, &spec) == SPXMOUNT_EBUSY);
    assert(fake_rom_drained());
}

static void test_info_calls_xfs_module(void)
{
    char uri[SPXMOUNT_URI_MAX];
    struct rom_step s = { 0 };

    reset();
    s.addr = ROM_MODULECALL;
    s.check_a = 1;
    s.want_a = 2;
    s.check_bc = 1;
    s.want_bc = 2;
    s.check_de = 1;
    s.want_de = (uint16_t)(uintptr_t)uri;
    s.check_hl = 1;
    s.want_hl = 0x3DFF;
    fake_rom_expect(s);
    memset(uri, 'x', sizeof uri);
    assert(spxmount_info(2, uri) == SPXN_OK);
    assert(uri[SPXMOUNT_URI_MAX - 1u] == '\0');

    s = (struct rom_step){ 0 };
    s.addr = ROM_MODULECALL;
    s.carry = 1;
    fake_rom_expect(s);
    assert(spxmount_info(1, uri) == SPXN_EROM);
    assert(spxmount_info(4, uri) == SPXN_EINVAL);
    assert(spxmount_info(0, 0) == SPXN_EINVAL);
    assert(fake_rom_drained());
}

static void test_unmount_uses_slot_in_a(void)
{
    struct rom_step s = { 0 };

    reset();
    s.addr = ROM_UMOUNT;
    s.check_a = 1;
    s.want_a = 3;
    fake_rom_expect(s);
    assert(spxmount_unmount(3) == SPXN_OK);

    s.carry = 1;
    s.out_a = 0xFE;
    fake_rom_expect(s);
    assert(spxmount_unmount(3) == SPXN_EROM);
    assert(spxn_rom_error() == 0xFEu);
    assert(fake_rom_drained());
}

static void test_arguments_are_rejected_before_rom(void)
{
    struct spxmount_spec bad = spec;

    reset();
    assert(spxmount_mount(4, &spec) == SPXN_EINVAL);
    assert(spxmount_mount(0, 0) == SPXN_EINVAL);
    bad.protocol = 0;
    assert(spxmount_mount(0, &bad) == SPXN_EINVAL);
    bad = spec; bad.host = 0;
    assert(spxmount_mount(0, &bad) == SPXN_EINVAL);
    bad = spec; bad.path = 0;
    assert(spxmount_mount(0, &bad) == SPXN_EINVAL);
    bad = spec; bad.user = 0;
    assert(spxmount_mount(0, &bad) == SPXN_EINVAL);
    bad = spec; bad.password = 0;
    assert(spxmount_mount(0, &bad) == SPXN_EINVAL);
    assert(spxmount_unmount(4) == SPXN_EINVAL);
    assert(fake_rom_drained());
}

int main(void)
{
    test_mount_passes_slot_and_exact_descriptor();
    test_mount_distinguishes_unknown_protocol_and_rom_error();
    test_info_calls_xfs_module();
    test_unmount_uses_slot_in_a();
    test_arguments_are_rejected_before_rom();
    printf("all mount rules hold\n");
    return 0;
}
