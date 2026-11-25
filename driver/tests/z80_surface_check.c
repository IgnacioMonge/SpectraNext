/* Link-only target gate for the reusable target-only surfaces.
 *
 * Host tests exercise behavior. This tiny program forces z88dk/SDCC and
 * z80asm to compile and link the public stream, UDP, time and ROM seams with
 * their real calling conventions. It is never deployed or run.
 */

#include "../spxn_stream.h"
#include "../spxudp.h"
#include "../spxtime.h"
#include "../spxf.h"
#include "../spxmount.h"
#include "../spxinfo.h"
#include "../spxwifi.h"
#include "../spxtls.h"
#include "../spxssh.h"
#include "../spxload.h"
#include "../spxengine.h"
#include "../spxmatch.h"

#if SPXN_API_VERSION_MAJOR != 0u || SPXN_API_VERSION_MINOR != 15u || \
    SPXN_API_VERSION_PATCH != 0u || SPXN_API_VERSION != 0x000F00UL
#error unexpected public API version
#endif

static const char empty[] = "";
static const struct spxmount_spec mount_spec = {
    "xfs", "ram", empty, empty, empty
};

void spxn_send_idle(void)
{
}

void spxtime_idle(void)
{
}

int main(void)
{
    int16_t result = spxn_send_all(0, 0u, 0u);
    struct spxinfo info;
    char version[SPXINFO_VERSION_SIZE];
    struct spxwifi_ap ap;
    static const struct spxwifi_credentials credentials = {"test-ap", "", {0}};

    result = (int16_t)(result + spxmatch_socket_index());
    result = (int16_t)(result + spxn_accept());
    result = (int16_t)(result + spxn_accept_single());
    result = (int16_t)(result + spxudp_open(0));
    result = (int16_t)(result + spxtime_sntp(0));
    result = (int16_t)(result + spxmount_mount(4u, &mount_spec));
    result = (int16_t)(result + spxmount_unmount(4u));
    result = (int16_t)(result + spxinfo_read(&info));
    result = (int16_t)(result + spxinfo_version(version));
    result = (int16_t)(result + spxinfo_string(SPXINFO_STRING_MATCH_NAME,
                                               version, sizeof version));
    result = (int16_t)(result + spxwifi_scan());
    result = (int16_t)(result + spxwifi_get_ap(0u, &ap));
    result = (int16_t)(result + spxwifi_connect(&credentials));
    result = (int16_t)(result + spxwifi_disconnect());
    result = (int16_t)(result + spxtls_connect("example.com"));
    result = (int16_t)(result + spxtls_connect_port("example.com", 8883u));
    result = (int16_t)(result + spxssh_connect("user@example.com", 2220u));
    {
        uint32_t loaded;
        char uri[SPXMOUNT_URI_MAX];
        result = (int16_t)(result + spxload_pages("/A", 0u, 0xC0u, 0u, 1u,
                                                  &loaded));
        result = (int16_t)(result + spxmount_info(0u, uri));
    }
    result = (int16_t)(result + spxengine_call("0:input.json", "output.bin",
                                              "jsonpath $.answer"));
    result = (int16_t)(result + spxf_rmdir(empty));
    result = (int16_t)(result + spxf_replace_atomic(0, empty, 0, 0u));
    spxn_rom_error_clear();
    result = (int16_t)(result + spxn_rom_error());
    return (int)result;
}
