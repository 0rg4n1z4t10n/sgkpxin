#!/usr/bin/env python3
"""Updates one package's vars.json to the vendor's newest release.

Usage: vars.py <package> <path to vars.json>

Only systems whose newest release is newer than the recorded one change, and
only then is anything downloaded to hash it. A package without a vars.json is
skipped. Exits non-zero when the vendor can't be read, so bump.sh reports it.
"""

import base64
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import plistlib

UA = 'sgkpxin-bump (+https://github.com/0rg4n1z4t10n/sgkpxin)'


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def _open(url, timeout=60):
    headers = {'User-Agent': UA}
    if 'api.github.com' in url and os.environ.get('GH_TOKEN'):
        headers['Authorization'] = 'Bearer ' + os.environ['GH_TOKEN']
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout)


def get(url, tries=4):
    err = None
    for i in range(tries):
        try:
            with _open(url) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 410):
                raise
            err = e
        except Exception as e:  # noqa: BLE001
            err = e
        time.sleep(2 * (i + 1))
    raise RuntimeError(f'GET {url}: {err}')


def get_json(url):
    return json.loads(get(url))


def sha256_of(url, tries=3):
    err = None
    for i in range(tries):
        try:
            h = hashlib.sha256()
            n = 0
            with _open(url, timeout=300) as r:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    h.update(b)
                    n += len(b)
            if n == 0:
                raise RuntimeError('empty body')
            log(f'hashed {n} bytes from {url}')
            return h.hexdigest()
        except urllib.error.HTTPError as e:
            if e.code in (400, 403, 404, 410):
                raise
            err = e
        except Exception as e:  # noqa: BLE001
            err = e
        time.sleep(3 * (i + 1))
    raise RuntimeError(f'download {url}: {err}')


def sri(hexdigest):
    return 'sha256-' + base64.b64encode(bytes.fromhex(hexdigest)).decode()


def vkey(v):
    return tuple((0, int(c), '') if c.isdigit() else (1, 0, c) for c in re.findall(r'\d+|[A-Za-z]+', v))


def newest(vs):
    vs = [v for v in vs if v]
    return max(vs, key=vkey) if vs else None


def gh_releases(repo, prefix=''):
    rels = get_json(f'https://api.github.com/repos/{repo}/releases?per_page=50')
    return [r for r in rels if not r.get('prerelease') and not r.get('draft') and r['tag_name'].startswith(prefix)]


def gh_asset_sha(release, name):
    a = next((a for a in release.get('assets', []) if a['name'] == name), None)
    if not a:
        return None, None
    d = a.get('digest') or ''
    return (d[7:] if d.startswith('sha256:') else None), a['browser_download_url']


# Each check gets the recorded vars.json and returns {system: changes} for the
# systems that have a newer release; changes always hold version and hash.

def firefox(vars_):
    v = get_json('https://product-details.mozilla.org/1.0/firefox_versions.json')['LATEST_FIREFOX_VERSION']
    out = {}
    for s, cur in vars_.items():
        if vkey(v) > vkey(cur['version']):
            sums = get(f'https://archive.mozilla.org/pub/firefox/releases/{v}/SHA256SUMS').decode()
            m = re.search(r'^([0-9a-f]{64})\s+mac/en-US/Firefox ' + re.escape(v) + r'\.dmg$', sums, re.M)
            if not m:
                raise RuntimeError(f'no mac dmg for {v} in SHA256SUMS')
            out[s] = {'version': v, 'hash': sri(m.group(1))}
    return out


def vscode(vars_):
    out = {}
    for s, cur in vars_.items():
        info = get_json(f'https://update.code.visualstudio.com/api/update/{cur["arch"]}/stable/latest')
        v = info['productVersion']
        if vkey(v) > vkey(cur['version']):
            out[s] = {'version': v, 'hash': sri(info['sha256hash'])}
    return out


def slack(vars_):
    vers = set()
    for u in ('https://slack.com/release-notes/mac/rss', 'https://slack.com/release-notes/mac'):
        try:
            vers |= set(re.findall(r'Slack (\d+\.\d+\.\d+)', get(u).decode('utf-8', 'replace')))
        except Exception as e:  # noqa: BLE001
            log(f'{u}: {e}')
    if not vers:
        raise RuntimeError('no Slack versions found')
    out = {}
    # Newest first: a version in the release notes may not be downloadable yet.
    for v in sorted(vers, key=vkey, reverse=True)[:3]:
        for s, cur in vars_.items():
            if s in out or vkey(v) <= vkey(cur['version']):
                continue
            url = f'https://downloads.slack-edge.com/desktop-releases/mac/{cur["arch"]}/{v}/Slack-{v}-macOS.dmg'
            try:
                out[s] = {'version': v, 'hash': sri(sha256_of(url)), 'url': url}
            except urllib.error.HTTPError as e:
                log(f'{url}: {e}')
    return out


def bitwarden(vars_):
    rel = gh_releases('bitwarden/clients', 'desktop-v')[0]
    v = rel['tag_name'][len('desktop-v'):]
    out = {}
    for s, cur in vars_.items():
        if vkey(v) > vkey(cur['version']):
            for name in (f'Bitwarden-{v}-universal-mac.zip', f'bit-Bitwarden-{v}-universal-mac.zip'):
                sha, url = gh_asset_sha(rel, name)
                if url:
                    out[s] = {'version': v, 'hash': sri(sha or sha256_of(url)), 'url': url}
                    break
            else:
                raise RuntimeError(f'no universal mac zip in desktop-v{v}')
    return out


def macfuse(vars_):
    rel = gh_releases('macfuse/macfuse', 'macfuse-')[0]
    v = rel['tag_name'][len('macfuse-'):]
    out = {}
    for s, cur in vars_.items():
        if vkey(v) > vkey(cur['version']):
            sha, url = gh_asset_sha(rel, f'macfuse-{v}.dmg')
            if not url:
                raise RuntimeError(f'no dmg in macfuse-{v}')
            out[s] = {'version': v, 'hash': sri(sha or sha256_of(url))}
    return out


def adguard(vars_):
    t = get('https://static.adtidy.org/mac/adguard-release-appcast.xml').decode('utf-8', 'replace')
    v = newest(re.findall(r'AdGuard-(\d+\.\d+\.\d+\.\d+)\.dmg', t))
    if not v:
        raise RuntimeError('no AdGuard dmg in the appcast')
    out = {}
    for s, cur in vars_.items():
        if vkey(v) > vkey(cur['version']):
            out[s] = {'version': v, 'hash': sri(sha256_of(f'https://static.adtidy.org/mac/release/AdGuard-{v}.dmg'))}
    return out


def sublime(vars_):
    v = str(get_json('https://www.sublimetext.com/updates/4/stable_update_check')['latest_version'])
    out = {}
    for s, cur in vars_.items():
        if vkey(v) > vkey(cur['version']):
            out[s] = {'version': v, 'hash': sri(sha256_of(f'https://download.sublimetext.com/sublime_text_build_{v}_mac.zip'))}
    return out


def gpgsuite(vars_):
    vers = set()
    for u in ('https://gpgtools.org/releases/gpgsuite/appcast.xml', 'https://gpgtools.org/'):
        try:
            vers |= set(re.findall(r'GPG_Suite-(\d{4}\.\d+(?:\.\d+)?)\.dmg', get(u).decode('utf-8', 'replace')))
        except Exception as e:  # noqa: BLE001
            log(f'{u}: {e}')
    v = newest(vers)
    if not v:
        raise RuntimeError('no GPG Suite versions found')
    out = {}
    for s, cur in vars_.items():
        if vkey(v) > vkey(cur['version']):
            out[s] = {'version': v, 'hash': sri(sha256_of(f'https://releases.gpgtools.com/GPG_Suite-{v}.dmg'))}
    return out


def parallels(vars_):
    cur_major = max(18, min(int(c['version'].split('.')[0]) for c in vars_.values()))
    vers = set()
    for major in range(cur_major, cur_major + 3):
        for f in ('parallels_sbscr_updates.xml', 'parallels_updates.xml'):
            u = f'https://update.parallels.com/desktop/v{major}/parallels/{f}'
            try:
                t = get(u, tries=2).decode('utf-8', 'replace')
            except Exception as e:  # noqa: BLE001
                log(f'{u}: {e}')
                continue
            for a, b, c, d in re.findall(r'<Major>(\d+)</Major>\s*<Minor>(\d+)</Minor>\s*<SubMinor>(\d+)</SubMinor>\s*<SubSubMinor>(\d+)</SubSubMinor>', t):
                vers.add(f'{a}.{b}.{c}-{d}')
    v = newest(vers)
    if not v:
        raise RuntimeError('no Parallels Desktop versions found')
    out = {}
    for s, cur in vars_.items():
        if vkey(v) > vkey(cur['version']):
            url = f'https://download.parallels.com/desktop/v{v.split(".")[0]}/{v}/ParallelsDesktop-{v}.dmg'
            out[s] = {'version': v, 'hash': sri(sha256_of(url))}
    return out


def m365(vars_):
    # Microsoft AutoUpdate has no feed for the suite installer any more; its
    # download link redirects to the newest installer, whose name holds the
    # version. New releases are only on this CDN (officecdn.microsoft.com
    # answers 400 for them).
    out = {}
    for s, cur in vars_.items():
        live = cur.get('live') or 'https://go.microsoft.com/fwlink/?linkid=2158744'
        req = urllib.request.Request(live, headers={'User-Agent': UA}, method='HEAD')
        with urllib.request.urlopen(req, timeout=60) as r:
            url = r.geturl()
        m = re.search(r'/([0-9A-Fa-f-]{36})/MacAutoupdate/Microsoft_365_and_Office_(16\.\d+\.\d+)_BusinessPro_Installer\.pkg$', url)
        if not m:
            raise RuntimeError(f'unexpected installer link {url}')
        guid, v = m.groups()
        if vkey(v) > vkey(cur['version']):
            out[s] = {'version': v, 'hash': sri(sha256_of(url)), 'url': url, 'guid': guid}
    return out


CHECKS = {
    'adguard': adguard,
    'bitwarden': bitwarden,
    'gpg-suite': gpgsuite,
    'macfuse': macfuse,
    'microsoft-365': m365,
    'microsoft-visual-studio-code': vscode,
    'mozilla-firefox': firefox,
    'parallels-desktop': parallels,
    'slack': slack,
    'sublime-text': sublime,
}


def main():
    pkg, path = sys.argv[1], sys.argv[2]
    if not os.path.exists(path):
        log(f'{pkg}: no vars.json yet, skipped')
        return
    with open(path) as f:
        vars_ = json.load(f)
    systems = {s: c for s, c in vars_.items() if s != '~' and isinstance(c, dict) and 'version' in c}
    changes = CHECKS[pkg](systems)
    if not changes:
        log(f'{pkg}: up to date')
        return
    for s, c in changes.items():
        vars_[s] = {**vars_[s], **c}
        log(f'{pkg} {s}: {systems[s]["version"]} -> {c["version"]}')
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(vars_, f, indent=2, sort_keys=True)
        f.write('\n')
    os.replace(tmp, path)


if __name__ == '__main__':
    main()
