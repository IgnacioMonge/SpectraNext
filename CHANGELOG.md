# Changelog

## [Unreleased]

### Added

- `tools/dev port local-test` validates an integrated consumer target from its
  integration branch without requiring a new branch, worktree, commit or push.
  It reuses the full declared gate set and generic installer, records source
  and artifact fingerprints, and rejects changed inputs during validation.
  Local reports include pending hardware cases but cannot authorize a port
  handoff. Existing isolated port and publication requirements are unchanged.

### Changed

- `port request` now suggests local testing for a committed manifest on the
  integration branch. New ports retain their declared branch and worktree.
