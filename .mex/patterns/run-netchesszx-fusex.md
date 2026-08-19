---
name: run-netchesszx-fusex
description: Get a consumer TAP running under FuseX with the cart attached, unattended.
last_updated: 2026-08-19
---

# Run a consumer TAP in FuseX

FuseX **can** run a product TAP with the cart attached. The old note that it
could not was about the standalone proof TAP, which needs TNFS.

## Steps

1. Build and deploy first (`context/consumer-trees.md`). Verify SHA-256 in
   `%USERPROFILE%\xfs` matches `release/`; FuseX reads the tape from disk, and
   a stale OVL is indistinguishable from a driver bug.
2. Pick the ROM image. `fusex-rom.ps1 launcher` if you want the boot menu to
   stay up; `stock` if the result must match hardware. Switch with FuseX closed.
3. `tools\dev.cmd fusex`. Wait ~10 s.
4. On `stock`, the Resource Index takes the screen and the keyboard — no key
   escapes it. Press **F5**, confirm the dialog, and hope the menu wins the race
   against the index fetch. On `launcher-first` the menu is simply there.
5. In the Launcher menu: **Caps Shift + 6** four times, then **Enter**, to reach
   `48 BASIC`. Click inside the window first or no key arrives.
6. **F7**, type the full TAP path into the file dialog, Enter.
7. Type `LOAD ""`: key **J**, then **Ctrl+P** twice, then **Enter**. No
   `%tapein` is needed — the tape is a real emulated tape.
8. Give it ~8 s. The board drawing with pieces means `SHATRANJ.DAT` was read
   from XFS slot 0.

## Reading the result

- Board and pieces drawn → assets loaded, storage seam works.
- A red border with `DAT?` → `spectrum_assets_load()` failed. That is the very
  first call in `main()`, so nothing else has run yet. Check the mount slot
  before suspecting the driver (`docs/storage.md`).
- `[--:--]` in the status bar is normal before a session. Spectranext obtains
  UTC with SNTP over UDP/123 during preflight; `/tz` changes display only.

## Do not

- Press keys during the first seconds of a cold boot. It has hung the machine on
  the RAM-noise screen.
- Use `--auto-load`. With the cart attached the tape never gets a chance.
