#!/usr/bin/env python3
"""Find every version a package's vendor released after the one recorded in pkgs/<pkg>/vars.json,
with the sha256 that nix's fetchurl expects, and write them to a JSON file for apply.py.

Runs on GitHub Actions (vendor sites are reachable there). Standard library only.

usage: collect.py REPO PKG OUT.json
"""
import base64, concurrent.futures, hashlib, json, os, plistlib, re, sys, time, traceback
import urllib.error, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from versof import split_version  # noqa: E402

UA = 'sgkpxin-backfill (+https://github.com/0rg4n1z4t10n/sgkpxin)'
GUIDS = {
    'Beta': '4B2D7701-0A4F-49C8-B4CB-0C2D4043F51F',
    'CurrentThrottle': 'A1E15C18-4D18-40B0-8577-616A9470BB10',
    'Current': 'C1297A47-86C4-4C1F-97FA-950631F94777',
    'Preview': '1ac37578-5a24-40fb-892e-b89d85b6dfaa',
    'Dogfood': 'e2e9e618-e7cc-4681-a831-2f1eb16e7354',
    'Internal': '03adf619-38c6-4249-95ff-4a01c0ffc962',
}
LOG = []
BASE_REV = '9fb97cb37f53ef285631e214e7fd9ca181ec8f11'  # last upstream commit (2025-02-09)
CACHE = {}  # (version, system) -> partial vars, from the previous run's data (backfill-data branch)


def log(*a):
    msg = ' '.join(str(x) for x in a)
    print(msg, flush=True)
    LOG.append(msg)


# ---------------------------------------------------------------- http

class NotFound(Exception):
    pass


def _open(url, headers=None, timeout=60):
    h = {'User-Agent': UA}
    if headers:
        h.update(headers)
    if 'api.github.com' in url and os.environ.get('GITHUB_TOKEN'):
        h['Authorization'] = 'Bearer ' + os.environ['GITHUB_TOKEN']
    return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout)


def get(url, tries=4, headers=None):
    for i in range(tries):
        try:
            with _open(url, headers) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 410):
                raise NotFound(f'{e.code} {url}')
            err = e
        except Exception as e:  # noqa: BLE001
            err = e
        time.sleep(2 * (i + 1))
    raise RuntimeError(f'GET {url}: {err}')


def get_json(url, **kw):
    return json.loads(get(url, **kw))


def sha256_of(url, tries=3):
    """sha256 of the bytes at url (what fetchurl hashes). None when the file is gone."""
    for i in range(tries):
        try:
            h = hashlib.sha256()
            n = 0
            with _open(url, timeout=120) as r:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    h.update(b)
                    n += len(b)
            if n == 0:
                raise RuntimeError('empty body')
            return h.hexdigest(), n
        except urllib.error.HTTPError as e:
            if e.code in (400, 403, 404, 410):
                return None, e.code
            err = e
        except Exception as e:  # noqa: BLE001
            err = e
        time.sleep(3 * (i + 1))
    raise RuntimeError(f'download {url}: {err}')


def sri(hexdigest):
    return 'sha256-' + base64.b64encode(bytes.fromhex(hexdigest)).decode()


# ---------------------------------------------------------------- versions

def vkey(v):
    return tuple((0, int(c)) if c.isdigit() else (1, c) for c in split_version(v))


def newer(v, than):
    return vkey(v) > vkey(than)


# ---------------------------------------------------------------- url templates (mini nix interpolation)

def url_template(nix_src):
    m = re.search(r'^\s*url = (?:vars\.url or )?"(.*)";\s*$', nix_src, re.M)
    return m.group(1) if m else None


def render(tmpl, vars_):
    s = tmpl
    s = re.sub(r'\$\{\s*if vars\.(\w+) == "([^"]*)" then "((?:[^"$]|\$\{[^}]*\})*)" else "((?:[^"$]|\$\{[^}]*\})*)"\s*\}',
               lambda m: m.group(3) if vars_.get(m.group(1)) == m.group(2) else m.group(4), s)
    s = re.sub(r'\$\{\s*lib\.strings\.toLower vars\.(\w+)\s*\}', lambda m: vars_[m.group(1)].lower(), s)
    s = re.sub(r'\$\{\s*lib\.versions\.major version\s*\}', lambda m: split_version(vars_['version'])[0], s)
    s = re.sub(r'\$\{\s*vars\.(\w+)\s*\}', lambda m: vars_[m.group(1)], s)
    s = re.sub(r'\$\{\s*version\s*\}', lambda m: vars_['version'], s)
    if '${' in s:
        raise ValueError(f'cannot render {tmpl}')
    return s


def norm_url(u):
    u = u.replace('download-cdn.jetbrains.com', 'download.jetbrains.com')
    return urllib.parse.unquote(u.replace('%20', ' '))


# ---------------------------------------------------------------- context

class Ctx:
    def __init__(self, repo, pkg):
        self.repo, self.pkg = repo, pkg
        self.path = os.path.join(repo, 'pkgs', pkg.replace('#', '/'))
        self.vars = json.load(open(os.path.join(self.path, 'vars.json')))
        cp = os.path.join(self.path, 'conf.json')
        self.conf = json.load(open(cp)) if os.path.exists(cp) else {}
        self.nix = open(os.path.join(self.path, 'default.nix')).read()
        self.tmpl = url_template(self.nix)
        self.issues = []
        # versions are wanted from the one recorded when upstream stopped (2025-02), not from the current
        # one: the revived daily bump may already have recorded the newest release, leaving a gap below it
        from common import versions_at
        self.base = versions_at(repo, BASE_REV, pkg) or {}

    def systems(self):
        return [s for s in self.vars if s != '~']

    def current(self, sysname):
        """The version to backfill from: the one upstream had for this system when it stopped."""
        if sysname in self.base:
            return self.base[sysname]
        if self.base:
            return min(self.base.values(), key=vkey)
        return self.vars[sysname]['version']

    def url_for(self, sysname, partial):
        v = dict(self.vars[sysname])
        v.update(partial)
        return render(self.tmpl, v)

    def issue(self, msg):
        log('ISSUE', msg)
        self.issues.append(msg)


def hash_candidates(ctx, todo, workers=3):
    """todo: list of (version, sysname, partial, [extra candidate urls]). Downloads and hashes.
    Returns {(version, sysname): partial-with-hash}. The template URL is tried first; when only an
    extra URL works, the partial gets 'url' so default.nix can use it."""
    out = {}

    def one(item):
        if (item[0], item[1]) in CACHE:
            log(f'  {item[0]} {item[1]} from previous run')
            return (item[0], item[1]), CACHE[(item[0], item[1])]
        try:
            return one_(item)
        except Exception as e:  # noqa: BLE001
            log(f'  {item[0]} {item[1]}: {e}')
            return (item[0], item[1]), None

    def one_(item):
        ver, sysname, partial, extra = item
        tmpl_url = ctx.url_for(sysname, partial)
        for u in [tmpl_url] + [x for x in extra if x and x != tmpl_url]:
            if isinstance(u, tuple):  # (url, known sha256 hex): no download needed
                p = dict(partial, hash=sri(u[1]))
                if norm_url(u[0]) != norm_url(tmpl_url):
                    p['url'] = u[0]
                log(f'  {ver} {sysname} vendor checksum {u[0]}')
                return (ver, sysname), p
            hx, n = sha256_of(u)
            if hx:
                p = dict(partial, hash=sri(hx))
                if norm_url(u) != norm_url(tmpl_url):
                    p['url'] = u
                log(f'  {ver} {sysname} {n} bytes {u}')
                return (ver, sysname), p
            log(f'  {ver} {sysname} HTTP {n} {u}')
        return (ver, sysname), None

    with concurrent.futures.ThreadPoolExecutor(workers) as ex:
        for key, p in ex.map(one, todo):
            if p is None:
                ctx.issue(f'{key[0]} {key[1]}: no downloadable file')
            else:
                out[key] = p
    return out


# ---------------------------------------------------------------- JetBrains

COMMUNITY_FILE = {'PCC': '/pycharm-community-', 'IIC': '/ideaIC-'}


def c_jetbrains(ctx):
    res = {}
    for sysname in ctx.systems():
        c = ctx.conf[sysname]
        code, plat, typ = c['code'], c['plat'], c['type']
        rels = get_json(f'https://data.services.jetbrains.com/products/releases?code={code}&type={typ}')
        rels = rels.get(code, [])
        log(f'{sysname}: {len(rels)} {typ} releases of {code}')
        cur = ctx.current(sysname)
        cur_build = ctx.vars[sysname].get('buildno')
        # API lists newest first; take everything above the recorded one
        idx = next((i for i, r in enumerate(rels)
                    if r.get('version') == cur and (not cur_build or r.get('build') == cur_build)), None)
        if idx is None:
            idx = next((i for i, r in enumerate(rels) if r.get('version') == cur), None)
        if idx is None:
            cand = [r for r in rels if newer(r.get('version', '0'), cur)]
            ctx.issue(f'{sysname}: recorded {cur} not in API list, using version order')
        else:
            cand = rels[:idx]
        log(f'{sysname}: recorded {cur} at index {idx}; candidates {[r.get("version") for r in cand]}')
        for r in cand:
            dl = (r.get('downloads') or {}).get(plat)
            if not dl:
                ctx.issue(f'{r.get("version")} {sysname}: no {plat} download')
                continue
            try:
                ck = get(dl['checksumLink']).decode().split()[0]
            except Exception as e:  # noqa: BLE001
                ctx.issue(f'{r["version"]} {sysname}: checksum: {e}')
                continue
            # IntelliJ IDEA and PyCharm became one unified download in 2025.3: the community codes then
            # serve the unified (non-CE) app, which is the other variant's package, not this one.
            if code in COMMUNITY_FILE and COMMUNITY_FILE[code] not in dl['link']:
                ctx.issue(f'{r["version"]} {sysname}: community edition ended, {code} now serves the unified app ({dl["link"]})')
                continue
            partial = {'version': r['version'], 'buildno': r['build'], 'hash': sri(ck)}
            want = ctx.url_for(sysname, partial)
            if norm_url(want) != norm_url(dl['link']):
                partial['url'] = dl['link']
                ctx.issue(f'{r["version"]} {sysname}: file name changed: {dl["link"]} (template gives {want})')
            res.setdefault(r['version'], {})[sysname] = partial
    return res


# ---------------------------------------------------------------- Microsoft AutoUpdate

def mau_base(conf_sys):
    return f'https://officecdnmac.microsoft.com/pr/{GUIDS[conf_sys["chan"]]}/MacAutoupdate/0409{conf_sys["prod"]}'


def plist_dicts(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from plist_dicts(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from plist_dicts(v)


TITLE_VERSIONED = ('EDGE01', 'EDBT01', 'EDDV01', 'EDCN01', 'IMCP01', 'MSRD10', 'TEAMS10', 'TEAMS21')


def mau_versions(conf_sys):
    """{version: full-updater location or None} from the product's feeds. Like hack/pkgs/microsoft/vars.sh,
    some products carry their version in the last word of Title, the others in "Update Version"."""
    base = mau_base(conf_sys)
    by_title = conf_sys['prod'] in TITLE_VERSIONED
    found = {}
    for suffix in ('-history.xml', '.xml', '-chk.xml'):
        try:
            pl = plistlib.loads(get(base + suffix))
        except NotFound as e:
            log(f'  {e}')
            continue
        except Exception as e:  # noqa: BLE001
            log(f'  {base}{suffix}: {e}')
            continue
        dicts = [d for d in plist_dicts(pl) if 'Title' in d or 'Update Version' in d]
        log(f'  {suffix}: {len(dicts)} entries')
        for d in dicts:
            if by_title:
                t = d.get('Title')
                v = t.split()[-1] if isinstance(t, str) and t.split() else None
            else:
                v = d.get('Update Version')
            if not v or not re.match(r'^\d+(\.\d+)+$', str(v)):
                continue
            v = str(v)
            loc = d.get('FullUpdaterLocation')
            if not isinstance(loc, str):
                loc = d.get('Location') if isinstance(d.get('Location'), str) else None
            if loc and 'delta' in loc.lower():
                loc = None
            if loc or v not in found:
                found[v] = loc or found.get(v)
    log(f'  versions: {sorted(found, key=vkey)}')
    return found


OFFICE_FILE = {'MSWD2019': 'Word', 'XCEL2019': 'Excel', 'PPT32019': 'PowerPoint', 'OPIM2019': 'Outlook',
               'ONMC2019': 'OneNote', 'OLIC02': 'OfficeLicensingHelper'}
_HISTORY = None


def office_history():
    """Microsoft's "Update history for Office for Mac" pages: every release since 2019 with its build,
    and the updater file names (whose build can differ per app)."""
    global _HISTORY
    if _HISTORY is None:
        text = ''
        for u in ('https://learn.microsoft.com/en-us/officeupdates/update-history-office-for-mac',
                  'https://learn.microsoft.com/en-us/officeupdates/update-history-office-for-mac-2025',
                  'https://learn.microsoft.com/en-us/officeupdates/update-history-office-for-mac-2024'):
            try:
                text += get(u).decode('utf-8', 'replace')
            except Exception as e:  # noqa: BLE001
                log(f'  {u}: {e}')
        builds = set(f'{a}.{b}' for a, b in re.findall(r'(16\.\d+)\s*(?:\(|&#40;)\s*Build\s+(\d{8})', text))
        files = re.findall(r'Microsoft_([A-Za-z0-9]+?)_(16\.\d+\.\d{8})_(?:Updater|Installer)\.pkg', text)
        files += re.findall(r'Microsoft_(365_and_Office)_(16\.\d+\.\d{8})_(?:BusinessPro_)?Installer\.pkg', text)
        _HISTORY = (builds, files)
        log(f'  office history: {len(builds)} release builds, {len(files)} file links')
    return _HISTORY


def c_mau(ctx, extra_urls=None):
    todo = []
    for sysname in ctx.systems():
        conf_sys = ctx.conf[sysname]
        vers = mau_versions(conf_sys)
        app = OFFICE_FILE.get(conf_sys['prod'])
        if app:
            builds, files = office_history()
            per_app = {v for a, v in files if a == app}
            for v in (per_app or builds):
                vers.setdefault(v, None)
            # releases whose app-specific build isn't linked: try the release build
            if per_app:
                minors = {v.rsplit('.', 1)[0] for v in per_app}
                for v in builds:
                    if v.rsplit('.', 1)[0] not in minors:
                        vers.setdefault(v, None)
        cur = ctx.current(sysname)
        log(f'{sysname}: {len(vers)} versions in feeds; recorded {cur}')
        for v, loc in sorted(vers.items(), key=lambda kv: vkey(kv[0])):
            if newer(v, cur):
                extra = [loc] + (extra_urls(v, sysname) if extra_urls else [])
                todo.append((v, sysname, {'version': v}, extra))
    got = hash_candidates(ctx, todo)
    res = {}
    for (v, s), p in got.items():
        res.setdefault(v, {})[s] = p
    return res


def c_edge(ctx):
    """edgeupdates API: every MacOS release it still lists, with its pkg location and SHA256.
    The x86_64-darwin entry uses the same universal pkg (Microsoft only ships universal pkgs now)."""
    chan = {'EDGE01': 'Stable', 'EDBT01': 'Beta', 'EDDV01': 'Dev', 'EDCN01': 'Canary'}
    api = {}
    for prod in get_json('https://edgeupdates.microsoft.com/api/products'):
        for r in prod.get('Releases', []):
            if r.get('Platform') == 'MacOS':
                api.setdefault(prod['Product'], {})[r['ProductVersion']] = r
    todo = []
    for sysname in ctx.systems():
        conf_sys = ctx.conf[sysname]
        rels = api.get(chan[conf_sys['prod']], {})
        cur = ctx.current(sysname)
        log(f'{sysname}: API lists {sorted(rels, key=vkey)}; recorded {cur}')
        for v in sorted(rels, key=vkey):
            if not (re.match(r'^\d+\.\d+\.\d+\.\d+$', v) and newer(v, cur)):
                continue
            extra = []
            for a in rels[v].get('Artifacts', []):
                if a.get('ArtifactName') == 'pkg' and a.get('Location'):
                    if (a.get('HashAlgorithm') or '').upper() == 'SHA256' and re.match(r'^[0-9A-Fa-f]{64}$', a.get('Hash') or ''):
                        extra.append((a['Location'], a['Hash'].lower()))
                    else:
                        extra.append(a['Location'])
            todo.append((v, sysname, {'version': v}, extra))
    got = hash_candidates(ctx, todo)
    res = {}
    for (v, s), p in got.items():
        res.setdefault(v, {})[s] = p
    return res


def c_onedrive(ctx):
    vers = set()
    try:
        vers |= set(mau_versions({'chan': 'Current', 'prod': 'ONDR18'}))
    except Exception as e:  # noqa: BLE001
        ctx.issue(f'ONDR18 feed: {e}')
    try:
        man = plistlib.loads(get('https://g.live.com/0USSDMC_W5T/StandaloneProductManifest'))
        for d in plist_dicts(man):
            for k, v in d.items():
                if isinstance(v, str) and k.endswith('PkgBinaryURL'):
                    m = re.search(r'/(\d+\.\d+\.\d+\.\d+)/', v)
                    if m:
                        vers.add(m.group(1))
    except Exception as e:  # noqa: BLE001
        ctx.issue(f'standalone manifest: {e}')
    # MAU reports e.g. 25.010.0119.0002 the same way the installer path does
    todo = []
    for sysname in ctx.systems():
        cur = ctx.current(sysname)
        for v in sorted(vers, key=vkey):
            if newer(v, cur):
                todo.append((v, sysname, {'version': v}, []))
    got = hash_candidates(ctx, todo)
    res = {}
    for (v, s), p in got.items():
        res.setdefault(v, {})[s] = p
    return res


# ---------------------------------------------------------------- manual packages

def simple_download(ctx, versions, sys_partial=None, extra=None):
    """versions: iterable of version strings; download template url per system."""
    todo = []
    for sysname in ctx.systems():
        cur = ctx.current(sysname)
        for v in sorted(set(versions), key=vkey):
            if newer(v, cur):
                p = {'version': v}
                if sys_partial:
                    p.update(sys_partial(v, sysname))
                todo.append((v, sysname, p, extra(v, sysname) if extra else []))
    got = hash_candidates(ctx, todo)
    res = {}
    for (v, s), p in got.items():
        res.setdefault(v, {})[s] = p
    return res


def gh_releases(repo, pages=20):
    out = []
    for page in range(1, pages + 1):
        rs = get_json(f'https://api.github.com/repos/{repo}/releases?per_page=100&page={page}')
        if not rs:
            break
        out += rs
    return out


def c_firefox(ctx):
    pd = get_json('https://product-details.mozilla.org/1.0/firefox.json')
    vers = [r['version'] for k, r in pd['releases'].items()
            if r.get('category') in ('major', 'stability') and 'esr' not in k and 'esr' not in r['version']]
    cur = ctx.current('universal-darwin')
    res = {}
    for v in sorted(vers, key=vkey):
        if not newer(v, cur):
            continue
        try:
            sums = get(f'https://archive.mozilla.org/pub/firefox/releases/{v}/SHA256SUMS').decode()
        except Exception as e:  # noqa: BLE001
            ctx.issue(f'{v}: SHA256SUMS: {e}')
            continue
        m = re.search(r'^([0-9a-f]{64})\s+mac/en-US/Firefox ' + re.escape(v) + r'\.dmg$', sums, re.M)
        if not m:
            ctx.issue(f'{v}: no mac dmg in SHA256SUMS')
            continue
        res[v] = {'universal-darwin': {'version': v, 'hash': sri(m.group(1))}}
    return res


def c_vscode(ctx):
    vers = get_json('https://update.code.visualstudio.com/api/releases/stable')
    log(f'{len(vers)} stable releases listed, newest {vers[:3]}')
    res = {}
    for sysname in ctx.systems():
        arch = ctx.vars[sysname]['arch']
        cur = ctx.current(sysname)
        for v in vers:
            if not newer(v, cur):
                continue
            try:
                info = get_json(f'https://update.code.visualstudio.com/api/versions/{v}/{arch}/stable')
            except Exception as e:  # noqa: BLE001
                ctx.issue(f'{v} {arch}: {e}')
                continue
            res.setdefault(v, {})[sysname] = {'version': v, 'hash': sri(info['sha256hash'])}
    return res


def c_slack(ctx):
    vers = set()
    for u in ('https://slack.com/release-notes/mac/rss', 'https://slack.com/intl/en-gb/release-notes/mac/rss',
              'https://slack.com/release-notes/mac'):
        try:
            vers |= set(re.findall(r'Slack (\d+\.\d+\.\d+)', get(u).decode('utf-8', 'replace')))
        except Exception as e:  # noqa: BLE001
            log(f'  {u}: {e}')
    log(f'{len(vers)} versions found')
    return simple_download(ctx, vers, extra=lambda v, s: [
        f'https://downloads.slack-edge.com/desktop-releases/mac/{ctx.vars[s]["arch"]}/{v}/Slack-{v}-macOS.dmg'])


def c_bitwarden(ctx):
    rels = [r for r in gh_releases('bitwarden/clients', pages=10)
            if r['tag_name'].startswith('desktop-v') and not r.get('prerelease') and not r.get('draft')]
    res = {}
    cur = ctx.current('universal-darwin')
    for r in rels:
        v = r['tag_name'][len('desktop-v'):]
        if not newer(v, cur):
            continue
        name = f'Bitwarden-{v}-universal-mac.zip'
        a = next((a for a in r.get('assets', []) if a['name'] in (name, 'bit-' + name)), None)
        if not a:
            ctx.issue(f'{v}: no asset {name} (assets: {[x["name"] for x in r.get("assets", []) if "mac" in x["name"].lower() or x["name"].endswith(".dmg")]})')
            continue
        if (v, 'universal-darwin') in CACHE:
            res[v] = {'universal-darwin': CACHE[(v, 'universal-darwin')]}
            continue
        d = a.get('digest') or ''
        hx = d[7:] if d.startswith('sha256:') else sha256_of(a['browser_download_url'])[0]
        if hx:
            res[v] = {'universal-darwin': {'version': v, 'hash': sri(hx)}}
            if a['name'] != name:
                res[v]['universal-darwin']['url'] = a['browser_download_url']
    return res


def c_macfuse(ctx):
    rels = [r for r in gh_releases('macfuse/macfuse', pages=3) if not r.get('prerelease') and not r.get('draft')]
    vers = [r['tag_name'][len('macfuse-'):] for r in rels if r['tag_name'].startswith('macfuse-')]
    return simple_download(ctx, vers, extra=lambda v, s: [
        f'https://github.com/macfuse/macfuse/releases/download/macfuse-{v}/macfuse-{v}.dmg'])


def c_adguard(ctx):
    vers = set()
    try:
        for r in gh_releases('AdguardTeam/AdGuardForMac', pages=3):
            if r.get('prerelease') or r.get('draft'):
                continue
            for s in (r.get('tag_name', ''), r.get('name') or ''):
                vers |= set(re.findall(r'(\d+\.\d+\.\d+\.\d+)', s))
    except Exception as e:  # noqa: BLE001
        ctx.issue(f'github releases: {e}')
    for u in ('https://static.adtidy.org/mac/adguard-release-appcast.xml',
              'https://adguard.com/en/versions/mac/release.html', 'https://adguard.com/en/versions/mac.html'):
        try:
            t = get(u).decode('utf-8', 'replace')
            vers |= set(re.findall(r'AdGuard-(\d+\.\d+\.\d+\.\d+)\.dmg', t))
            vers |= set(re.findall(r'[Vv]ersion\s+(\d+\.\d+\.\d+\.\d+)\b', t))
        except Exception as e:  # noqa: BLE001
            log(f'  {u}: {e}')
    log(f'{len(vers)} versions found: {sorted(vers, key=vkey)}')
    return simple_download(ctx, vers)


def c_sublime(ctx):
    builds = set()
    for u in ('https://www.sublimetext.com/download', 'https://www.sublimetext.com/changelog',
              'https://www.sublimetext.com/updates/4/stable_update_check'):
        try:
            t = get(u).decode('utf-8', 'replace')
            builds |= set(re.findall(r'[Bb]uild (\d{4})\b', t)) | set(re.findall(r'"latest_version":\s*(\d{4})', t))
        except Exception as e:  # noqa: BLE001
            log(f'  {u}: {e}')
    log(f'builds found: {sorted(builds)}')
    return simple_download(ctx, builds)


def c_gpgsuite(ctx):
    vers = set()
    for u in ('https://gpgtools.org/', 'https://gpgtools.org/releases/gpgsuite/release-notes.html',
              'https://gpgtools.org/releases/gpgsuite/appcast.xml', 'https://releases.gpgtools.com/'):
        try:
            t = get(u).decode('utf-8', 'replace')
            vers |= set(re.findall(r'GPG_Suite-(\d{4}\.\d+(?:\.\d+)?)\.dmg', t))
            vers |= set(re.findall(r'GPG Suite (\d{4}\.\d+(?:\.\d+)?)\b', t))
        except Exception as e:  # noqa: BLE001
            log(f'  {u}: {e}')
    log(f'versions found: {sorted(vers)}')
    return simple_download(ctx, vers)


def c_parallels(ctx):
    vers = set()
    pages = ['https://kb.parallels.com/125053', 'https://kb.parallels.com/en/125053']
    for major in range(18, 30):
        pages.append(f'https://update.parallels.com/desktop/v{major}/parallels/parallels_updates.xml')
        pages.append(f'https://update.parallels.com/desktop/v{major}/parallels/parallels_sbscr_updates.xml')
    for u in pages:
        try:
            t = get(u, tries=2).decode('utf-8', 'replace')
        except Exception as e:  # noqa: BLE001
            log(f'  {u}: {e}')
            continue
        for a, b in re.findall(r'\b(\d{2}\.\d+\.\d+)\s*[-(]\s*(\d{5})\b', t):
            vers.add(f'{a}-{b}')
        for a, b, c, d in re.findall(r'<Major>(\d+)</Major>\s*<Minor>(\d+)</Minor>\s*<SubMinor>(\d+)</SubMinor>\s*<SubSubMinor>(\d+)</SubSubMinor>', t):
            vers.add(f'{a}.{b}.{c}-{d}')
    log(f'versions found: {sorted(vers, key=vkey)}')
    return simple_download(ctx, vers)


def c_m365(ctx):
    vers = {}
    for prod in ('SUIT15', 'MSOf14'):
        try:
            vers.update(mau_versions({'chan': 'Current', 'prod': prod}))
        except Exception as e:  # noqa: BLE001
            ctx.issue(f'{prod}: {e}')
    builds, files = office_history()
    per = {v for a, v in files if a == '365_and_Office'}
    for v in (per | builds):
        vers.setdefault(v, None)
    vers = {v: l for v, l in vers.items() if re.match(r'^16\.\d+\.\d{8}$', v)}
    log(f'{len(vers)} versions: {sorted(vers, key=vkey)[-5:]}')
    return simple_download(ctx, vers)


# ---------------------------------------------------------------- registry

FROZEN = {
    'jetbrains-appcode#release': 'AppCode was discontinued by JetBrains (Dec 2023)',
    'jetbrains-appcode#rc': 'AppCode was discontinued by JetBrains (Dec 2023)',
    'jetbrains-space-desktop': 'JetBrains Space was discontinued',
    'jetbrains-intellij-idea#edu': 'IntelliJ IDEA Edu was discontinued (last 2022.2)',
    'jetbrains-pycharm#edu': 'PyCharm Edu was discontinued (last 2022.2)',
    'microsoft-teams#1': 'Teams classic was retired; its feed (TEAMS10) now serves the new Teams',
    'microsoft-skype': 'Skype was shut down in May 2025',
    'microsoft-skype-for-business': 'Skype for Business for Mac is retired',
    'microsoft-visual-studio': 'Visual Studio for Mac was retired on 2024-08-31',
    'spotify': 'Spotify publishes no version list or versioned download for macOS',
    'microsoft-remote-desktop': 'Microsoft Remote Desktop became Windows App 11 (new app and pkg names); needs its own package',
}

COLLECTORS = {
    'microsoft-edge#stable': c_edge, 'microsoft-edge#beta': c_edge,
    'microsoft-edge#dev': c_edge, 'microsoft-edge#canary': c_edge,
    'microsoft-onedrive': c_onedrive,
    'mozilla-firefox': c_firefox,
    'microsoft-visual-studio-code': c_vscode,
    'slack': c_slack,
    'bitwarden': c_bitwarden,
    'macfuse': c_macfuse,
    'adguard': c_adguard,
    'sublime-text': c_sublime,
    'gpg-suite': c_gpgsuite,
    'parallels-desktop': c_parallels,
    'microsoft-365': c_m365,
}
for _p in ('microsoft-word', 'microsoft-excel', 'microsoft-powerpoint', 'microsoft-outlook', 'microsoft-onenote',
           'microsoft-office-licensing-helper', 'microsoft-company-portal', 'microsoft-remote-desktop',
           'microsoft-teams#2'):
    COLLECTORS[_p] = c_mau


def collector_for(pkg):
    if pkg in COLLECTORS:
        return COLLECTORS[pkg]
    if pkg.startswith('jetbrains-'):
        return c_jetbrains
    return None


def all_packages(repo):
    src = open(os.path.join(repo, 'default.nix')).read()
    names = re.findall(r'^\s*"([a-z0-9-]+)"', src, re.M)
    out = []
    for n in names:
        sub = os.path.join(repo, 'pkgs', n)
        d = open(os.path.join(sub, 'default.nix')).read()
        if 'metaderivation' in d:
            for var in re.findall(r'"([a-z0-9]+)"', re.search(r'variants = \[(.*?)\];', d, re.S).group(1)):
                out.append(f'{n}#{var}')
        else:
            out.append(n)
    return out


def main():
    repo, pkg, out = sys.argv[1:4]
    cache = os.environ.get('BACKFILL_CACHE')
    if cache and os.path.exists(cache):
        try:
            for e in json.load(open(cache)).get('entries', []):
                for s_, p_ in e['vars'].items():
                    CACHE[(e['version'], s_)] = p_
            log(f'{len(CACHE)} hashes from the previous run')
        except Exception as e:  # noqa: BLE001
            log(f'cache unreadable: {e}')
    result = {'pkg': pkg, 'status': 'ok', 'entries': [], 'issues': []}
    try:
        if pkg in FROZEN:
            result.update(status='frozen', reason=FROZEN[pkg])
        else:
            fn = collector_for(pkg)
            if fn is None:
                result.update(status='no-collector')
            else:
                ctx = Ctx(repo, pkg)
                result['current'] = {s: ctx.current(s) for s in ctx.systems()}
                found = fn(ctx)
                result['issues'] = ctx.issues
                for v in sorted(found, key=vkey):
                    result['entries'].append({'version': v, 'vars': found[v]})
                log(f'{pkg}: {len(result["entries"])} new versions')
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        result.update(status='error', error=f'{type(e).__name__}: {e}')
    result['log'] = LOG[-400:]
    with open(out, 'w') as f:
        json.dump(result, f, indent=2, sort_keys=True)


if __name__ == '__main__':
    if sys.argv[1] == '--list':
        print(json.dumps(all_packages(sys.argv[2])))
    else:
        main()
