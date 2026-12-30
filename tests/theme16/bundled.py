#!/usr/bin/env python3
"""Every bundled theme that this repository adds, held to one contract.

Each names itself, sets every UI role and syntax attr that quiver-dark sets,
is embedded, and is readable in truecolor, 256 and 16 colours. A port keeps
its upstream's colours for the main roles. No two bundled themes are near
copies of each other. This reads sources only: the editor's compiler and
picker are `src/edit_theme_bundled_test.lu`'s.
"""
import argparse
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from palette import ROOT, distances, inventory, judge, parse, rendered, self_test

# Palettes of our own.
ORIGINALS = '''
emberglass coal-moss deep-harbor plum-slate oxide-dusk midnight-signal
polar-night cedar-shadow ink-lantern ash-violet terracotta-night glacier-ink
paper-sun porcelain-bay limewash snow-contrast linen-contrast fog-garden
sandstone-page morning-mist copper-tide orchid-rain saffron-iron
cherry-static arctic-voltage moss-beacon rusted-sky violet-river cedar-ember
slate-coral boreal-flame velvet-circuit chalk-citrus mint-letter rose-ledger
cloud-copper ivory-signal ocean-parchment plum-snow console-orchard
'''.split()

# Ports: each file's header names its upstream and carries its licence.
PORTS = '''
tokyo-night palenight everforest kanagawa rose-pine github-dark nightfox
horizon monokai ayu-dark snazzy cobalt2 moonlight one-light tomorrow-night
night-owl synthwave rose-pine-dawn everforest-light ayu-light
'''.split()

# Bundled before this contract; compared with the others, not judged here.
EARLIER = '''
catppuccin-latte catppuccin-mocha dracula gruvbox-dark gruvbox-light nord
quiver-16 quiver-dark quiver-light solarized-dark solarized-light
'''.split()
NAMES = ORIGINALS + PORTS

# The nearest established pair is nord/quiver-dark at 7.3660; no pair may be
# nearer. An original, and either port below, stands 8.0 from every theme.
FLOOR = 7.36
APART_FLOOR = 8.0
APART = set(ORIGINALS) | {'palenight', 'rose-pine-dawn'}

# Each value is a measured lower bound, rounded down at four decimals.
# The 16-colour tier is never excepted: those foregrounds are ours to tune.
EXCEPTIONS = {
    ('tokyo-night', 'comment/bg', 'truecolor'): (2.7621, 'upstream colour kept'),
    ('tokyo-night', 'comment/bg', '256'): (2.81869, 'upstream colour kept'),
    ('palenight', 'comment/bg', 'truecolor'): (2.84025, 'upstream colour kept'),
    ('palenight', 'comment/bg', '256'): (2.18291, 'upstream colour kept'),
    ('kanagawa', 'comment/bg', '256'): (2.88199, 'upstream colour kept'),
    ('horizon', 'comment/bg', 'truecolor'): (1.97435, 'upstream colour kept'),
    ('horizon', 'comment/bg', '256'): (2.04805, 'upstream colour kept'),
    ('snazzy', 'comment/bg', 'truecolor'): (2.48904, 'upstream colour kept'),
    ('snazzy', 'comment/bg', '256'): (2.18291, 'upstream colour kept'),
    ('one-light', 'comment/bg', 'truecolor'): (2.46844, 'upstream colour kept'),
    ('one-light', 'comment/bg', '256'): (2.67915, 'upstream colour kept'),
    ('ayu-light', 'comment/bg', 'truecolor'): (2.09202, 'upstream colour kept'),
    ('ayu-light', 'comment/bg', '256'): (2.12035, 'upstream colour kept'),
    ('everforest-light', 'comment/bg', 'truecolor'): (2.55864, 'upstream colour kept'),
    ('everforest-light', 'comment/bg', '256'): (2.96662, 'upstream colour kept'),
}

PORT_BASE = {
    'palenight': ('292d3e', 'bfc7d5'),
    'rose-pine-dawn': ('faf4ed', '464261'),
}

# Upstream role assignments, in keyword/string/function/comment/type order.
PORT_ROLES = {
    'tokyo-night': ('7dcfff','9ece6a','7aa2f7','565f89','2ac3de'),
    'palenight': ('ff5370','c3e88d','82b1ff','697098','ffcb6b'),
    'everforest': ('e67e80','a7c080','a7c080','859289','dbbc7f'),
    'kanagawa': ('957fb8','98bb6c','7e9cd8','727169','7aa89f'),
    'rose-pine': ('31748f','f6c177','ebbcba','908caa','9ccfd8'),
    'github-dark': ('ff7b72','a5d6ff','d2a8ff','8b949e','ffa657'),
    'nightfox': ('9d79d6','81b29a','86abdc','738091','dbc074'),
    'horizon': ('a86ec9','e4a88a','24a1ad','4c4d53','fac29a'),
    'monokai': ('f92672','e6db74','a6e22e','9ca0a4','66d9ef'),
    'ayu-dark': ('ff7733','b8cc52','ffb454','5c6773','36a3d9'),
    'snazzy': ('ff6ac1','f3f99d','57c7ff','606580','9aedfe'),
    'cobalt2': ('ff9d00','a5ff90','ffc600','0088ff','ff68b8'),
    'moonlight': ('af9fff','7af8ca','7cafff','7a88cf','ff966c'),
    'one-light': ('a626a4','50a14f','4078f2','a0a1a7','986801'),
    'tomorrow-night': ('de935f','b5bd68','81a2be','969896','81a2be'),
    'night-owl': ('c792ea','ecc48d','82aaff','637777','ffcb8b'),
    'synthwave': ('fede5d','ff8b39','36f9f6','848bbd','fe4450'),
    'rose-pine-dawn': ('286983','ea9d34','d7827e','797593','56949f'),
    'everforest-light': ('f85552','8da101','8da101','939f91','dfa000'),
    'ayu-light': ('ff7733','86b300','f29718','abb0b6','36a3d9'),
}


def port_errors(name):
    doc = parse((ROOT/'runtime/themes'/f'{name}.fl').read_text())
    wanted = list(zip(('bg', 'fg'), (doc['ui']['bg'], doc['ui']['fg']), PORT_BASE.get(name, ())))
    syntax = ('keyword', 'string', 'function', 'comment', 'type')
    wanted += [(role, doc['attrs'][role]['fg'], hexes) for role, hexes in zip(syntax, PORT_ROLES[name])]
    return [f'FAIL {name} upstream-colour:{role}' for role, value, hexes in wanted
            if rendered(value, doc['palette'], 0) != tuple(bytes.fromhex(hexes))]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--only', nargs='+', choices=NAMES)
    args = ap.parse_args()
    self_test()
    given = inventory()
    errors = []
    for name in args.only or NAMES:
        found = judge(name, *given, EXCEPTIONS)
        if name in PORT_ROLES and (ROOT/'runtime/themes'/f'{name}.fl').exists():
            try:
                found += port_errors(name)
            except (KeyError, TypeError, ValueError) as exc:
                found.append(f'FAIL {name} upstream-colour invalid: {exc}')
        errors += found
        if not found:
            print('PASS theme-bundled ' + name)
    installed = sorted(p.stem for p in (ROOT/'runtime/themes').glob('*.fl'))
    errors += [f'MISSING {name}' for name in sorted(set(EARLIER) - set(installed))]
    errors += [f'FAIL unexpected-theme {name}' for name in sorted(set(installed) - set(EARLIER) - set(NAMES))]
    try:
        near = distances(installed)
        close = [(score, a, b) for score, a, b in near
                 if score < (APART_FLOOR if a in APART or b in APART else FLOOR)]
        errors += [f'FAIL near-copy {a} {b} {score:.4f}' for score, a, b in close]
        if near and not close:
            score, a, b = near[0]
            print(f'PASS theme-bundled-distance themes={len(installed)} pairs={len(near)} nearest={a}/{b} {score:.4f}')
    except (KeyError, TypeError, ValueError) as exc:
        errors.append(f'FAIL near-copy invalid-theme: {exc}')
    for error in errors:
        print(error)
    print(f'RESULT failed={len(errors)} themes={len(args.only or NAMES)}')
    return int(bool(errors))


if __name__ == '__main__':
    sys.exit(main())
