# backfill

Adds every package version released since the last one recorded, the same way the daily bump does
(`bump <pkg> to <ver>` + `vers <pkg> at <hash> as <ver>` commits), and repairs vers.json history.
Run by `.github/workflows/backfill.yaml` on pushes to the `backfill` branch or by hand.

- `collect.py` asks each vendor for its versions and hashes (JetBrains releases API with checksums,
  Microsoft AutoUpdate feeds + edgeupdates API, Mozilla SHA256SUMS, VS Code versions API, GitHub releases,
  or a download hashed with sha256 when the vendor publishes no checksum).
- `apply.py` restores the history that `vers.nix` dropped for variant packages, converts the hand-written
  packages to `vars.json`, then writes one bump + vers commit pair per version onto `backfill/result`.
- `validate.py` evaluates every `<pkg>!<version>` attr with nix and checks it resolves to that version.

`backfill/result` must be merged into master with a merge commit (never squash or rebase): vers.json
points at its commit hashes.
