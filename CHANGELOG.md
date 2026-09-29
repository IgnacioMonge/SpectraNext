# Changelog

## [Unreleased]

### Added

- `tools/dev port local-test` validates an integrated consumer target from its
  integration branch without requiring a new branch, worktree, commit or push.
  It reuses the full declared gate set and generic installer, records source
  and artifact fingerprints, and rejects changed inputs during validation.
  Local reports include pending hardware cases but cannot authorize a port
  handoff. Existing isolated port and publication requirements are unchanged.
- `esx_fopen_update()` opens an existing file for writing without creating or
  truncating it, so a consumer can amend stored data in place. It keeps the
  adapter's single-handle rule and still has no `O_RDWR` mode.
- `esx_fseek_end()` seeks the active handle to end-of-file and leaves the
  resulting position, the file size, in the bridge registers. With
  `esx_fopen_update()` it appends without truncating and lets a reader
  validate an exact length without probing past EOF.
- `esx_frename()` exposes the ROM rename transaction used by
  `spxf_replace_atomic`, closing any live compatibility handle before
  promoting a committed temporary.

### Changed

- `port request` now suggests local testing for a committed manifest on the
  integration branch. New ports retain their declared branch and worktree.

### Fixed

- The XFS compatibility `SEEK_END` adapter now clears the complete 32-bit
  offset, preventing stale register state from inflating reported file sizes.
- Port gate evidence is bound to the authority, base, candidate commit and
  artifact bytes captured by the executed gates. All report writers reject
  tracked, protected, input and artifact destinations and publish JSON
  atomically.
- The SPXI installer preserves the caller's interrupt state around every paged
  ROM call and fails closed when an existing version marker cannot be opened,
  read, validated or closed.
- Direct-code launch rejects CODE blocks below `$6000`, where ROM, display and
  the live BASIC launcher make `%aload` plus `USR` unsafe.
- SNTP accepts only supported protocol versions, requires a unicast server
  reply, and correlates its originate timestamp with a per-request token.
- `esx_freplace` resolves slash-free paths against `GETCWD` for both its parent
  scan and subsequent relative open.
- The port pipeline test suite compares against the resolved temporary
  repository, so `make check` no longer fails on macOS, where the temporary
  directory sits behind the `/var` symlink.
