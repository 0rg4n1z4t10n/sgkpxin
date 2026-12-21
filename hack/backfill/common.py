import json, re, subprocess
from versof import vers_of

SYSTEMS_FALLBACK = ['aarch64-darwin', 'x86_64-darwin']


def git(repo, *args, check=True):
    return subprocess.run(['git', '-C', repo, *args], check=check, capture_output=True, text=True).stdout


def pkg_path(pkg):
    return pkg.replace('#', '/')


def show(repo, rev, path):
    r = subprocess.run(['git', '-C', repo, 'show', f'{rev}:{path}'], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def platforms_of(nix_src):
    m = re.search(r'platforms\s*=\s*with\s+platforms;\s*\[(.*?)\]', nix_src, re.S)
    if not m:
        return None
    return re.findall(r'"([^"]+)"', m.group(1))


def default_nix(repo, rev, pkg):
    """default.nix of a package; variants have their own default.nix."""
    return show(repo, rev, f'pkgs/{pkg_path(pkg)}/default.nix')


def vars_for(data, plat):
    for k in (plat, 'universal-darwin', 'x86_64-darwin'):
        if k in data:
            return data[k]
    return None


def inline_version(nix_src, plat):
    """Version of an inline package for a platform (slack / vscode have per-arch blocks)."""
    m = re.search(r'^\s*version\s*=\s*"([^"]+)";', nix_src, re.M)
    if m:
        return m.group(1)
    vs = re.findall(r'^\s*version\s*=\s*"([^"]+)";', nix_src, re.M)
    return vs[0] if vs else None


def versions_at(repo, rev, pkg):
    """{system: version} the package had at rev (as vers.nix computes it)."""
    src = default_nix(repo, rev, pkg)
    if src is None:
        return None
    plats = platforms_of(src) or SYSTEMS_FALLBACK
    vj = show(repo, rev, f'pkgs/{pkg_path(pkg)}/vars.json')
    out = {}
    if vj is not None:
        data = json.loads(vj)
        for p in plats:
            v = vars_for(data, p)
            if v and 'version' in v:
                out[p] = v['version']
    else:
        for p in plats:
            v = inline_version(src, p)
            if v:
                out[p] = v
    return out


def dump(obj):
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + '\n'


def merge_vers(old, cur_versions, rev):
    new = {s: dict(v) for s, v in old.items()}
    for sysname, ver in cur_versions.items():
        d = new.setdefault(sysname, {})
        for pv in vers_of(ver):
            d[pv] = rev
    return new
