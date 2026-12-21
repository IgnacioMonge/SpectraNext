# SDK 2.1 and cartridge firmware 2.1

The author released SDK **2.1** on 2026-12-10. SDK releases now use the
firmware version number. Both OTA channels served `2.1-981cb29b` at that
review and **`2.1-d4450169`** on 2026-12-21. The later build only changes how
the TNFS module parses a mount URL, and the driver admits both.
[Comparison](sources.md#ota-review-2026-12-21). The SDK ships the paged and no-page libraries for named Vault
entries and dual-channel engine calls. The native driver exposes the Vault
functions through its own `sdcc_iy` API. [SDK release](https://github.com/spectranext/spectranext-sdk/releases/tag/2.1) · [Source and image identities](sources.md#sdk-and-ota-review-2026-12-10).

The 2026-12-08 OTA review compared beta `2.1-9ba5a90d` with stable
`2.0-cba36a12`. The beta adds Spectranext Vault so an application can keep
a password or access token between sessions without writing it to an XFS
configuration file. Stable 2.0 already includes USB keyboards, I/O expander
support, joystick profiles, extended Kempston controls, USB fixes and itch.io
support. [Official images and SHA-256 hashes](sources.md#ota-review-2026-12-08).

## Using Vault

The Spectrum shows the key name and asks for approval to create, replace,
read or delete it. Each read requires fresh approval. To import a token, scan
the Spectrum's QR code with a phone on the same local network, paste the token
on the phone, then confirm **Save and use** on the Spectrum. That approval
both saves the value and gives it to the requesting program. Saved entries
can be deleted in **Spectranext settings → Manage saved keys**.
[Vault user guide](https://docs.spectranext.net/device/key-vault).

According to the manufacturer, the cartridge encrypts and authenticates each
name and value with XChaCha20-Poly1305. On the first approved save it creates
a 256-bit device key in the RP2350's one-time programmable memory. Entry
names are shared across programs. Once a user approves a read, the requesting
program receives the value in its own RAM.
[Vault storage and approval](https://docs.spectranext.net/development/key-vault).

## Application compatibility

- The beta image contains ROM module `$DA`, **Spectranext Vault**, in flash
  page `$10`. That page is empty in stable 2.0. The beta also adds the
  `keyrequest.html.gz` and `keyrequest.js.gz` files for the import form.
- The beta and stable 2.1 have identical Vault module bytes. The SDK now
  declares `request_key`, `key_exists`, `read_key`, `write_key` and
  `delete_key`. The module owns approval. The driver dispatches via
  `MODULECALL` at `$3FF8`. For import, the SDK passes `HL=$DA9F`,
  `IX` pointing to the description and name pointers in that order, `DE`
  pointing to the destination and `BC` holding its capacity.
  [Signed SDK calls](https://github.com/spectranext/spectranext-sdk/blob/1c8b07482c41a8ec585b1bda7966e7c08f033c93/libraries/libspectranet/spectranext_vault.asm) · [Native API](api.md#vault-spxvaulth).
- All 85 named jump-table entries inspected match byte for byte. In both
  images the XFS handlers for `UNLINK`, `MKDIR`, `RMDIR` and `RENAME` store
  the caller's mount slot. [Firmware inspection method](firmware-image.md).

## Authenticated HTTPS

Use the existing five-pointer `spxmount_spec`. On firmware 2.1, its
`user` field holds the authorization scheme (1–63 ASCII token characters)
and `password` holds the ready-to-send credential (1–255 printable ASCII
bytes). For anonymous access pass two empty strings to the native driver.
For Basic, encode `username:password` as Base64 first. The manufacturer
documents that the initial HEAD and subsequent same-origin requests carry
the header. Cross-origin redirects receive no mount credential.
[HTTPS mount contract](https://docs.spectranext.net/filesystem/https-fs#authorization-on-an-https-mount).

Firmware before 2.1 does not support arbitrary-scheme HTTPS authorization:
in firmware 2.0, the Z80 XFS `MOUNT` marshaller silently truncates both
`user` and `password` to 63 bytes without returning `ENAMETOOLONG`, and its
RP2350 HTTP provider lacks the arbitrary-scheme `Authorization:` path added
in 2.1. Callers requiring authenticated HTTPS must verify firmware 2.1 or
later (for example by checking the version or that `spxvault_exists()` does
not return `SPXVAULT_UNAVAILABLE`) instead of passing credentials on earlier
firmware.

For example, given a **trusted HTTPS origin** and a Vault entry containing its
Bearer token, a caller can mount the origin on a free data slot. This
function returns zero only when the slot is bound. The caller closes its
file handles and unmounts the slot after use.

```c
#include "spxvault.h"
#include "spxmount.h"

int mount_private_data(void)
{
    char token[256];
    struct spxmount_spec spec = {"https", "api.example.org", "/data", "Bearer", token};
    int16_t n = spxvault_read("example.api-token", token, sizeof token - 1);
    int16_t i, result = -1;
    if (n > 0 && n < (int16_t)sizeof token) {
        for (i = 0; i < n && token[i] >= ' ' && token[i] <= '~'; ++i) {}
        if (i == n) {
            token[n] = '\0';
            result = spxmount_mount(3, &spec);
        }
    }
    for (i = 0; i < (int16_t)sizeof token; ++i) ((volatile char *)token)[i] = 0;
    return result;
}
```

The actual 2.1 XFS ROM passed the scheme/credential boundary cases and cleared
its 256-byte password field after MOUNT. Wire headers, interactive approval
and persistence still await a physical test. [Hardware procedure](status.md#vault-on-firmware-21).

On FuseX 1.10.1-fusex-0.3 with the 1.5 ROM, a native call to
`spxvault_exists()` returned `SPXVAULT_UNAVAILABLE`. The Z80 tests
exercise the SDK calling convention and 16-bit return values. Full-size
value transfers and the approval UI require separate cartridge evidence.

## HTTP requests through files

On firmware 2.1 an HTTP(S) mount can send a GET with custom headers or a POST
through the ordinary file calls. Open the path with `SPXF_RDWR`, write the
request, then read the response body and close the handle.

```c
static const char request[] =
    "POST\r\nContent-Type: application/json\r\n\r\n{\"score\":120}";
```

Write the string without its terminating NUL, repeating `spxf_write()` after a
short write.

- The first line is `GET` or `POST` in uppercase. Zero or more header lines
  and a blank line follow. Only POST accepts a body.
- The first read sends the request once. **Closing before that read still sends
  a POST** and discards its response. `spxf_close_all()` has the same effect.
- The cartridge supplies `Host` and the POST `Content-Length`, and rejects a
  request that sets `Host`, `Content-Length`, `Transfer-Encoding`,
  `Connection` or `Expect`.
- The method line and headers share 8 KiB. The body and the buffered response
  are limited to 256 KiB each. `spxf_open()` accepts a 127-byte path.
  Use [`spxf_open_long()`](storage.md#long-paths-and-signed-urls) for up to 507.
- Each mount keeps up to four cookies until it is unmounted.

[Manufacturer's contract](https://docs.spectranext.net/filesystem/https-fs#sending-get-and-post-requests).
Stable 2.0 lacks this method line. The manufacturer describes an older POST
format that starts with the headers, so check for firmware 2.1 before sending.
The method table is present in all three reviewed 2.1 images and the behavior
matches the [FuseX source](https://github.com/speccytools/fusex/commit/389465f3).
The driver has not yet sent such a request on a cartridge or in FuseX.

## Engines and SDK tools

The native driver already supported two asynchronous channels and ranged
`cp OFFSET LENGTH`. The released SDK specifies a 511-byte input on firmware
2.0 and later. Its unprefixed output path resolves on the local XFS overlay.
New files go to USB when available, otherwise to temporary RAM. Choose that
destination deliberately when processing private data.
[Tagged engine contract](https://github.com/spectranext/spectranext-sdk/blob/1c8b07482c41a8ec585b1bda7966e7c08f033c93/include/spectranext.h).

Compared with SDK 0.1.4, the release also includes keyboard replay and screen
capture in `spx`, revised VFS flags, filesystem capacity calls, ICMP socket
fixes and independently linked services. These were already present in the
November development revision reviewed here. The SDK now documents an
operation-8 destination in the controller workspace. Our `spxload_pages()`
continues to target caller-owned cartridge SRAM pages. [Release diff](https://github.com/spectranext/spectranext-sdk/compare/0.1.4...2.1).
