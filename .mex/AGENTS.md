---
name: agents
description: Minimal anchor for the inherited repository instructions and Mex router.
last_updated: 2026-08-19
---

# SpectraNext

Root `AGENTS.md` is inherited and authoritative. `docs/` is the **canon** for
every device and driver fact; this scaffold does not restate it and must never
contradict it. After the root rules, read `.mex/ROUTER.md` and load only what it
routes to.

This scaffold carries exactly what `docs/` deliberately excludes: workstation
paths, emulator images, and the live state of the authorized consumer trees.
`docs/toolchain.md` bars those from the canon, which is why they live here.

Update this scaffold only for durable facts, and bump `last_updated` in changed
files.
