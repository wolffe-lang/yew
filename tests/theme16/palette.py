"""Read a theme file and judge its colours, without the editor.

`parse` reads the theme's Fletch map, `rendered` gives a colour as the
editor's quantizer would show it in truecolor, 256 and 16 colours, and
`judge` holds one theme to the contrast floors. `distances` compares themes
by mean CIEDE2000 over seven roles. `src/edit_theme_bundled_test.lu` is the
other half: the editor's own compiler and its picker.
"""
import itertools
import json
import math
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ciede2000 import delta_e, lab

ROOT = Path(__file__).resolve().parents[2]
VT = json.loads((ROOT / 'tests/theme16/vt-reference.json').read_text())['rgb']
ANSI = [(0,0,0),(128,0,0),(0,128,0),(128,128,0),(0,0,128),(128,0,128),(0,128,128),(192,192,192),(128,128,128),(255,0,0),(0,255,0),(255,255,0),(0,0,255),(255,0,255),(0,255,255),(255,255,255)]
LEVEL = (0,95,135,175,215,255)
TOK = re.compile(r'\s+|\#[^\n]*|"(?:\\.|[^"\\])*"|[A-Za-z_][\w.-]*|-?\d+|[{}:,]')


def parse(text):
    tokens = []
    pos = 0
    while pos < len(text):
        m = TOK.match(text, pos)
        if not m:
            raise ValueError('invalid token at byte %s' % pos)
        t = m.group(); pos = m.end()
        if not t.isspace() and not t.startswith('#'):
            tokens.append(t)
    i = 0
    def val():
        nonlocal i
        if i >= len(tokens): raise ValueError('unexpected end')
        t = tokens[i]; i += 1
        if t == '{':
            out = {}
            while i < len(tokens) and tokens[i] != '}':
                key = val()
                if not isinstance(key, str) or i >= len(tokens) or tokens[i] != ':':
                    raise ValueError('expected map key and colon')
                i += 1
                if key in out: raise ValueError('duplicate key ' + key)
                out[key] = val()
                if i < len(tokens) and tokens[i] == ',': i += 1
                elif i >= len(tokens) or tokens[i] != '}': raise ValueError('expected comma')
            if i >= len(tokens): raise ValueError('unclosed map')
            i += 1
            return out
        if t.startswith('"'): return json.loads(t)
        if re.fullmatch(r'-?\d+', t): return int(t)
        if re.fullmatch(r'[A-Za-z_][\w.-]*', t): return t
        raise ValueError('unexpected ' + t)
    result = val()
    if i != len(tokens): raise ValueError('trailing tokens')
    return result


def distance(a,b): return sum(w*(x-y)**2 for w,x,y in zip((2,4,3),a,b))

def quant16(c): return min(range(16), key=lambda i: distance(c, ANSI[i]))

def quant256(c):
    def cube(v): return 0 if v < 48 else 1 if v < 115 else (v-35)//40
    r,g,b = map(cube,c)
    idx = 16+36*r+6*g+b
    avg = sum(c)//3
    # Wolf integer division truncates toward zero; clamp after division.
    grayidx = max(0,min(23,math.trunc((avg-8+5)/10)))
    gray = 8+10*grayidx
    return 232+grayidx if distance(c,(gray,gray,gray)) < distance(c,(LEVEL[r],LEVEL[g],LEVEL[b])) else idx

def indexed(i):
    if i < 16: return tuple(VT[i])
    if i < 232:
        i -= 16
        return (LEVEL[i//36],LEVEL[(i//6)%6],LEVEL[i%6])
    return (8+10*(i-232),)*3

def color(value, palette, seen=()):
    if isinstance(value, dict) and set(value) == {'idx'} and type(value['idx']) is int and 0 <= value['idx'] <= 255:
        return ('idx',value['idx'])
    if isinstance(value,str) and value.startswith('@'):
        key = value[1:]
        if key in seen or key not in palette: raise ValueError('invalid palette reference '+value)
        return color(palette[key], palette, seen+(key,))
    if isinstance(value,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',value):
        return ('rgb',tuple(int(value[n:n+2],16) for n in (1,3,5)))
    raise ValueError('expected explicit RGB/index color: %r' % (value,))

def rendered(v,pal,tier,override=None):
    kind,c = color(v,pal)
    if tier and override is not None: return indexed(override)
    if kind == 'idx':
        if tier == 2 and c >= 16: return indexed(quant16(indexed(c)))
        return indexed(c)
    if tier == 0: return c
    return indexed(quant256(c) if tier == 1 else quant16(c))

def contrast(a,b):
    def lum(rgb):
        def channel(c):
            s=c/255
            return s/12.92 if s <= .04045 else ((s+.055)/1.055)**2.4
        return sum(w*channel(c) for w,c in zip((.2126,.7152,.0722),rgb))
    x,y=sorted((lum(a),lum(b)))
    return (y+.05)/(x+.05)

def judge(name, required_ui, required_attrs, assets, blob, exceptions=None):
    path=ROOT/'runtime/themes'/f'{name}.fl'
    errors=[]
    if not path.exists(): return [f'MISSING {name}']
    def check(ok, label):
        if not ok: errors.append(f'FAIL {name} {label}')
    try:
        doc=parse(path.read_text())
        check(doc.get('theme') == 1 and doc.get('name') == name and doc.get('kind') in ('dark','light'), 'metadata')
        pal,ui,attrs=doc['palette'],doc['ui'],doc['attrs']
        check(set(ui) >= required_ui, 'missing-ui:' + ','.join(sorted(required_ui-set(ui))))
        check(set(attrs) >= required_attrs, 'missing-attrs:' + ','.join(sorted(required_attrs-set(attrs))))
        check(f'themes/{name}.fl' in assets, 'asset-receipt')
        check(f'"themes/{name}.fl" => (true,' in blob and f'push("themes/{name}.fl")' in blob, 'embedded-inventory')
        for tier,label in enumerate(('truecolor','256','16')):
            bg=rendered(ui['bg'],pal,tier)
            fg=rendered(ui['fg'],pal,tier)
            def style_fg(style):
                return rendered(style['fg'],pal,tier,style.get('c256' if tier==1 else 'c16') if tier else None)
            text=style_fg(attrs['text']); comment=style_fg(attrs['comment']); gutter=style_fg(ui['gutter'])
            sel=rendered(ui['sel']['bg'],pal,tier)
            cursorbg=rendered(ui['cursor']['bg'],pal,tier)
            cursorfg=style_fg(ui['cursor'])
            for pair,a,b,floor in [('ui-fg/bg',fg,bg,4.5),('text/bg',text,bg,4.5),('comment/bg',comment,bg,3),('gutter/bg',gutter,bg,3),('selection/bg',sel,bg,1.2),('selection/text',sel,text,1.2),('cursor/bg',cursorbg,bg,1.2),('cursor/text',cursorbg,text,1.2),('cursor-fg/bg',cursorfg,cursorbg,1.2)]:
                ratio=contrast(a,b)
                exception = (exceptions or {}).get((name, pair, label))
                if exception is not None:
                    floor, reason = exception
                    assert reason and floor > 0
                check(ratio >= floor, f'{label} {pair}={ratio:.3f} < {floor}')
        for role,style in attrs.items():
            check(isinstance(style,dict) and type(style.get('c16')) is int and 0 <= style['c16'] <= 15, f'c16-attr:{role}')
    except (KeyError,TypeError,ValueError) as exc:
        errors.append(f'FAIL {name} invalid-theme: {exc}')
    return errors


ROLES = ('bg', 'fg', 'keyword', 'string', 'function', 'comment', 'type')

def role_colors(name):
    doc = parse((ROOT/'runtime/themes'/f'{name}.fl').read_text())
    values = [doc['ui']['bg'], doc['ui']['fg']] + [doc['attrs'][role]['fg'] for role in ROLES[2:]]
    return [lab(rendered(value, doc['palette'], 0)) for value in values]

def distances(names):
    """Every pair, nearest first: (mean CIEDE2000, name, name)."""
    data = {name: role_colors(name) for name in names}
    return sorted((sum(delta_e(a, b) for a, b in zip(data[x], data[y]))/len(ROLES), x, y)
                  for x, y in itertools.combinations(sorted(names), 2))

def inventory():
    """The UI roles and attrs every theme must set, and the embedded files."""
    baseline = parse((ROOT/'runtime/themes/quiver-dark.fl').read_text())
    receipt = json.loads((ROOT/'tests/theme16/runtime-assets.json').read_text())
    return (set(baseline['ui']), set(baseline['attrs']),
            set(receipt['added_themes']) | set(receipt['unchanged']),
            (ROOT/'src/edit/runtime_blob.lu').read_text())

def self_test():
    # Shared vectors from src/term_render_test.lu guard the exact port.
    vectors = [((0,0,0),16),((255,255,255),231),((47,47,47),236),((48,48,48),236),((114,114,114),243),((115,115,115),243),((255,0,0),196),((0,255,0),46),((0,0,255),21),((12,34,56),235),((50,100,150),60),((123,45,67),239)]
    assert all(quant256(rgb) == expected for rgb, expected in vectors)
    assert all(quant16(rgb) == i for i, rgb in enumerate(ANSI))
    assert quant16((0,0,64)) == 0
