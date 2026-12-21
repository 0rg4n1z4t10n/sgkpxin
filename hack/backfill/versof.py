"""Port of util/versOf.nix (builtins.splitVersion + sepsOf + versOf')."""
import re


def split_version(v):
    comps, i, n = [], 0, len(v)
    while i < n:
        c = v[i]
        if c in '.-':
            i += 1
            continue
        j = i
        if c.isdigit():
            while j < n and v[j].isdigit():
                j += 1
        else:
            while j < n and not v[j].isdigit() and v[j] not in '.-':
                j += 1
        comps.append(v[i:j])
        i = j
    return comps


def seps_of(ver, comps):
    seps = []
    for comp in comps:
        idx = ver.find(comp)
        seps.append(ver[:idx])
        ver = ver[idx + len(comp):]
    seps.append(ver)
    return seps


def vers_of(ver):
    comps = split_version(ver)
    seps = seps_of(ver, comps)
    out, prefix = [], ''
    for idx, sep in enumerate(seps):
        if idx >= len(comps):
            if sep != '':
                out.append(prefix + sep)
            break
        prefix = prefix + sep + comps[idx]
        out.append(prefix)
    return out


if __name__ == '__main__':
    for v in ['2024.3.2.1', '16.93.25011212', '1.2.10.760.g52970952-1108', '18.2.0-53488', '4143', '2.5.3']:
        print(v, vers_of(v))
