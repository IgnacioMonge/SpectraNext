# Session status

Last hardware session: 2026-08-17. +2/+3, Wi-Fi up, launcher OK.

Proven: Resource Index; official `https://spectranext.net/demo/hn`;
manual `%mount 3,"http://192.168.0.211:8000/"` + `%cat` +
`%tapein "ok.tap"` + `LOAD ""` (when the PC HTTP server was
reachable). `%save "go.zx"` on XFS slot 0.

Stuck: boot prints `Mount 3:http://192.168.0.211:8000` but slot 3
is then empty or half-dead (`FS already in use` / I/O). Later
`%mount` to this PC often I/O. Cause in play: `python -m http.server`
must be `--bind 0.0.0.0`; Ethernet profile **Public** (firewall).
Need an elevated inbound rule on TCP 8000.

`%fsconfig` missing. Filesystem Mounts is in the **launcher**, not
Magic. `%browser` only from `%fs 0`. `%fs` does not mount.
`%aload` needs `CODE` addr. TAP = `%tapein` then `LOAD ""`.
Open text = `%open` not `%fopen`.

PC: `C:\dev\SpectraNext\serve\`, `192.168.0.211:8000`.
Next: firewall, then `%umount 3` + remount + `%cat`.
