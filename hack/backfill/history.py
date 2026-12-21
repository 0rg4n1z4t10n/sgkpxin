"""Rebuild every package's vers.json from the bump commits in git history."""
import json, re, sys
from common import git, versions_at, merge_vers, show, pkg_path, dump

BUMP = re.compile(r'^bump (\S+) to ')


def bump_commits(repo):
    out = {}
    for line in git(repo, 'log', '--reverse', '--topo-order', '--format=%H%x09%s', 'HEAD').splitlines():
        h, s = line.split('\t', 1)
        m = BUMP.match(s)
        if m:
            out.setdefault(m.group(1), []).append(h)
    return out


def rebuild(repo):
    res = {}
    for pkg, commits in bump_commits(repo).items():
        vers = {}
        for h in commits:
            cur = versions_at(repo, h, pkg)
            if cur:
                vers = merge_vers(vers, cur, h)
        res[pkg] = vers
    return res


if __name__ == '__main__':
    repo = sys.argv[1]
    res = rebuild(repo)
    for pkg, vers in sorted(res.items()):
        p = f'pkgs/{pkg_path(pkg)}/vers.json'
        cur = show(repo, 'HEAD', p)
        cur = json.loads(cur) if cur else {}
        n_old = sum(len(v) for v in cur.values())
        n_new = sum(len(v) for v in vers.values())
        same = cur == vers
        missing = {s: sorted(set(vers.get(s, {})) - set(cur.get(s, {}))) for s in vers}
        diff = {s: [k for k in cur.get(s, {}) if k in vers.get(s, {}) and cur[s][k] != vers[s][k]] for s in cur}
        print(f'{pkg}: current={n_old} rebuilt={n_new} same={same} '
              f'gained={sum(len(x) for x in missing.values())} differing={sum(len(x) for x in diff.values())} '
              f'lost={sum(1 for s in cur for k in cur[s] if k not in vers.get(s, {}))}')
