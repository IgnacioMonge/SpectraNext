# Firmware 2.1 beta compared with stable 2.0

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
- Z80 programs reach Vault through the existing `MODULECALL` dispatcher.
  The vendor documents `request_key`, `read_key` and `write_key` for C.
  The released SDK 0.1.4 header lacks these declarations.
  [Vault API](https://docs.spectranext.net/development/key-vault) ·
  [SDK 0.1.4 header](https://github.com/spectranext/spectranext-sdk/blob/0.1.4/include/spectranext.h).
- All 85 named jump-table entries inspected match byte for byte. In both
  images the XFS handlers for `UNLINK`, `MKDIR`, `RMDIR` and `RENAME` store
  the caller's mount slot. [Firmware inspection method](firmware-image.md).

The [physical Vault test](status.md#vault-on-beta-21) is pending.
