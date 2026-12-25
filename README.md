# sgkpxin

Nix packages for macOS apps (JetBrains IDEs, Microsoft Office, Edge, Teams, OneDrive, and more) on Apple Silicon and Intel Macs, with every past version kept as its own attribute.

## Install

As a channel (current versions only):

```bash
nix-channel --add https://github.com/0rg4n1z4t10n/sgkpxin/archive/master.tar.gz sgkpxin
nix-channel --update
```

Old versions (`<pkg>!<version>`) are built from the commit that recorded them. From a channel or any copy without the git history, Nix fetches that commit from GitHub by itself. A full clone serves them locally:

```bash
git clone https://github.com/0rg4n1z4t10n/sgkpxin
nix-build ./sgkpxin -A 'jetbrains-goland!2024.3'
```

## Use

```bash
NIXPKGS_ALLOW_UNFREE=1 nix-env -iA sgkpxin.jetbrains-goland
NIXPKGS_ALLOW_UNFREE=1 nix-shell -p '( import <sgkpxin> { } ).microsoft-visual-studio-code'
```

Attribute names:

- `<pkg>`: the current version, for example `jetbrains-goland`.
- `<pkg>#<variant>`: one variant of a package, for example `jetbrains-pycharm#community` or `microsoft-edge#beta`.
- `<pkg>!<version>`: a specific version or the newest one under a version prefix, for example `jetbrains-goland!2024.3.2` or `jetbrains-goland!2024`.

List them with `nix eval -f . --apply builtins.attrNames`.

## nixpkgs

x86_64-darwin works with nixpkgs 26.05 and older (nixpkgs 26.11 dropped it). aarch64-darwin works with current nixpkgs. CI tests aarch64-darwin on `nixpkgs-26.11` and x86_64-darwin on `nixpkgs-26.05-darwin`.

## How updates work

Everything runs on GitHub Actions with the workflow's own token, with no app or secret to set up.

- `bump` (Sundays at 03:11 UTC, and whenever the automation changes) reads the vendor feeds in `hack/pkgs/`, and for every package with a new version pushes a `bump/<pkg>` branch with two commits: the new `vars.json`, then a `vers.json` entry that maps the new version to that commit. It opens a pull request when the repository lets Actions do so, and starts `test` on the branch. A dead vendor feed is listed in the run summary and doesn't stop the other packages.
- `test` builds every changed package on GitHub's macOS runners (`macos-15` for aarch64, `macos-15-intel` for x86_64). On a `bump/*` branch, a passing run calls `merge`.
- `merge` merges the branch with a merge commit and deletes it. Never squash or rebase here: `vers.json` points at the bump commits' hashes.

## License

The Nix code and tooling in this repository are licensed under the [Apache License 2.0](LICENSE). The license doesn't cover the apps they package, which keep their own licenses.
