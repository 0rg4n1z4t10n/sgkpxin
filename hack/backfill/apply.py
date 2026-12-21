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


_OWNER = {}


def owner(repo, pkg, rev, sysname):
    """The full version a vers.json entry's commit had for a system."""
    k = (pkg, rev)
    if k not in _OWNER:
        _OWNER[k] = versions_at(repo, rev, pkg) or {}
    v = _OWNER[k]
    return v.get(sysname) or v.get('aarch64-darwin') or next(iter(v.values()), None)


def merge_owned(repo, pkg, old, cur, rev):
    """Like vers.nix's merge, but a version prefix ("2025", "2025.3") keeps pointing at the newest version
    that has it: backfilled versions can be older than ones already recorded."""
    from collect import vkey
    from versof import vers_of
    new = {s: dict(v) for s, v in old.items()}
    for sysname, ver in cur.items():
        d = new.setdefault(sysname, {})
        for pv in vers_of(ver):
            if pv in d:
                o = owner(repo, pkg, d[pv], sysname)
                if o and vkey(o) > vkey(ver):
                    continue
            d[pv] = rev
    return new


def bump(repo, pkg, verb='bump', extra_msg=''):
    """vers.json -> HEAD for current versions, commit, then pin to the commit hash and commit again."""
    d = os.path.join(repo, 'pkgs', pkg_path(pkg))
    vp = os.path.join(d, 'vers.json')
    cur = current_versions(repo, pkg)
    label = ver_label(cur)
    old = read_json(vp, {})
    write(vp, dump(merge_owned(repo, pkg, old, cur, 'HEAD')))
    run(repo, 'add', '-A', f'pkgs/{pkg_path(pkg)}')
    msg = f'{verb} {pkg} to {label}' if verb == 'bump' else f'{verb} {pkg} at {label}'
    run(repo, 'commit', '-q', '-m', msg + extra_msg)
    h = head(repo)
    write(vp, dump(merge_owned(repo, pkg, old, cur, h)))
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


# ---------------------------------------------------------------- package fixes
# Changes a package needs before its new versions build. Each takes default.nix and returns it fixed;
# it returns it unchanged once master has the fix.

def fix_macfuse(src):
    if '_7zz' in src:
        return src
    src = src.replace(', undmg\n', ', _7zz\n', 1).replace('    undmg\n    xar', '    _7zz\n    xar', 1)
    return src.replace("""    undmg '${src}'

    xar -vxf './Install macFUSE.pkg'""", """    # macFUSE 5 ships an APFS disk image, which undmg can't read; 7-Zip reads both APFS and HFS+
    7zz x -snld '${src}'

    xar -vxf "$(find . -maxdepth 3 -name 'Install macFUSE.pkg' -print -quit)\"""")


def fix_macfuse_framework(src):
    """macFUSE 5 no longer ships the old OSXFUSE.framework compatibility framework."""
    old = """    mv -vf './Library/Frameworks/OSXFUSE.framework' "''${out}/Library/Frameworks\""""
    new = """    # macFUSE 5 no longer ships the OSXFUSE compatibility framework
    [ ! -e './Library/Frameworks/OSXFUSE.framework' ] || mv -vf './Library/Frameworks/OSXFUSE.framework' "''${out}/Library/Frameworks\""""
    return src if '[ ! -e' in src else src.replace(old, new)


def fix_m365_teams(src):
    """Newer Microsoft 365 installers no longer bundle Teams."""
    if 'Teams_osx_app.pkg/Payload" ]' in src:
        return src
    src = src.replace("""    zcat -vf "./Teams_osx_app.pkg/Payload" | cpio -vi""",
                      """    # newer installers no longer bundle Teams
    [ ! -e "./Teams_osx_app.pkg/Payload" ] || zcat -vf "./Teams_osx_app.pkg/Payload" | cpio -vi""")
    return src.replace("""    mv -vf './Microsoft Teams.app' "''${out}/Applications"
    makeWrapper "''${out}/Applications/Microsoft Teams.app/Contents/MacOS/Teams" "''${out}/bin/microsoft-teams\"""",
                       """    if [ -e './Microsoft Teams.app' ]
    then
      mv -vf './Microsoft Teams.app' "''${out}/Applications"
      makeWrapper "''${out}/Applications/Microsoft Teams.app/Contents/MacOS/Teams" "''${out}/bin/microsoft-teams"
    fi""")


def fix_m365_launchd(src):
    """Some installers (16.118 on x86_64) ship no launch daemon and so no launch agents or helper tools."""
    if "[ -d './Library/LaunchDaemons' ]" in src:
        return src
    src = src.replace("""    substituteInPlace './Library/LaunchDaemons/'* --replace '>/' ">''${out}/"
    mv -vf './Library/Launch'{'Daemons','Agents'}""", """    # not every installer ships a launch daemon
    if [ -d './Library/LaunchDaemons' ] && [ -n "$(ls -A './Library/LaunchDaemons')" ]
    then
      substituteInPlace './Library/LaunchDaemons/'* --replace '>/' ">''${out}/"
      mv -vf './Library/Launch'{'Daemons','Agents'}
    fi""")
    return src.replace("""    cp -vf './Library/LaunchAgents/'* "''${out}/Library/LaunchAgents"
    cp -vf './Library/PrivilegedHelperTools/'* "''${out}/Library/PrivilegedHelperTools\"""", """    for DIR in 'LaunchAgents' 'PrivilegedHelperTools'
    do
      [ ! -d "./Library/''${DIR}" ] || find "./Library/''${DIR}" -mindepth 1 -maxdepth 1 -exec cp -vf {} "''${out}/Library/''${DIR}" ';'
    done""")


def fix_vscode(src):
    old = """    makeWrapper "''${out}/Applications/Visual Studio Code.app/Contents/MacOS/Electron" "''${out}/bin/${pname}\""""
    new = """    # the main binary was renamed from Electron to Code
    MACOS="''${out}/Applications/Visual Studio Code.app/Contents/MacOS"
    MAIN="''${MACOS}/Code"
    [ -e "''${MAIN}" ] || MAIN="''${MACOS}/Electron"
    makeWrapper "''${MAIN}" "''${out}/bin/${pname}\""""
    src = src.replace(old, new)
    loop_old = """      BASENAME="$(basename "''${BIN}")\""""
    loop_new = """      # app/bin also holds files that aren't programs (copilot-shim); wrap only executables
      [ -f "''${BIN}" ] && [ -x "''${BIN}" ] || continue
      BASENAME="$(basename "''${BIN}")\""""
    if '[ -x "' not in src:
        src = src.replace(loop_old, loop_new)
    return src


FIXES = {
    'macfuse': ('unpack with 7-Zip (macFUSE 5 ships an APFS disk image); OSXFUSE.framework is optional',
                lambda s: fix_macfuse_framework(fix_macfuse(s))),
    'microsoft-365': ('allow vars.url (new installers are only on Microsoft\'s onecdn host); Teams and launchd files are optional',
                      lambda s: fix_m365_launchd(fix_m365_teams(use_url_override(s)))),
    'microsoft-visual-studio-code': ('wrap Code (the main binary is no longer Electron), and only executables from app/bin', fix_vscode),
}


def fix_package(repo, pkg, summary):
    if pkg not in FIXES:
        return
    msg, fn = FIXES[pkg]
    nix = os.path.join(repo, 'pkgs', pkg_path(pkg), 'default.nix')
    src = open(nix).read()
    new = fn(src)
    if new != src:
        write(nix, new)
        run(repo, 'add', '-A', f'pkgs/{pkg_path(pkg)}')
        run(repo, 'commit', '-q', '-m', f'{pkg}: {msg}')
        summary.append(f'  - fixed: {msg}')


# ---------------------------------------------------------------- steps

def restore_history(repo, pkg, summary, commits):
    """Rebuild a variant package's vers.json from the bump commits in history (vers.nix lost them)."""
    if '#' not in pkg or pkg not in commits:
        return
    vers = {}
    for h in commits[pkg]:
        if subprocess.run(['git', '-C', repo, 'merge-base', '--is-ancestor', VERSIONING_COMMIT, h]).returncode != 0:
            continue
        cur = versions_at(repo, h, pkg)
        if cur:
            vers = merge_owned(repo, pkg, vers, cur, h)
    vp = os.path.join(repo, 'pkgs', pkg_path(pkg), 'vers.json')
    old = read_json(vp, {})
    for s_, m in old.items():  # whatever is recorded now wins
        vers.setdefault(s_, {}).update(m)
    gained = sum(len(m) for m in vers.values()) - sum(len(m) for m in old.values())
    if gained > 0:
        write(vp, dump(vers))
        run(repo, 'add', '-A', 'pkgs')
        run(repo, 'commit', '-q', '-m', f'vers {pkg}: restore {gained} lost versions\n\n'
            'hack/workflows/vers.nix read pkgs/<pkg>#<variant>/vers.json, which never exists, so every bump of a\n'
            'variant package dropped its older versions. Rebuilt from the bump commits still in history.')
        summary.append(f'  - restored {gained} version keys lost by vers.nix')


def convert_manual(repo, pkg, summary):
    if pkg not in convert.MANUAL:
        return
    d = os.path.join(repo, 'pkgs', pkg)
    if os.path.exists(os.path.join(d, 'vars.json')):
        return
    src = open(os.path.join(d, 'default.nix')).read()
    new, data = convert.convert(src)
    write(os.path.join(d, 'default.nix'), new)
    write(os.path.join(d, 'vars.json'), dump(data))
    h, label = bump(repo, pkg, verb='convert', extra_msg='\n\nmove the version and hash out of default.nix into vars.json')
    summary.append(f'  - converted to vars.json at {label}')


def apply_package(repo, pkg, data, summary):
    d = os.path.join(repo, 'pkgs', pkg_path(pkg))
    start = head(repo)
    if not data or data.get('status') != 'ok':
        return 0
    start_vars = open(os.path.join(d, 'vars.json')).read()
    start_nix = open(os.path.join(d, 'default.nix')).read()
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
                # vers.json is keyed by build platform; a universal-darwin vars entry serves all of them
                targets = [s] if s in have or s != 'universal-darwin' else list(have) or [s]
                if s == 'universal-darwin':
                    targets = [t for t in have if t not in vars_] or [s]
                if all(have.get(t, {}).get(partial['version'])
                       and owner(repo, pkg, have[t][partial['version']], t) == partial['version'] for t in targets):
                    continue
                nv = dict(vars_[s])
                nv.pop('url', None)
                nv.update(partial)
                new_sys[s] = nv
            if not new_sys:
                skipped.append(e['version'])
                continue
            # a release whose every attr name is taken by a newer release (2026.3 when 2026.3.1 exists)
            # gets no attr, exactly as bump would have left it: skip it
            probe = {sn: nv['version'] for sn, nv in new_sys.items()}
            plat_probe = {}
            for pl, cv in current_versions(repo, pkg).items():
                src_sys = pl if pl in new_sys else ('universal-darwin' if 'universal-darwin' in new_sys else None)
                if src_sys:
                    plat_probe[pl] = probe[src_sys]
            trial = merge_owned(repo, pkg, have, plat_probe, 'HEAD')
            if not any(v == 'HEAD' for m in trial.values() for v in m.values()):
                skipped.append(e['version'])
                continue
            vars_.update(new_sys)
            write(vp, dump(vars_))
            if any('url' in v for v in vars_.values()):
                nix = os.path.join(d, 'default.nix')
                write(nix, use_url_override(open(nix).read()))
            h, label = bump(repo, pkg)
            added.append(label)
        # versions older than one the daily bump already recorded were inserted: put the newest back
        from collect import vkey
        cur_start = {s: v['version'] for s, v in json.loads(start_vars).items() if isinstance(v, dict) and 'version' in v}
        cur_now = {s: v['version'] for s, v in json.load(open(os.path.join(d, 'vars.json'))).items() if isinstance(v, dict) and 'version' in v}
        if added and any(s in cur_now and vkey(cur_start[s]) > vkey(cur_now[s]) for s in cur_start):
            write(os.path.join(d, 'vars.json'), start_vars)
            nix = open(os.path.join(d, 'default.nix')).read()
            if 'vars.url or' in nix and 'vars.url or' not in start_nix:
                write(os.path.join(d, 'default.nix'), nix)  # keep the override; harmless without vars.url
            run(repo, 'add', '-A', f'pkgs/{pkg_path(pkg)}')
            run(repo, 'commit', '-q', '-m', f'restore {pkg} to {ver_label(cur_start)} after backfilling older versions')
    except Exception as ex:  # noqa: BLE001
        run(repo, 'reset', '-q', '--hard', start)
        summary.append(f'  - FAILED ({ex}); no version added')
        return 0
    issues = data.get('issues') or []
    summary.append(f'  - {len(added)} versions added' + (f' ({added[0]} … {added[-1]})' if added else '')
                   + (f'; {len(skipped)} already recorded or shadowed by a newer release' if skipped else ''))
    for i in issues[:15]:
        summary.append(f'  - note: {i}')
    if len(issues) > 15:
        summary.append(f'  - … {len(issues) - 15} more notes in the data file')
    return len(added)


def main():
    """One branch per package, each built on the base commit, so the bump pipeline can test and merge
    every package on its own (a broken build or a merge conflict only holds that package back)."""
    repo, data_dir, out = sys.argv[1:4]
    branches_out = sys.argv[4] if len(sys.argv) > 4 else 'branches.json'
    run(repo, 'config', 'user.name', os.environ.get('BOT_NAME', 'github-actions[bot]'))
    run(repo, 'config', 'user.email', os.environ.get('BOT_EMAIL', '41898282+github-actions[bot]@users.noreply.github.com'))
    import collect
    base = head(repo)
    packages = collect.all_packages(repo)
    only = os.environ.get('ONLY', '').split()
    if only:
        packages = [p for p in packages if p in only]
    commits = bump_commits(repo)
    data = {}
    for f in sorted(glob.glob(os.path.join(data_dir, '*.json'))):
        dd = json.load(open(f))
        data[dd['pkg']] = dd
    summary = ['# Backfill result\n', f'Built on `{base}`. Each package is on its own `bump/backfill/<pkg>` branch.\n']
    branches, total, frozen, errors = [], 0, [], []
    for pkg in packages:
        dd = data.get(pkg)
        if dd and dd['status'] == 'frozen':
            frozen.append(f'- `{pkg}`: {dd["reason"]}')
        elif dd and dd['status'] != 'ok':
            errors.append(f'- `{pkg}`: {dd["status"]} {dd.get("error", "")}')
        run(repo, 'checkout', '-q', '-B', 'work', base)
        lines = []
        try:
            restore_history(repo, pkg, lines, commits)
            convert_manual(repo, pkg, lines)
            fix_package(repo, pkg, lines)
        except Exception as ex:  # noqa: BLE001
            run(repo, 'reset', '-q', '--hard', base)
            lines.append(f'  - FAILED to restore/convert ({ex})')
        total += apply_package(repo, pkg, dd, lines)
        if head(repo) != base:
            br = 'bump/backfill/' + pkg_path(pkg)
            run(repo, 'branch', '-f', br.replace('/', '-'), 'HEAD')
            branches.append({'pkg': pkg, 'branch': br, 'local': br.replace('/', '-')})
            summary.append(f'- `{pkg}` → `{br}` ({int(run(repo, "rev-list", "--count", f"{base}..HEAD"))} commits)')
            summary += lines
        elif dd and dd['status'] == 'ok':
            summary.append(f'- `{pkg}`: nothing new')
            summary += [x for x in lines if 'note' in x]
    run(repo, 'checkout', '-q', '--detach', base)
    summary.append(f'\n**{total} versions added on {len(branches)} branches.**\n')
    summary.append('## Frozen (no new versions expected)\n')
    summary += frozen
    summary.append('\n## Collector errors\n')
    summary += errors or ['- none']
    write(out, '\n'.join(summary) + '\n')
    write(branches_out, json.dumps(branches))
    print('\n'.join(summary))


if __name__ == '__main__':
    main()
