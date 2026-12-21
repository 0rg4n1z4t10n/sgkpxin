#!/usr/bin/env python3
"""Turn collected versions into commits, the same way hack/workflows/bump.sh does:
for every version, one "bump PKG to VER" commit (vars.json at that version, vers.json pointing at HEAD)
and one "vers PKG at HASH as VER" commit (HEAD replaced by the bump commit's hash).

Also, before that:
  * restores the vers.json history of variant packages (jetbrains-pycharm#community, microsoft-edge#stable, ...)
    that vers.nix dropped on every bump, from the bump commits still in git history;
  * converts the hand-written packages (adguard, firefox, slack, ...) to vars.json packages.

usage: apply.py REPO DATA_DIR SUMMARY.md
Run in a full clone (fetch-depth 0) checked out on the branch to build on. Each package is isolated:
a failure resets to the package's starting commit and the run goes on.
"""
import glob, json, os, re, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import git, versions_at, merge_vers, dump, pkg_path, platforms_of  # noqa: E402
from history import bump_commits  # noqa: E402
import convert  # noqa: E402

VERSIONING_COMMIT = '1e9b668'  # util/mkPackages_lclVerPkgSet.nix appears; versioned attrs exist from here on
ENV = dict(os.environ, GIT_AUTHOR_DATE='1970-01-01T00:00:00Z', GIT_COMMITTER_DATE='1970-01-01T00:00:00Z')


def run(repo, *args):
    return subprocess.run(['git', '-C', repo, *args], check=True, capture_output=True, text=True, env=ENV).stdout.strip()


def head(repo):
    return run(repo, 'rev-parse', 'HEAD')


def ver_label(versions):
    groups = {}
    for s, v in sorted(versions.items()):
        groups.setdefault(v, []).append(s.replace('-darwin', ''))
    return ' '.join(f'{v}@{",".join(a)}' for v, a in sorted(groups.items()))


def write(path, text):
    if os.path.dirname(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        f.write(text)


def read_json(path, default):
    return json.load(open(path)) if os.path.exists(path) else default


def current_versions(repo, pkg):
    """{system: version} from the working tree (as vers.nix sees it)."""
    d = os.path.join(repo, 'pkgs', pkg_path(pkg))
    plats = platforms_of(open(os.path.join(d, 'default.nix')).read()) or ['aarch64-darwin', 'x86_64-darwin']
    data = json.load(open(os.path.join(d, 'vars.json')))
    out = {}
    for p in plats:
        v = data.get(p) or data.get('universal-darwin') or data.get('x86_64-darwin')
        if v:
            out[p] = v['version']
    return out


def bump(repo, pkg, verb='bump', extra_msg=''):
    """vers.json -> HEAD for current versions, commit, then pin to the commit hash and commit again."""
    d = os.path.join(repo, 'pkgs', pkg_path(pkg))
    vp = os.path.join(d, 'vers.json')
    cur = current_versions(repo, pkg)
    label = ver_label(cur)
    old = read_json(vp, {})
    write(vp, dump(merge_vers(old, cur, 'HEAD')))
    run(repo, 'add', '-A', f'pkgs/{pkg_path(pkg)}')
    msg = f'{verb} {pkg} to {label}' if verb == 'bump' else f'{verb} {pkg} at {label}'
    run(repo, 'commit', '-q', '-m', msg + extra_msg)
    h = head(repo)
    write(vp, dump(merge_vers(old, cur, h)))
    run(repo, 'add', '-A', f'pkgs/{pkg_path(pkg)}')
    run(repo, 'commit', '-q', '-m', f'vers {pkg} at {h} as {label}')
    return h, label


def use_url_override(nix_src):
    """url = "<template>";  ->  url = vars.url or "<template>";"""
    return re.sub(r'^(\s*)url = "', r'\1url = vars.url or "', nix_src, count=1, flags=re.M) \
        if 'vars.url or' not in nix_src else nix_src


def set_platforms(nix_src, plats):
    return re.sub(r'(platforms\s*=\s*with\s+platforms;\s*\[)(.*?)(\])',
                  lambda m: m.group(1) + ''.join(f'\n      "{p}"' for p in plats) + '\n    ' + m.group(3),
                  nix_src, count=1, flags=re.S)


# ---------------------------------------------------------------- steps

def restore_history(repo, packages, summary):
    """Rebuild vers.json of variant packages from the bump commits in history (vers.nix lost them)."""
    commits = bump_commits(repo)
    changed = []
    for pkg in packages:
        if '#' not in pkg or pkg not in commits:
            continue
        vers = {}
        for h in commits[pkg]:
            if subprocess.run(['git', '-C', repo, 'merge-base', '--is-ancestor', VERSIONING_COMMIT, h]).returncode != 0:
                continue
            cur = versions_at(repo, h, pkg)
            if cur:
                vers = merge_vers(vers, cur, h)
        vp = os.path.join(repo, 'pkgs', pkg_path(pkg), 'vers.json')
        old = read_json(vp, {})
        # keep whatever is recorded now; it wins over the rebuild
        for s, m in old.items():
            vers.setdefault(s, {}).update(m)
        gained = sum(len(m) for m in vers.values()) - sum(len(m) for m in old.values())
        if gained > 0:
            write(vp, dump(vers))
            changed.append((pkg, gained))
    if changed:
        run(repo, 'add', '-A', 'pkgs')
        run(repo, 'commit', '-q', '-m', 'vers: restore history of variant packages\n\n'
            'hack/workflows/vers.nix read pkgs/<pkg>#<variant>/vers.json, which never exists, so every bump of a\n'
            'variant package dropped its older versions. Rebuilt from the bump commits still in history.\n\n'
            + '\n'.join(f'{p}: +{n} keys' for p, n in changed))
    summary.append('## Restored history\n')
    summary += [f'- `{p}`: +{n} version keys' for p, n in changed] or ['- nothing to restore']
    summary.append('')


def convert_manual(repo, summary):
    summary.append('## Converted to vars.json\n')
    for pkg in convert.MANUAL:
        d = os.path.join(repo, 'pkgs', pkg)
        if os.path.exists(os.path.join(d, 'vars.json')):
            continue
        src = open(os.path.join(d, 'default.nix')).read()
        new, data = convert.convert(src)
        write(os.path.join(d, 'default.nix'), new)
        write(os.path.join(d, 'vars.json'), dump(data))
        h, label = bump(repo, pkg, verb='convert', extra_msg='\n\nmove the version and hash out of default.nix into vars.json')
        summary.append(f'- `{pkg}` at {label}')
    summary.append('')


def apply_package(repo, pkg, data, summary):
    d = os.path.join(repo, 'pkgs', pkg_path(pkg))
    start = head(repo)
    added, skipped = [], []
    try:
        for e in data['entries']:
            vp = os.path.join(d, 'vars.json')
            vars_ = json.load(open(vp))
            have = read_json(os.path.join(d, 'vers.json'), {})
            new_sys = {}
            for s, partial in e['vars'].items():
                if s not in vars_:
                    continue
                if partial['version'] in have.get(s, {}) or partial['version'] in have.get('universal-darwin', {}):
                    continue
                nv = dict(vars_[s])
                nv.pop('url', None)
                nv.update(partial)
                new_sys[s] = nv
            if not new_sys:
                skipped.append(e['version'])
                continue
            vars_.update(new_sys)
            write(vp, dump(vars_))
            if any('url' in v for v in vars_.values()):
                nix = os.path.join(d, 'default.nix')
                write(nix, use_url_override(open(nix).read()))
            h, label = bump(repo, pkg)
            added.append(label)
    except Exception as ex:  # noqa: BLE001
        run(repo, 'reset', '-q', '--hard', start)
        summary.append(f'- `{pkg}`: FAILED ({ex}); nothing added')
        return 0
    issues = data.get('issues') or []
    summary.append(f'- `{pkg}`: {len(added)} added' + (f' ({added[0]} … {added[-1]})' if added else '')
                   + (f'; {len(issues)} notes' if issues else ''))
    for i in issues[:15]:
        summary.append(f'  - {i}')
    return len(added)


def main():
    repo, data_dir, out = sys.argv[1:4]
    run(repo, 'config', 'user.name', os.environ.get('BOT_NAME', 'github-actions[bot]'))
    run(repo, 'config', 'user.email', os.environ.get('BOT_EMAIL', '41898282+github-actions[bot]@users.noreply.github.com'))
    import collect
    packages = collect.all_packages(repo)
    summary = ['# Backfill result\n']
    restore_history(repo, packages, summary)
    convert_manual(repo, summary)
    summary.append('## New versions\n')
    total = 0
    frozen, errors = [], []
    for f in sorted(glob.glob(os.path.join(data_dir, '*.json'))):
        data = json.load(open(f))
        pkg = data['pkg']
        if data['status'] == 'frozen':
            frozen.append(f'- `{pkg}`: {data["reason"]}')
            continue
        if data['status'] != 'ok':
            errors.append(f'- `{pkg}`: {data["status"]} {data.get("error", "")}')
            continue
        total += apply_package(repo, pkg, data, summary)
    summary.append(f'\n**{total} versions added.**\n')
    summary.append('## Frozen (no new versions expected)\n')
    summary += frozen
    summary.append('\n## Collector errors\n')
    summary += errors or ['- none']
    write(out, '\n'.join(summary) + '\n')
    print('\n'.join(summary))


if __name__ == '__main__':
    main()
