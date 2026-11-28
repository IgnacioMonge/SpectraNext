# Package and distribute an application

Use SPXI to install an application to local XFS from a published HTTPS
resource or the cartridge's USB workflow. Use [direct HTTP(S)
launch](porting.md#direct-https-launch-without-installation) to run from a
server and keep only writable state on the cartridge.

[Installed files](#namespaces-and-installed-layout) ·
[Publish over HTTPS](#published-resource-installation) ·
[Build the installer](#reusable-installer-compilation) ·
[USB installation](#standard-usb-installation)

For hardware development and proof TAPs, use the
[TNFS workflow](toolchain.md#tnfs-normal-hardware-transport).

## Namespaces and installed layout

A published resource, an installed program and its mutable state are three
different namespaces. `APP` below is a product-owned, filesystem-compatible
stem such as `APP`.

| Namespace | Location | Contents |
| --- | --- | --- |
| Published resource | HTTPS mount, slot 2, read-only | Reserved remote `boot.zx`, package assets, optional `index.txt` |
| Installed program | XFS flash, slot 0 | Product-named loader such as `APP.zx`, plus its OVL/DAT or equivalent assets |
| Mutable state | XFS flash, slot 0 | `/CFG/APP.CFG`; saves use product-owned names or a product-owned directory |

Slot 0 is shared by every installed product and by the owner. A package owns
only its product-named paths, never the volume root. `/CFG` is a shared
uppercase directory; the product stem prevents configuration collisions.
Updates replace only the installed program and its read-only assets. They do
not overwrite or delete `/CFG/APP.CFG` unless the player explicitly requests
a configuration reset.

The remote `boot.zx` is the Resource Index entry point and stays on the HTTPS
server. It is never copied, committed, uploaded by USB or installed under that
name. On slot 0, `boot.zx` is the cart owner's global power-on file and an
installer must not touch it. The local loader is product-named (`APP.zx`) and
contains its own autostart `LINE`. Autoboot is deliberately outside the
package contract: neither the installer nor its user instructions rename or
copy the local loader to `boot.zx`.

## Published-resource installation

`publishing/publish-a-resource` describes an HTTPS folder holding the remote
`boot.zx`, data files and optional `index.txt`, registered at
`spectranext.net/submit-resource.html`. HTTPS is required; plain HTTP is for
local testing only.

Stage that folder deterministically before uploading it. Copy
`docs/resource-package.example.json` into the product tree, point each file
`source` at a tested release artifact and point `version.source` at the
product's canonical version file, then run:

```
python /path/to/SpectraNext/tools/package_resource.py resource-package.json public-resource
```

The output directory must be new or empty. The tool requires exactly the
reserved remote entry name `boot.zx`, rejects names that cannot be represented
by the HTTP filesystem's space-separated `index.txt` format, copies the payload
without renaming its local product launcher, and generates:

- `index.txt`, with official `type=file name=... size=...` entries;
- `package.json`, with resource/version/minimum-firmware plus SHA-256 and size
  for every payload file;
- `index.html` and `.nojekyll`, host-root extras so GitHub Pages returns HTTP
  200 for the directory URL. They are not HTTP-filesystem listing entries and
  are not installed by the SPXI package.

Upload that directory byte-for-byte over HTTPS. The **canonical URL** is the
HTTPS directory root with a trailing slash. Verify that root itself returns
HTTP 200 in a desktop browser, then `index.txt`, `boot.zx` and `package.json`,
before submitting that canonical root at
`spectranext.net/submit-resource.html`. GitHub Pages 404s a directory URL
without `index.html`; the cartridge mounts that URL and maps 404 to ENOENT
(`No such file or directory`) even when `boot.zx` exists. Hardware 2026-08-28:
GitHub Pages HTTPS mount **PASS** after the directory root returned 200 HTML.

An optional **typing alias** may wrap the canonical root for Spectrum
keyboard entry. It must be HTTPS and must preserve path suffixes by redirect
(`alias/boot.zx` → `canonical/boot.zx`). TinyURL is the documented class;
`is.gd` is not. Do not submit the alias to the Resource Index: the Index and
production `%mount` use the canonical root only. The staging tool does not
publish, overwrite an existing output directory or invent a product installer;
those remain explicit release actions.

## Reusable installer compilation

`tools/dev installer` builds that product installer from one declarative
manifest. Copy `docs/installer-package.example.json` into the product tree,
point it at the tested TAP/assets and provide either a native 6912-byte `.scr`
or a 256x192 `.png` loading screen:

```
tools/dev installer packaging/spectranext/installer.json public-resource \
  --preview build/installer-preview.png
```

On Windows PowerShell use `tools\dev.cmd`. The output is already the flat
publishable resource: reserved remote `boot.zx`, product-named installer code,
`SPXI v2` package, compiled `.SCR`, `package.json`, `index.txt`, plus host-root
`index.html` and `.nojekyll`. The preview is a local review artifact and is not
added to the resource.

Before installer work starts, obtain the artwork, whether installer information
belongs at `top` or `bottom`, any character-row offset, and the bar/text palettes.
When placement is omitted, the panel defaults to `bottom`. The two-row overlay
remains centred and 16 pixels high. Its build-time width is the larger of the
64-pixel minimum and the exact `<STEM> <VERSION>` identity plus at least four
pixels of padding on each side; that width remains fixed for the whole installer
run. The compiler rejects identities that exceed the 240-pixel maximum instead
of truncating them. The progress bar fills the generated width. The installer embeds condensed
glyphs from [Ikkle 4 by Jack Oatley](https://www.dafont.com/ikkle-4.font).
The font archive includes the author's usage and attribution notice.
`white-on-black` is the default for both elements. `bar_palette` and
`text_palette` independently accept any
`ink-on-paper` combination of the eight ZX colours; the legacy `palette` field
still sets both. Panel attributes are always BRIGHT and never FLASH. Products
do not choose horizontal coordinates, dimensions or a font.

Generate a loading screen template with the same panel geometry the installer
uses.

```
tools/dev installer-template build/installer-template.scr \
  --preview build/installer-template.png --title APP --placement bottom
```

![256 × 192 Spectrum loading screen showing the installer progress and status rows](assets/installer-screen-template.png)

The artwork owns the complete 256x192 screen. A native 6912-byte SCR is copied
byte-for-byte into the published resource: the compiler never clears its
bitmap or changes colour, PAPER, INK, BRIGHT or FLASH attributes. The installer
overlays its fixed panel only in live VRAM. Without an offset, `top` uses
character rows 1-2 and `bottom` uses rows 21-22; `row_offset` moves both rows
while rejecting any placement outside the screen. The generated panel is
horizontally centred; its first row uses `bar_palette` and its second uses
`text_palette`. Runtime text is the generated package identity, `INSTALLING`,
`UP TO DATE`, `READY`, or `ERROR X XX`. The progress bar reserves its final
pixels for successful cleanup and always reaches 100% before `READY` returns
control to the launcher.

`launch.tap` keeps the compatible `%tapein` + `LOAD ""` route. Products whose
TAP contains exactly one CODE block may opt into `"mode": "direct-code"` in the
same object. The compiler then installs that block as `STEM.BIN`; the generated
local launcher uses `%aload ... CODE address` followed by `RANDOMIZE USR
address`. This avoids ROM tape-border activity while retaining the tested TAP as
the release input. Because the launcher executes `CLEAR address-1` before
`%aload`, the CODE block must start at `$6000` or above and end no later than
`$10000`; ROM, display and live BASIC/launcher memory are rejected. The mode is
additive and must be selected by the consumer.

`UP TO DATE` requires both the generated `.VER` marker to match and every
immutable installed entry to have the raw size and CRC-16 recorded in the SPXI
package. A missing, truncated, extended or corrupt file therefore triggers a
repair installation even when `.VER` matches. The marker is the transaction
receipt and version identity; it is not sufficient evidence by itself. Only
`ENOENT` from the marker `OPEN` means no prior receipt. Any other `OPEN` error,
a short/corrupt marker, or `READ`/`VCLOSE` failure aborts before the installer
writes, so an indeterminate installed version cannot permit a downgrade.

Each installer jump-table call saves the caller's IFF, disables interrupts for
the complete `HLCALL`/`IXCALL` mapping window, and restores the prior state on
success or failure. The emulated-ROM gate enters with both IFF states and
probes IFF at every paged ROM entry; the runtime remains foreground-only and
non-reentrant.

A strictly newer local `SPXV` version skips the old package's CRC comparison
and performs no installation writes. An older resource cannot repair or
downgrade a newer release; use that release's resource to verify its payload.
The explicit development `--force-install` override still runs the transaction.

During development, rebuild the resource with `--force-install` to exercise the
complete installation transaction without changing the product version:

```
tools/dev installer packaging/spectranext/installer.json public-resource \
  --force-install
```

This flag changes only that generated installer. Do not publish a forced
installer; rebuild without the flag for release. Normal installed-product
launches do not run this check or reinstall anything.

For the physical installer case, emulate the Resource Index namespace even
when the local transport is TNFS. From the consumer root, serve the generated
resource and ask the tool to print slot-2 commands:

```
SPXN_DEV tnfs --root build/spectranext-resource --slot 2
```

On the Spectrum, use `%umount 2` to replace any stale binding, then `%mount 2`,
`%fs 2`, and `%load "boot.zx"`. The remote
entry is tokenized BASIC (`.zx`), not tape media: `%tapein` is wrong here. The
two `%aload` commands inside `boot.zx` execute before the installer runtime can
read its package, so they inherit the current slot and make the preceding `%fs 2`
mandatory for this manual slot-2 procedure. The installer inherits that source, writes the product-owned files to XFS
slot 0, selects slot 0 and launches the installed TAP. Slot 3 remains the
normal network mount for development assets; it is not the Resource Index
installation context.

PNG conversion is deterministic and uses only the Python standard library. It
accepts non-interlaced 8-bit RGB, RGBA, grayscale and indexed PNG. Smaller
inputs retain their natural size; larger inputs are reduced proportionally by
nearest neighbour. Both are centred on a black 256x192 canvas and reported
explicitly by the build. The result is then
quantized per 8x8 Spectrum attribute cell and never sets FLASH. Native `.scr`
input must be exactly 6912 bytes and is preserved byte-for-byte. The generated
preview shows the runtime overlay without modifying the published SCR.

The manifest owns only product data: an uppercase 1-8 character stem, version,
minimum firmware, loading screen, panel placement/style, launch TAP and the
immutable files installed beside it. Installed names are flat ASCII names of
at most 15 bytes. The compiler rejects duplicate names, `boot.zx`, paths,
missing launch payloads, `/CFG` targets by construction, entries beyond 24-bit
sizes, blocks whose in-place expansion would overrun unread input, and packages
larger than the 94,208-byte cartridge SRAM staging limit. It generates the local product-named `.ZX` launcher and
standardized seven-byte `SPXV` version marker automatically and places it last.
The runtime rejects any package where that marker is not the final entry, so a
later entry cannot fail after publishing the version that declares the
installation complete. Older product-specific marker formats therefore force a
clean update instead of comparing as a false newer release.

`SPXI v2` keeps target parsing fixed and bounded: a 12-byte header (format 2)
followed by 1-15 fixed 32-byte records, then every entry's blocks in table
order. Each record carries a four-byte role, a 24-bit raw size, a block count,
the CRC-16/CCITT of the raw bytes, four reserved zero bytes, flags and a
NUL-padded installed name. Each block is a six-byte header (raw size, packed
size, in-place delta) followed by a classic ZX0 stream. The host decodes every
block by replaying the in-place expansion and checks each entry's CRC before
assembling the resource. The generic Z80 runtime must end below `$7000` (about
3.2 KiB today), validates the whole package, table and block layout before the
first XFS mutation, then follows the two-phase installation rule above. No
product name or file count is compiled into its logic.

The Index uses slot 2, but `Load Resource URL` can use another mount. The
generic runtime inherits the current mount used by `boot.zx` to load `.INS`
and `.SCR`. It reads and closes the complete package before selecting local
slot 0. UI initialization and SRAM reservation do not change the mount. No
paged ROM variable read or additional mount is needed. Fixed-slot hosts may
still define `INSTALL_SOURCE_SLOT` explicitly. The remote `boot.zx` acts as an
installer/launcher:

1. Detect whether the same or a newer local package is already installed.
2. Read the package from the inherited resource mount before selecting slot
   0 for local lookups and writes.
3. Copy the product-named loader and read-only assets from that package to slot 0.
   Commit every newly created local path before reporting success.
4. Preserve `/CFG/APP.CFG` and other mutable state during an update.
5. Select slot 0 and launch the product-named local loader. Runtime overlay,
   asset, save and configuration lookups pin slot 0 independently.

This first-run copy belongs to the installed model and enables startup without
the remote source. Overlay-heavy products may instead use
[direct launch with retained resources](porting.md#direct-https-launch-without-installation),
keeping only writable state on slot 0. Repeated physical HTTP(S) opens remain
expensive; retaining descriptors removes that repeated download from the session.

## Standard USB installation

USB remains a supported alternative and produces the same slot-0 layout. Use
either the WebUSB console at `device.spectranext.net` — *Connect*, drag the
product-named files in, then *Commit To Flash* — or `spx put` followed by
`spx commit` for every newly created file. An update overwrites an existing
flash-backed path in place and does not commit it a second time. Connect the
cable only with the Spectrum **off**, then power on. Never upload a local file
named `boot.zx` as part of the package. Without commit, new files remain in
the RAM layer and die on power-off.

The application still checks `/CFG` on first run, so USB installation does
not require the player to prepare the state directory manually.

## Creating persistent state

Before opening mutable state, select slot 0 explicitly. Check `/CFG` with
`OPENDIR`; close it if present. If absent, create it with `MKDIR`, verify it
immediately with a successful `OPENDIR`, then close that directory handle. A
missing or invalid versioned `APP.CFG` falls back to application defaults.
Commit a new configuration file once. Later in-place writes to that same
flash path must not `CHMOD` commit again: it fails with carry, and its `A`
byte is not an errno (`storage.md`). Native consumers that
must keep the previous durable file until a complete `NEW` exists use
`spxf_replace_atomic()`: write a distinct temp, commit it once, then public
`RENAME` over the existing target. The compact `esx_freplace` seam still
truncates an existing basename.

Distinguish the two write paths with a positive scan of the parent directory.
If the basename exists, use one `OPEN` with `O_WRONLY|O_TRUNC`. If it is absent,
close the scan and reissue `MKDIR` on the non-root parent before one `OPEN` with
`O_WRONLY|O_CREAT|O_TRUNC`. A successful re-`MKDIR` materializes the RAM view
of a flash-backed directory; `EEXIST` is harmless when that RAM view already
exists. The child `OPEN` is authoritative. Do not use `O_EXCL` as the physical
firmware accepts it on an existing path, and do not perform a negative
read-only child lookup before creation. The isolated `xfs-adapter-proof.tap`
in `storage.md` physically binds this transaction; host harnesses remain a
register/path gate, not a substitute for RAM/flash-layer hardware evidence.

Hardware proved both persistence paths on 2026-08-21. `CHMOD` with the XFS
commit flag accepts and persists a directory created by `MKDIR`; independently,
committing a new child also persists its newly created parent. The control,
directory, parent and child payload all survived a physical power cycle.
`/CFG` durability is therefore no longer a release gate; see `status.md`.

## Portable product configuration

Configuration is a product service above the storage seam, not an XFS-only
feature. Keep one versioned wire format, defaults, validation and product API;
compile only the pathname and storage adapter differently:

| Target storage | Product path | Durability rule |
| --- | --- | --- |
| Spectranext XFS | `/CFG/APP.CFG` on slot 0 | Create and verify `/CFG`; re-`MKDIR` an existing flash parent before a new child; commit the child once (which also persists its new parent); overwrite existing flash paths in place |
| NextZXOS / esxDOS / divMMC | `/SYS/CONFIG/APP.CFG` | Ensure `/SYS` and `/SYS/CONFIG`; normal writes are already persistent; commit adapter is a no-op |

The file begins with product magic, schema version and encoded length, and has
an integrity check. Missing, truncated, unknown-version or invalid content
selects defaults; it never leaves half-decoded live state. Reserve bytes or
fields for later options so adding one setting does not create a second config
system. A failed first write removes only the newly created product file and
does not delete shared directories or unrelated configuration.

Clock policy stays outside this storage adapter. A platform RTC is authoritative
and already supplies civil time; a network-only target may persist a display
offset. Protocol timestamps, ordering keys and save metadata should remain UTC
unless the product format explicitly requires civil time.
