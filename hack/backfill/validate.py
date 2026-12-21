#!/usr/bin/env python3
"""Evaluate every recorded version of the packages the backfill touched, for both systems, with nix,
and check that attr <pkg>!<ver> really evaluates to version <ver> with a src hash.

usage: validate.py REPO BASE PKG... > report.md   (needs nix and a full git clone)
Exits 1 when an attr whose commit is new since BASE is broken; older broken attrs are only reported."""
import json, os, subprocess, sys

EXPR = r'''
{ system, names }:
let
  set = import ./. { pkgs = import <nixpkgs> { inherit system; config.allowUnfree = true; }; };
  one = n: let d = set.${n}; in { version = d.version; hash = d.src.outputHash; url = builtins.head ( d.src.urls or [ d.src.url ] ); };
in builtins.listToAttrs ( map ( n: { name = n; value = one n; } ) names )
'''


def nix_eval(repo, system, names):
    with open(os.path.join(repo, '.validate.nix'), 'w') as f:
        f.write(EXPR)
    with open(os.path.join(repo, '.validate-names.json'), 'w') as f:
        json.dump(names, f)
    r = subprocess.run(['nix', 'eval', '--impure', '--json', '-f', '.validate.nix',
                        '--argstr', 'system', system, '--arg', 'names', 'builtins.fromJSON (builtins.readFile ./.validate-names.json)'],
                       cwd=repo, capture_output=True, text=True)
    if r.returncode:
        lines = r.stderr.strip().splitlines()
        errs = [l.strip() for l in lines if 'error' in l.lower()]
        return None, (errs[-3:] or lines[-3:])
    return json.loads(r.stdout), None


def main():
    repo, base, pkgs = sys.argv[1], sys.argv[2], sys.argv[3:]
    new_revs = set(subprocess.run(['git', '-C', repo, 'rev-list', f'{base}..HEAD'], capture_output=True, text=True).stdout.split())
    print('# Validation of recorded versions\n')
    total_ok = total_bad = new_bad = 0
    for pkg in pkgs:
        vp = os.path.join(repo, 'pkgs', pkg.replace('#', '/'), 'vers.json')
        if not os.path.exists(vp):
            continue
        vers = json.load(open(vp))
        if os.environ.get('VALIDATE_DEBUG'):
            nix_eval(repo, 'aarch64-darwin', [])
            k = sorted(vers.get('aarch64-darwin', vers.get('universal-darwin', {})))[-1:]
            r = subprocess.run(['nix', 'eval', '--impure', '--json', '--show-trace', '-f', '.validate.nix',
                                '--argstr', 'system', 'aarch64-darwin', '--arg', 'names', json.dumps([f'{pkg}!{x}' for x in k])],
                               cwd=repo, capture_output=True, text=True)
            print(r.stdout[:2000], r.stderr[-4000:], file=sys.stderr)
        bad = []
        ok = 0
        for system in ('aarch64-darwin', 'x86_64-darwin'):
            keys = sorted(set(vers.get(system, {})) | set(vers.get('universal-darwin', {})) | set(vers.get('x86_64-darwin', {}) if system == 'x86_64-darwin' else []))
            names = [f'{pkg}!{k}' for k in keys]
            res, err = nix_eval(repo, system, names)
            if res is None:  # fall back to one by one to find the broken ones
                res = {}
                for n in names:
                    r1, e1 = nix_eval(repo, system, [n])
                    if r1 is None:
                        bad.append(f'{system} `{n}`: {" / ".join(e1)}')
                    else:
                        res.update(r1)
            revs = {f'{pkg}!{k}': r for src in (vers.get('x86_64-darwin', {}), vers.get('universal-darwin', {}), vers.get(system, {})) for k, r in src.items()}
            for n in names:
                if n not in res and any(f'`{n}`' in b for b in bad) and revs.get(n) in new_revs:
                    new_bad += 1
            for n, v in res.items():
                want = n.split('!', 1)[1]
                if not (v['version'] == want or v['version'].startswith(want)) or not v['hash']:
                    bad.append(f'{system} `{n}` evaluates to version {v["version"]} hash {v["hash"]}')
                    if revs.get(n) in new_revs:
                        new_bad += 1
                else:
                    ok += 1
        total_ok += ok
        total_bad += len(bad)
        print(f'- `{pkg}`: {ok} attrs ok, {len(bad)} bad')
        for b in bad[:20]:
            print(f'  - {b}')
    print(f'\n**{total_ok} ok, {total_bad} bad, {new_bad} of them added by this backfill**')
    sys.exit(1 if new_bad else 0)


if __name__ == '__main__':
    main()
