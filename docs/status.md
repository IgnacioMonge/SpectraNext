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

**Boot mount, working 2026-08-18: power on and the cart mounts the PC by
itself.** `boot.zx` on XFS slot 0, saved with `LINE 20`, committed once,
and autoboot on for the local XFS in the launcher's Filesystem Mounts.

Two earlier notes here were wrong and are corrected in `toolchain.md`:
Wi-Fi timing was never the cause (it is already connected when the
launcher appears), and ROMFS does not shadow the file (`%load "boot.zx"`
resolves to ours, so the firmware has no `boot.zx`). The real cause of the
original failure was the missing `LINE`: without an autostart line a `.zx`
loads and sits there.

Traps confirmed: `%save` and `%chmod` write to the **current slot**, so a
save after this loader lands on the TNFS server (`Operation timeout` on the
commit); and a second commit of a path already in flash answers
`I/O Error`, because `%save` writes flash paths in place.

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

Next: run the proof TAP on hardware. `serve\proof.tap` is already
deployed, so it is:

1. `python tools\proof_collector.py` on the PC. It needs an inbound rule
   for TCP **2000-2001**: 2000 is the collector, and 2001 must be allowed
   through to a closed socket so it answers with a reset. A dropped SYN
   would instead stall inside the ROM's blocking CONNECT.
2. On the Spectrum, with the TNFS mount up: `%tapein "proof.tap"` then
   `LOAD ""`.
3. Read the collector output. It prints every PASS/FAIL line and exits
   non-zero if anything failed or `DONE` never arrived.

FuseX cannot run it: its cart boots into the resource index, which eats
the keyboard, and a snapshot loads with no cart attached (`driver.md`,
"Emulator notes"). The driver's rules are covered by host tests instead
(`cd driver && make test`).
