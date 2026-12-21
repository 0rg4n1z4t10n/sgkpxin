# backfill

Adds every package version released since the last one recorded, the same way the daily bump does
(`bump <pkg> to <ver>` + `vers <pkg> at <hash> as <ver>` commits), and repairs vers.json history.
Run by `.github/workflows/backfill.yaml` on pushes to the `backfill` branch or by hand.

- `collect.py` asks each vendor for its versions and hashes (JetBrains releases API with checksums,
  Microsoft AutoUpdate feeds + edgeupdates API, Mozilla SHA256SUMS, VS Code versions API, GitHub releases,
  or a download hashed with sha256 when the vendor publishes no checksum).
- `apply.py` builds one branch per package, `bump/backfill/<pkg>`, on current master: it restores the
  history that `vers.nix` dropped for variant packages, converts the hand-written packages to `vars.json`,
  then writes one bump + vers commit pair per version. Versions older than one the daily bump already
  recorded are inserted too; version prefixes (`2025`, `2025.3`) keep pointing at the newest release.
- `validate.py` evaluates every `<pkg>!<version>` attr with nix and checks it resolves to that version.
- Each validated branch is handed to `test.yaml`, which builds it and merges it with `merge.sh`
  (merge commit, never squash or rebase: vers.json points at the branch's commit hashes).

Hashes already found are reused from the `backfill/data` branch, so a rerun only downloads what is new.
If a branch can't merge because the daily bump touched the same package meanwhile, rerun the workflow.
