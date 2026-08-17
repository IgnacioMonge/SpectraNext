# Session status

Last hardware session: 2026-08-17. +2/+3, Wi-Fi up, launcher OK.

Proven: Resource Index; official `https://spectranext.net/demo/hn`;
manual `%mount 3,"http://192.168.0.211:8000/"` + `%cat` +
`%tapein "ok.tap"` + `LOAD ""` (when the PC HTTP server was
reachable). `%save "go.zx"` on XFS slot 0.

Stuck: boot prints `Mount 3:http://192.168.0.211:8000` but slot 3
is then empty or half-dead (`FS already in use` / I/O). Later
`%mount` to this PC often I/O.

Cause, measured on the PC 2026-08-17 (no hardware needed):

- `python -m http.server` must be `--bind 0.0.0.0`. Handled by
  `tools\serve.ps1`.
- Ethernet `DEVOLO__MONGE5 2` profile is **Public** and there is **no
  inbound rule for TCP 8000**. Confirmed with `Get-NetFirewallRule`.
  This is the remaining blocker. Fix once, elevated:

```
New-NetFirewallRule -DisplayName 'Spectranext HTTP 8000' -Direction Inbound `
  -Action Allow -Protocol TCP -LocalPort 8000 -RemoteAddress 192.168.0.0/24 -Profile Any
```

Verified after that change is pending. `http://192.168.0.211:8000/`
answers 200 from the PC itself, which does not exercise the rule.

`%fsconfig` missing. Filesystem Mounts is in the **launcher**, not
Magic. `%browser` only from `%fs 0`. `%fs` does not mount.
`%aload` needs `CODE` addr. TAP = `%tapein` then `LOAD ""`.
Open text = `%open` not `%fopen`.

PC: `C:\dev\SpectraNext\serve\`, `192.168.0.211:8000`,
`tools\serve.ps1` + `tools\deploy.ps1`. FuseX 0.7 installed at
`C:\Program Files (x86)\FuseX\fuse.exe`. z88dk on PATH; the
Spectranext SDK (`spx`) is **not** installed yet.

Next: the elevated firewall rule, then `%umount 3` + remount + `%cat`
on hardware. Then the driver proof TAP on FuseX.
