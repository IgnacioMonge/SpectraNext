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
make tap NET_BACKEND=spectranext FS_BACKEND=xfs SPXN_DIR=C:/dev/SpectraNext/driver
make size-check NET_BACKEND=spectranext FS_BACKEND=xfs SPXN_DIR=C:/dev/SpectraNext/driver
```

Artifacts land in the worktree's `release/`. Deploy all three together to
`%USERPROFILE%\xfs` **and** `serve\`, then compare SHA-256 across the three
locations; a stale OVL against a fresh TAP fails in ways that look like a
driver bug.

## State on 2026-08-19

- TAP 36,100 bytes, OVL 21,381 bytes, DAT 2,670 bytes.
- `SP_GAP` 676 bytes. Hard floor 512, warning threshold 768 — it warns, and that
  is expected while TIME is resident.
- `size-check` fails on `OVL_TIME missing in baseline` only. Leave it failing.
- The XFS adapter is `driver/adapters/netchesszx_xfs.asm`. It pins VFS slot 0
  with `SETMOUNTPOINT` before `OPEN` / `UNLINK` / `OPENDIR`, because the ROM
  resolves every path against the current slot and the Launcher leaves it at an
  unmounted 2. That call cannot fail for slot 0, so its carry is not tested.
  Do not add a `MOUNT` there: slot 0 is already mounted by the boot automount,
  and a second `MOUNT` returns `$2A` *Mount point already used*.
- Flags from `_spxn_rom_hlcall` are **bit 0 = carry, bit 1 = zero in L**, not a
  live carry flag. Test them with `bit 0, l`.

## Other trees

`MirrorShift` shares NetChessZX's symbol set and would reuse the same adapter.
`SpecTalkZX` needs a second adapter over eight UART symbols and a `NET_BACKEND`
variable it does not have yet. Neither is authorized. See `docs/porting.md`.
