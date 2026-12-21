"""Turn the hand-written ("manual") packages into vars.json packages, keeping the current version.

Writes pkgs/<pkg>/default.nix + pkgs/<pkg>/vars.json in REPO (working tree only)."""
import base64, json, os, re, sys

MANUAL = ['adguard', 'bitwarden', 'gpg-suite', 'macfuse', 'microsoft-365', 'microsoft-visual-studio-code',
          'mozilla-firefox', 'parallels-desktop', 'slack', 'sublime-text']

DATA_BLOCK = '''  data = builtins.fromJSON ( builtins.readFile ./vars.json );
  plat = stdenv.hostPlatform.system;
  vars = data.${plat} or ( data.universal-darwin or ( data.x86_64-darwin or ( throw "${plat} is not supported" )));
'''


def sri(h):
    if h.startswith('sha256-'):
        return h
    return 'sha256-' + base64.b64encode(bytes.fromhex(h)).decode()


def parse_attrs(body, scope):
    out = {}
    for k, v in re.findall(r'^\s*([A-Za-z_]+)\s*=\s*"([^"]*)";', body, re.M):
        out[k] = v
    for k, v in list(out.items()):
        out[k] = re.sub(r'\$\{([A-Za-z_]+)\}', lambda m: out.get(m.group(1), m.group(0)), v)
    return out


def convert(src):
    m = re.search(r'^  vars = \{\n(.*?)^  \}[^\n]*;\n', src, re.M | re.S)
    block = m.group(1)
    per_sys = re.findall(r'^\s{4}([a-z0-9_-]+-darwin) = rec \{\n(.*?)^\s{4}\};', block, re.M | re.S)
    if per_sys:
        data = {s: parse_attrs(b, s) for s, b in per_sys}
    else:
        attrs = parse_attrs(block, None)
        ver = re.search(r'^  version = "([^"]+)";', src, re.M).group(1)
        attrs['version'] = ver
        data = {'universal-darwin': attrs}
    for v in data.values():
        v['hash'] = sri(v['hash'])
    new = src[:m.start()] + DATA_BLOCK + src[m.end():]
    new = re.sub(r'^  version = "[^"]+";', '  version = vars.version;', new, flags=re.M)
    new = new.replace('sha256 = "${vars.hash}";', 'hash = vars.hash;').replace('sha256 = vars.hash;', 'hash = vars.hash;')
    return new, data


if __name__ == '__main__':
    repo = sys.argv[1]
    for p in MANUAL:
        path = f'{repo}/pkgs/{p}'
        if os.path.exists(f'{path}/vars.json'):
            continue  # converted already
        src = open(f'{path}/default.nix').read()
        new, data = convert(src)
        open(f'{path}/default.nix', 'w').write(new)
        open(f'{path}/vars.json', 'w').write(json.dumps(data, indent=2, sort_keys=True) + '\n')
        print(p, json.dumps(data))
