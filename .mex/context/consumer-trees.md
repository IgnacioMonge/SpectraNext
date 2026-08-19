---
name: consumer-trees
description: Where the authorized consumer trees live, what may be edited in them, and the current build invocation.
last_updated: 2026-08-19
---

# Consumer trees

`docs/porting.md` says which trees are candidates and `docs/driver.md` says what
may change inside one. This file records which checkout is actually authorized
and how it is built here.

## NetChessZX

| | |
| --- | --- |
| Authorized checkout | `C:\dev\NetChessZX-worktrees\spectranext`, branch `codex/spectranext-prototype` |
| Off limits | `C:\dev\NetChessZX` — the main tree is never touched |
| Its own scaffold | that worktree has its own `.mex/`; read it before editing product code |

Edits there stay inside build variables, source lists, storage backend files,
and `#ifdef` guards at the seam. Rules, UI, session and protocol code do not
change.

Build and validate:

```
tools\dev.cmd build                       # host suites + proof TAP, from this repo
make test                                 # in the worktree
make module-guards                        # in the worktree
make tap-spectranext SPXN_DIR=C:/dev/SpectraNext/driver
```

Artifacts land in the worktree's `release/`. Deploy all three together to
`%USERPROFILE%\xfs` **and** `serve\`, then compare SHA-256 across the three
locations; a stale OVL against a fresh TAP fails in ways that look like a
driver bug.

## State on 2026-08-19

- TAP 36,188 bytes, OVL 22,930 bytes, DAT 2,670 bytes.
- `SP_GAP` 588 bytes. Hard floor 512, warning threshold 768. TIME is
  1,761/2,048 bytes and CONFIG 1,755/2,048 bytes.
- Host, module, ABI and maintained size-baseline gates pass. The Spectranext
  TAP build enforces its hard stack floor and every overlay cap directly.
- The XFS adapter is `driver/adapters/netchesszx_xfs.asm`. It pins VFS slot 0
  with `SETMOUNTPOINT` before every path operation, because the ROM
  resolves every path against the current slot and the Launcher leaves it at an
  unmounted 2. That call cannot fail for slot 0, so its carry is not tested.
  Do not add a `MOUNT` there: slot 0 is already mounted by the boot automount,
  and a second `MOUNT` returns `$2A` *Mount point already used*.
- Flags from `_spxn_rom_hlcall` are **bit 0 = carry, bit 1 = zero in L**, not a
  live carry flag. Test them with `bit 0, l`.

## Other trees

MirrorShift has not been integrated; re-read its current seam and memory map
before deciding whether the compact NetChess adapter is ABI-compatible.
SpecTalkZX needs a second adapter over eight UART symbols and a platform build
entry it does not have yet. Neither is authorized. See `docs/porting.md`.
