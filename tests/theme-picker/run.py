#!/usr/bin/env python3
"""Drive the theme chooser and all bundled themes in a source-free PTY.

Each row opens a fresh editor with a scratch HOME and watches screen cells,
not just a theme name. Keep the VT snapshots and wire under --out on red.
"""
import argparse
from pathlib import Path
import re
import runpy
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
UI = runpy.run_path(str(ROOT / 'tools/terminal-ui-row'))
Session, find, sgr = UI['Session'], UI['find'], UI['sgr']
TITLE = 'Theme preview'
DOWN = b'\x1b[B'
UP = b'\x1b[A'
HOME = b'\x1b[H'
PAGE_DOWN = b'\x1b[6~'
ESC = b'\x1b'
ENTER = b'\r'
DARK = 'quiver-dark'
LIGHT = 'quiver-light'


def rgb(code):
    return ('rgb', *bytes.fromhex(code))


# Document background and Wolf keyword foreground, independent of the files
# under test. A fallback or a name that's accepted but never loaded fails.
COLORS = {
    'catppuccin-latte': (rgb('eff1f5'), rgb('8839ef')),
    'catppuccin-mocha': (rgb('1e1e2e'), rgb('cba6f7')),
    'dracula': (rgb('282a36'), rgb('bd93f9')),
    'gruvbox-dark': (rgb('282828'), rgb('d3869b')),
    'gruvbox-light': (rgb('fbf1c7'), rgb('8f3f71')),
    'nord': (rgb('2e3440'), rgb('b48ead')),
    'quiver-16': (('index', 0), ('index', 13)),
    DARK: (rgb('12141a'), rgb('c678dd')),
    LIGHT: (rgb('ffffff'), rgb('cf222e')),
    'solarized-dark': (rgb('002b36'), rgb('6c71c4')),
    'solarized-light': (rgb('fdf6e3'), rgb('6c71c4')),
}


def has(rows, text):
    return any(text in line for line in rows)


def themed(frame, name, background=None):
    vt, rows = frame
    document = UI['DOCUMENT'] if len(rows[0]) >= 30 else "if true"
    x, y = find(rows, document)
    want_bg, want_kw = COLORS[name]
    if background is not None:
        want_bg = background
    # The cursor occupies the first comment line, away from these cells.
    for i in range(len(document)):
        fg, bg, _ = vt.cells[y, x + i][1]
        assert bg == want_bg, (name, 'document background', bg, want_bg)
        if i < 2:
            assert fg == want_kw, (name, 'keyword foreground', fg, want_kw)


def open_picker(s, chord=True):
    s.send(b'th' if chord else b':ed.theme.pick\r')
    frame = s.frame('picker')
    assert has(frame[1], TITLE), 'picker did not open'
    return frame


def preview(s, background=None):
    open_picker(s)
    s.send(DOWN)
    frame = s.frame('preview')
    assert has(frame[1], TITLE), 'preview closed the picker'
    themed(frame, LIGHT, background)


def applied(s, name=LIGHT, label='applied', background=None):
    frame = s.frame(label)
    assert not has(frame[1], TITLE), 'picker did not close'
    themed(frame, name, background)
    assert has(frame[1], f'theme: {name} (this session)'), 'no session apply message'


def open_row(s):
    frame = open_picker(s)
    _, y = find(frame[1], DARK)
    assert 'current' in frame[1][y], 'current tag not on the active theme'
    assert has(frame[1], 'catppuccin-latte') and has(frame[1], 'solarized-light'), 'bundled names missing'
    assert has(frame[1], 'Enter/Space/click apply | Esc cancel'), 'no apply instructions'
    themed(frame, DARK)
    # In a prompt it also opens without arguments. Refusing extra arguments
    # and ranges must not change or replace the active theme.
    s.send(ESC)
    s.send(b':ed.theme.pick foo\r')
    assert not has(s.frame('extra-argument')[1], TITLE), 'accepted an argument'
    s.send(ESC)
    s.send(b':1ed.theme.pick\r')
    assert not has(s.frame('range')[1], TITLE), 'accepted a range'
    s.send(ESC)
    open_picker(s, chord=False)


def move_row(s):
    preview(s)
    s.send(b'\x16')  # Ctrl+V does not split or apply.
    assert has(s.frame('no-split')[1], TITLE), 'split-accept closed the picker'
    s.send(UP)
    frame = s.frame('back')
    assert has(frame[1], TITLE), 'moving back closed the picker'
    themed(frame, DARK)
    s.send(b'gruvbox-light')
    frame = s.frame('filter')
    assert has(frame[1], TITLE) and has(frame[1], '1/11'), 'filter did not narrow the themes'
    # The held dark row is gone; the display and preview agree on the new selection.
    themed(frame, 'gruvbox-light')


def escape_row(s):
    preview(s)
    s.send(ESC)
    frame = s.frame('cancelled')
    assert not has(frame[1], TITLE), 'Escape did not close the picker'
    themed(frame, DARK)


def enter_row(s):
    preview(s)
    s.send(ENTER)
    applied(s)


def space_row(s):
    preview(s)
    s.send(b' ')
    applied(s)


def click_row(s):
    _, rows = open_picker(s)
    x, y = find(rows, LIGHT)
    s.send(sgr(0, x, y))
    s.send(sgr(0, x, y, release=True))
    applied(s)


def small_row(s):
    s.send(b'th')
    frame = s.frame('refused')
    assert not has(frame[1], TITLE), 'opened below minimum size'
    # Width 23 clips the diagnostic; height alone does not.
    message = 'terminal too small' if s.cols == 23 else 'terminal too small for theme picker'
    assert has(frame[1], message), 'missing small terminal diagnostic'
    themed(frame, DARK)


def user_themes(s):
    directory = s.cwd / 'config/yew/themes'
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def invalid_row(s):
    (user_themes(s) / 'zz-broken.fl').write_text('invalid =\n')
    preview(s)
    s.send(b'\x1b[F')  # End selects the bad row after the valid preview.
    frame = s.frame('preview-failed')
    assert has(frame[1], 'zz-broken.fl:'), 'loader did not diagnose the failed preview'
    themed(frame, LIGHT)
    s.send(ENTER)
    frame = s.frame('apply-refused')
    assert not has(frame[1], TITLE), 'apply failure left the picker open'
    assert has(frame[1], 'selected preview failed'), 'no apply failure diagnostic'
    themed(frame, DARK)


def truncated_row(s):
    directory = user_themes(s)
    # Populate in reverse order, with names that sort before the bundled
    # names. The warning and the first retained name must be visible.
    for i in reversed(range(260)):
        (directory / f'a-extra-{i:03d}.fl').write_text('invalid =\n')
    original = (ROOT / 'runtime/themes/quiver-dark.fl').read_text()
    (directory / 'a-extra-000.fl').write_text(original.replace('name: "quiver-dark"',
                                                               'name: "a-extra-000"'))
    open_picker(s)
    rows = s.frame('limited')[1]
    assert has(rows, 'theme list limited to 256 names'), 'missing truncation warning'
    assert has(rows, '256/256'), 'inventory count was not capped'
    assert has(rows, 'a-extra-000'), 'truncation did not retain the first lexical name'


def many_themes(s):
    directory = user_themes(s)
    original = (ROOT / 'runtime/themes/quiver-dark.fl').read_text()
    backgrounds = {}
    for i in range(42):
        name = f'zz-wide-{i:02d}'
        bg = f'{0x212100 + i:06x}'
        (directory / f'{name}.fl').write_text(
            original.replace('name: "quiver-dark"', f'name: "{name}"')
                    .replace('bg: "#12141a"', f'bg: "#{bg}"'))
        backgrounds[name] = rgb(bg)
    return backgrounds


def selected_name(frame, names):
    vt, rows = frame
    selected = []
    for y, line in enumerate(rows):
        words = line.split()
        if words and words[0] in names and 7 in vt.cells[y, line.index(words[0])][1][2]:
            selected.append(words[0])
    assert len(selected) == 1, ('selected theme rows', selected)
    return selected[0]


def exact_row(s, short, long):
    directory = user_themes(s)
    original = (ROOT / 'runtime/themes/quiver-dark.fl').read_text()
    backgrounds = {short: '313539', long: 'e9effb'}
    for name, bg in backgrounds.items():
        (directory / f'{name}.fl').write_text(
            original.replace('name: "quiver-dark"', f'name: "{name}"')
                    .replace('bg: "#12141a"', f'bg: "#{bg}"'))
    s.send(f':theme {long}\r'.encode())
    themed(s.frame('longer-theme'), DARK, rgb(backgrounds[long]))
    assert selected_name(open_picker(s), backgrounds) == long, 'longer sibling did not start selected'
    s.send(short[:-1].encode())
    frame = s.frame('prefix')
    assert selected_name(frame, backgrounds) == long, 'prefix displaced the current theme'
    themed(frame, DARK, rgb(backgrounds[long]))
    s.send(short[-1:].encode())
    frame = s.frame('exact')
    selected = selected_name(frame, backgrounds)
    assert selected == short, ('exact selection', selected, short)
    themed(frame, DARK, rgb(backgrounds[short]))
    s.send(ENTER)
    frame = s.frame('applied-exact')
    assert not has(frame[1], TITLE), 'picker did not close'
    assert has(frame[1], f'theme: {short} (this session)'), 'Enter did not apply the exact theme'
    themed(frame, DARK, rgb(backgrounds[short]))


def last_preview(frame, backgrounds):
    last = max(backgrounds)
    selected = selected_name(frame, backgrounds.keys() | COLORS.keys())
    assert selected == last, ('last selectable theme', selected, last)
    themed(frame, DARK, backgrounds[last])


def many_down_row(s):
    backgrounds = many_themes(s)
    open_picker(s)
    s.send(HOME)
    for _ in range(len(backgrounds) + len(COLORS) - 1):
        s.send(DOWN, .04)
    s.pump(.2)
    last_preview(s.frame('last-by-down'), backgrounds)


def many_page_row(s):
    backgrounds = many_themes(s)
    open_picker(s)
    s.send(HOME)
    for _ in range(8):
        s.send(PAGE_DOWN)
    last_preview(s.frame('last-by-page-down'), backgrounds)
    # A non-empty query must also keep more than 32 ranked matches.
    s.send(b'zz-wide')
    frame = s.frame('many-matches')
    assert has(frame[1], f'{len(backgrounds)}/{len(backgrounds) + len(COLORS)}')
    s.send(HOME)
    for _ in range(8):
        s.send(PAGE_DOWN)
    last_preview(s.frame('filtered-last-by-page-down'), backgrounds)


def selectable_total_row(s):
    backgrounds = many_themes(s)
    names = sorted(backgrounds.keys() | COLORS.keys())
    _, rows = open_picker(s)
    footer = next((line for line in rows if 'click apply' in line), '')
    count = re.search(r'\b(\d+)/(\d+)\b', footer)
    assert count is not None, ('no footer count', footer)
    matched, total = map(int, count.groups())
    assert matched == total == len(names), (matched, total, len(names))
    s.send(HOME)
    seen = []
    for i in range(total + 1):
        frame = s.frame(f'selectable-{i:02d}')
        name = selected_name(frame, names)
        if seen and name == seen[-1]:
            break
        seen.append(name)
        if name in backgrounds:
            themed(frame, DARK, backgrounds[name])
        else:
            themed(frame, name)
        s.send(DOWN)
    assert len(seen) == total, ('selectable rows vs footer total', len(seen), total)
    assert seen == names and name == names[-1], ('not one ordered pass then stop', seen, name)


def staged_row(s):
    path = user_themes(s) / 'quiver-light.fl'
    original = (ROOT / 'runtime/themes/quiver-light.fl').read_text()
    path.write_text(original.replace('bg: "#ffffff"', 'bg: "#e9effb"'))
    custom = rgb('e9effb')
    preview(s, background=custom)
    path.write_text('invalid =\n')
    s.send(ENTER)
    applied(s, background=custom)


def completion_row(s):
    s.send(b':theme quiver-li\t')
    rows = s.frame('completed')[1]
    assert has(rows, ':theme quiver-light'), 'theme name did not complete'
    s.send(ENTER)  # Accept the explicitly selected completion menu row.
    s.send(ENTER)  # Now run the command.
    frame = s.frame('set')
    themed(frame, LIGHT)
    assert has(frame[1], 'theme: quiver-light'), 'completed theme was not set'


def history_row(s):
    s.send(b':theme nord\r')
    themed(s.frame('set-dark'), 'nord')
    open_picker(s)
    # From Nord go past quiver-16 and quiver-dark to quiver-light.
    s.send(DOWN * 3)
    s.send(ENTER)
    applied(s)
    s.send(b':ed.theme.toggle\r')
    themed(s.frame('toggle-dark'), 'nord')
    s.send(b':ed.theme.toggle\r')
    themed(s.frame('toggle-light'), LIGHT)


CASES = {
    'theme-picker-open': open_row,
    'theme-picker-move': move_row,
    'theme-picker-escape': escape_row,
    'theme-picker-enter': enter_row,
    'theme-picker-space': space_row,
    'theme-picker-click': click_row,
    'theme-picker-small-width': small_row,
    'theme-picker-small-height': small_row,
    'theme-picker-invalid': invalid_row,
    'theme-picker-truncated': truncated_row,
    'theme-picker-exact-everforest': lambda s: exact_row(s, 'everforest', 'everforest-light'),
    'theme-picker-exact-rose-pine': lambda s: exact_row(s, 'rose-pine', 'rose-pine-dawn'),
    'theme-picker-many-down': many_down_row,
    'theme-picker-many-page-down': many_page_row,
    'theme-picker-selectable-total': selectable_total_row,
    'theme-picker-staged': staged_row,
    'theme-set-completion': completion_row,
    'theme-toggle-history': history_row,
}
LOAD = 'theme-load-'


def run(binary, out, name):
    loading = name.startswith(LOAD)
    theme = name.removeprefix(LOAD) if loading else DARK
    rows = 5 if name == 'theme-picker-small-height' else 24
    cols = 23 if name == 'theme-picker-small-width' else 80
    s = Session(binary, out / name, 'xterm-256color', rows, cols,
                clean=False, args=('--theme', theme), env={'YEW_COLORS': 'truecolor'})
    try:
        deadline = time.monotonic() + 8
        while b'colour witness' not in s.raw and time.monotonic() < deadline:
            s.pump(.1)
            assert b'internal error' not in s.raw, 'editor failed during startup'
        s.pump(.2)  # Drain the rest of the initial frame after the first fixture text.
        if loading:
            themed(s.frame('loaded'), theme)
        else:
            themed(s.frame('startup'), DARK)
            CASES[name](s)
    finally:
        already_failed = sys.exc_info()[0] is not None
        try:
            assert s.quit() == 0, 'editor did not exit cleanly'
        except (AssertionError, OSError, RuntimeError):
            if not already_failed:
                raise
        finally:
            # Keep the wire/cells and editor log, not a full native binary per row.
            (s.cwd / 'bin/yew').unlink()


def main():
    names = list(CASES) + [LOAD + name for name in COLORS]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--binary', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--case', choices=names, action='append')
    args = ap.parse_args()
    binary = args.binary.resolve(strict=True)
    red = 0
    for name in args.case or names:
        try:
            run(binary, args.out.resolve(), name)
        except (AssertionError, OSError, RuntimeError, ValueError) as error:
            print(f'FAIL {name} {error}', flush=True)
            red += 1
        else:
            print(f'PASS {name}', flush=True)
    return int(red != 0)


if __name__ == '__main__':
    sys.exit(main())
