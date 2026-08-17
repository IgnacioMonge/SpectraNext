# Session status

Last hardware session: 2026-08-17. +2/+3, Wi-Fi up, launcher OK.

## TNFS loop: proven on hardware, 2026-08-18

`tnfsd` v24.0522.1 (FujiNet win-x64) serving `serve\` on UDP 16384,
mounted from the real cart over Wi-Fi. Both directions confirmed:

| Step | Result |
| --- | --- |
| `%mount` + `%fs` to `tnfs://192.168.0.211/` | Mounted |
| `%tapein "app.tap"` + `LOAD ""` | Loaded and ran; printed `OK FROM PC` |
| Save from the Spectrum into the mount | `serve\desde-spectrum.zx`, 43 bytes, 00:01:14 |

So the daily loop needs no cable, no cart removal, and carries files back
from the Spectrum. This replaces HTTP as the hardware transport; HTTP
stays as the read-only fallback (`toolchain.md`).

Proven: Resource Index; official `https://spectranext.net/demo/hn`;
manual `%mount 3,"http://192.168.0.211:8000/"` + `%cat` +
`%tapein "ok.tap"` + `LOAD ""` (when the PC HTTP server was
reachable). `%save "go.zx"` on XFS slot 0.

HTTP path, kept because its failure modes still apply if it is used:
boot prints `Mount 3:http://192.168.0.211:8000` but slot 3 is then empty
or half-dead (`FS already in use` / I/O), and a later `%mount` to this PC
often gives I/O. Causes measured on the PC:

- `python -m http.server` must be `--bind 0.0.0.0`. Handled by
  `tools\serve.ps1`.
- Ethernet `DEVOLO__MONGE5 2` profile is **Public**, so inbound TCP 8000
  is blocked until a rule exists:

```
New-NetFirewallRule -DisplayName 'Spectranext HTTP 8000' -Direction Inbound `
  -Action Allow -Protocol TCP -LocalPort 8000 -RemoteAddress 192.168.0.0/24 -Profile Any
```

Serving from the PC to itself never exercises that rule, so a local 200,
or a passing `tools\tnfs_probe.py`, proves the server and not the path.

Boot behaviour, confirmed 2026-08-18. Wi-Fi is **already connected** when
the launcher appears, so mount failures are not a timing problem — an
earlier note here claiming otherwise was wrong. The real cause: **`%load`
loads a program without running it**; `RUN` executes it. With `%load`
there was no `PAUSE` at all; after `RUN` the program paused, flashed the
border blue (cart network activity) and loaded the TAP. The `FS not
mounted` right after `%load` fits the `.zx` restoring slot 3, current when
the file was saved, so save from `%fs 0`.

Autoboot cannot reach a flash `boot.zx`: ROMFS shadows flash and the
launcher owns that name; turning the Filesystem Mounts autoboot off just
leaves the machine in BASIC with nothing.

**Daily loop, working end to end:** `%load "boot.zx"` then `RUN`
(`toolchain.md`).

`%fsconfig` missing. Filesystem Mounts is in the **launcher**, not
Magic. `%browser` only from `%fs 0`. `%fs` does not mount.
`%aload` needs `CODE` addr. TAP = `%tapein` then `LOAD ""`.
Open text = `%open` not `%fopen`.

PC: `C:\dev\SpectraNext\serve\` is the one served folder, `192.168.0.211`.
`tools\tnfs.ps1` (hardware), `tools\serve.ps1` (HTTP fallback),
`tools\deploy.ps1` (copies to `serve\` and to the FuseX RAMFS),
`tools\fusex.ps1`, `tools\tnfs_probe.py`. FuseX 0.7 at
`C:\Program Files (x86)\FuseX\fuse.exe`. z88dk on PATH; the Spectranext
SDK (`spx`) is **not** installed yet, and is only needed for FuseX.

Next: the driver proof TAP (`driver.md`), on FuseX first, then over the
TNFS loop on hardware.
