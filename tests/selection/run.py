#!/usr/bin/env python3
"""Executable selection contracts; intentionally red until the redesign lands.

These rows are held outside the default unit suite. Exit 0 means every selected
contract passed, 1 a behavior mismatch, 2 an infrastructure/control failure.
There is no xfail conversion. --self-test judges the observer, not the editor.
Use the repository runtime and a binary built from its unchanged source tree.
"""
import argparse
import errno
import fcntl
import json
import os
from pathlib import Path
import pty
import re
import select
import signal
import struct
import subprocess
import sys
import termios
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from terminal import VT, sgr_events

SEED = 'alpha beta gamma\nsecond line\nthird line\n'
ENUM_SEED = (HERE/'enum-reference.lu').read_text()
MENU_CASES = ('ctrl-shift-click-menu', 'right-click-menu', 'ctrl-click-tab-menu')
NO_SERVER_CASES = ('ctrl-click-definition-no-server', 'keyboard-definition-no-server')
ACK_FRAME_CASES = ('cut-internal-paste', 'right-click-menu')
DEFINITION_CASES = (
    'ctrl-click-definition', 'ctrl-click-definition-outside', 'ctrl-click-definition-dirty',
    'ctrl-click-definition-no-result', 'ctrl-click-definition-empty-row',
    'ctrl-click-definition-no-server',
)
ESC = b'\x1b'
SHIFT_RIGHT = b'\x1b[1;2C'
CA_UP, CA_DOWN = b'\x1b[1;7A', b'\x1b[1;7B'
CASES = [
    'escape-origin-I', 'escape-origin-W', 'escape-origin-B',
    'selection-visible-256', 'selection-visible-truecolor', 'selection-visible-16',
    'empty-selection-marker', 'empty-selection-active-pane',
    'copy-retains-selection', 'copy-internal-paste', 'cut-internal-paste',
    'cut-origin-I', 'replace-typing-origin-I', 'h-selects-current-line',
    'alt-click-add-cursor', 'ctrl-alt-down-I', 'ctrl-alt-up-I',
    'ctrl-alt-repeat-frontier', 'keyboard-definition-control',
    *DEFINITION_CASES, *MENU_CASES, 'keyboard-definition-no-server',
    'references-enum-keyboard', 'references-enum-menu', 'mouse-gesture-help', 'ctrl-shift-duplicate-menu',
    'selection-sgr-ghostty', 'selection-sgr-ghostty-ssh', 'selection-sgr-256',
    'selection-sgr-console', 'selection-sgr-nocolor',
]

# The terminal each SGR row runs under, as the terminal itself sets it: no
# YEW_COLORS, so the tier is the editor's own detection. Ghostty over ssh
# keeps TERM but loses COLORTERM; the PAX console is TERM=linux.
SGR_TERMS = {
    'selection-sgr-ghostty': {'TERM': 'xterm-ghostty', 'COLORTERM': 'truecolor'},
    'selection-sgr-ghostty-ssh': {'TERM': 'xterm-ghostty'},
    'selection-sgr-256': {'TERM': 'xterm-256color'},
    'selection-sgr-console': {'TERM': 'linux', 'PAX': '1'},
    'selection-sgr-nocolor': {'TERM': 'xterm-256color', 'NO_COLOR': '1'},
}
# A selected cell stands apart from its unselected neighbour by reverse video,
# or by a background at least this contrast ratio (WCAG relative luminance).
SGR_FLOOR = 2.0
# The canonical sixteen the editor quantizes to (src/term/render.lu ansi_rgb).
ANSI16 = [(0,0,0),(128,0,0),(0,128,0),(128,128,0),(0,0,128),(128,0,128),(0,128,128),(192,192,192),
          (128,128,128),(255,0,0),(0,255,0),(255,255,0),(0,0,255),(255,0,255),(0,255,255),(255,255,255)]
CUBE = [0,95,135,175,215,255]


def color_rgb(color):
    """A VT colour as RGB; None for the terminal's own default."""
    if color[0] == 'rgb':
        return tuple(color[1:4])
    if color[0] == 'index':
        n = color[1]
        if n < 16:
            return ANSI16[n]
        if n < 232:
            n -= 16
            return (CUBE[n//36], CUBE[n//6%6], CUBE[n%6])
        return (8+10*(n-232),)*3
    return None


def luminance(rgb):
    def linear(c):
        s = c/255
        return s/12.92 if s <= .04045 else ((s+.055)/1.055)**2.4
    r, g, b = (linear(c) for c in rgb)
    return .2126*r+.7152*g+.0722*b


def contrast(a, b):
    """The contrast ratio of two VT colours; 1.0 when either is the default."""
    a, b = color_rgb(a), color_rgb(b)
    if a is None or b is None:
        return 1.0
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi+.05)/(lo+.05)


def stands_apart(cell, neighbour):
    """Whether a selected cell's style is visible beside an unselected one."""
    style = cell[1]
    return 7 in style[2] or contrast(style[1], neighbour[1][1]) >= SGR_FLOOR

class Infra(Exception):
    pass

class Session:
    def __init__(self, binary, runtime, root, colors='256', terminal=None, case=''):
        self.root = root
        self.ack_frames = case in ACK_FRAME_CASES
        root.mkdir(parents=True, exist_ok=False)
        self.has_server = (case in (*DEFINITION_CASES, *MENU_CASES, 'keyboard-definition-control')
                           or case.startswith('references-enum-')) and case not in NO_SERVER_CASES
        self.enum = case.startswith('references-enum-')
        self.workspace = root/'project' if self.has_server else root
        if self.has_server:
            self.workspace.mkdir()
        for name in ('home', 'bin', 'tmp'):
            (root/name).mkdir()
        self.file = self.workspace/('source.lu' if self.has_server or case.endswith('-no-server') else 'source.txt')
        self.file.write_text(ENUM_SEED if self.enum else SEED)
        path = str(root/'bin')
        if case not in NO_SERVER_CASES:
            path += ':/usr/bin:/bin'
        env = {'PATH': path, 'HOME': str(root/'home'),
               'XDG_CONFIG_HOME': str(root/'home'/'config'),
               'XDG_STATE_HOME': str(root/'home'/'state'),
               'XDG_CACHE_HOME': str(root/'home'/'cache'), 'TMPDIR': str(root/'tmp'),
               'SHELL': '/bin/sh', 'YEW_LOG': str(root/'yew.log'),
               'TERM': 'xterm-256color', 'LANG': 'C.UTF-8',
               'YEW_COLORS': colors, 'YEW_RUNTIME_DIR': str(runtime),
               'YEW_CLIPBOARD': 'none', 'YEW_OSC52': 'off'}
        if terminal is not None:
            del env['YEW_COLORS']
            env.update(terminal)
        if self.has_server:
            target = self.workspace/'target.txt'
            if case == 'ctrl-click-definition-outside':
                (root/'lib').mkdir()
                target = root/'lib'/'target.txt'
            target.write_text('DEFINITION_TARGET\n')
            self.target = target
            wrapper = root/'bin'/'wolf'
            wrapper.write_text('#!'+sys.executable+' -I\n'+(HERE/'fake-lsp.py').read_text())
            wrapper.chmod(0o755)
            env['SELECTION_LSP_LOG'] = str(root/'lsp.jsonl')
            env['SELECTION_LSP_REPLIES'] = str(root/'lsp-replies.jsonl')
            env['SELECTION_LSP_TARGET'] = target.as_uri()
            if case == 'ctrl-click-definition-no-result':
                env['SELECTION_LSP_EMPTY'] = '1'
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack('HHHH',24,80,0,0))
            os.chdir(self.workspace)
            os.execve(str(binary), [str(binary), '--no-workspace-config', str(self.file)], env)
        (root/'pid').write_text(str(self.pid)+'\n')
        self.vt, self.raw, self.counter = VT(), bytearray(), 0
        self.eof = False
        self.rss_peak = 0
        self.last_rss = 0
        self.status = None
        try:
            self.take('startup', seconds=2)
            marker = 'enum Choice' if self.enum else 'alpha beta gamma'
            if not self.frame_ready('await-startup', lambda: self.mode('L') and marker in self.screen()):
                raise Infra('startup/fixture control missing')
            hits = [(y,r.index(marker)) for y,r in enumerate(self.vt.rows()) if marker in r]
            if len(hits) != 1:
                raise Infra('startup/fixture control missing')
            self.y, self.x = hits[0]
        except (Infra, OSError, ValueError, IndexError) as error:
            try:
                self.close()
            except (Infra, OSError, ValueError, IndexError) as cleanup:
                raise Infra(f'{error}; cleanup: {cleanup}') from error
            raise

    def mode(self, mode):
        return self.vt.rows()[23].startswith(' '+mode+('·' if mode=='H' else ' '))

    def body(self, row=0):
        return self.vt.rows()[self.y+row][self.x:].rstrip()

    def rss(self):
        now = time.monotonic()
        if now-self.last_rss < .1:
            return
        self.last_rss = now
        if sys.platform.startswith('linux'):
            try:
                value = int(Path('/proc',str(self.pid),'statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')//1024
            except (OSError, IndexError):
                return
        else:
            q = subprocess.run(['/bin/ps','-o','rss=','-p',str(self.pid)],capture_output=True,text=True,check=False)
            if not q.stdout.strip():
                return
            value = int(q.stdout.strip())
        self.rss_peak = max(self.rss_peak,value)
        if value > 2*1024*1024:
            # Only this recorded child; never a process group or a process scan.
            os.kill(self.pid, signal.SIGKILL)
            raise Infra('own child exceeded 2 GiB RSS')

    def take(self, label, data=None, seconds=.3):
        if data is not None:
            if self.eof:
                raise Infra('child ended before '+label)
            os.write(self.fd,data)
        until = time.monotonic()+seconds
        part = bytearray()
        while time.monotonic()<until:
            self.rss()
            ready,_,_ = select.select([self.fd],[],[],min(.05,max(0,until-time.monotonic())))
            if ready:
                try:
                    b=os.read(self.fd,65536)
                except OSError as error:
                    if error.errno != errno.EIO:  # Linux PTY master EOF.
                        raise
                    self.eof=True
                    break
                if not b:
                    self.eof=True
                    break
                part.extend(b)
        self.raw.extend(part)
        (self.root/f'{self.counter:02d}-{label}.bin').write_bytes(part)
        self.counter+=1
        try:
            self.vt.feed(bytes(part))
        except (ValueError,IndexError) as error:
            raise Infra('unsupported/truncated VT output: '+str(error)) from error
        return bytes(part)

    def click_cell(self, cb, x, y):
        self.take('click',f'\x1b[<{cb};{x + 1};{y + 1}M\x1b[<{cb};{x + 1};{y + 1}m'.encode(),.5)

    def click(self, cb, line=0, col=0):
        self.click_cell(cb, self.x + col, self.y + line)

    def screen(self):
        return '\n'.join(self.vt.rows())

    def await_condition(self, label, predicate, seconds=4):
        end = time.monotonic() + seconds
        while not predicate() and not self.eof and time.monotonic() < end:
            self.take(label, seconds=.15)
        return predicate()

    def frame_ready(self, label, predicate):
        # These two interactive rows send a second gesture only after the
        # first has painted. Expiration still fails the original predicate.
        return self.await_condition(label, predicate, seconds=2) if self.ack_frames else predicate()

    def document_menu(self):
        return all(item in self.screen() for item in ('Cut', 'Copy', 'Paste'))

    def request(self, method):
        return [r for r in self.lsp_requests() if r.get('method') == method]

    def lsp_ready(self):
        if not self.await_condition('await-lsp', lambda: self.request('textDocument/didOpen')):
            raise Infra('fake LSP did not receive didOpen')

    def reply(self, request):
        replies = self.lsp_messages('lsp-replies.jsonl')
        return next((r for r in replies if r['id'] == request['id']), None)

    def selected(self):
        self.take('insert',b'i')
        if not self.frame_ready('await-insert', lambda: self.mode('I')):
            raise Infra('insert mode control missing')
        self.take('select',SHIFT_RIGHT*5)
        if not self.frame_ready('await-selection', lambda: self.mode('H') and '1:6' in self.vt.rows()[23]):
            raise Infra('selection state control missing')

    def normalize_insert(self):
        self.take('escape-one',ESC,.35)
        if not self.ack_frames:
            self.take('escape-two',ESC,.35)
        if not self.frame_ready('await-line-mode', lambda: self.mode('L')):
            raise Infra('cannot normalize to line mode')
        self.take('insert-again',b'i')
        if self.ack_frames and not self.frame_ready('await-reenter-insert', lambda: self.mode('I')):
            raise Infra('could not reenter Insert')

    def lsp_messages(self, name):
        path = self.root/name
        if not path.exists():
            return []
        # Ignore only an in-progress final line from the paired subprocess.
        return [json.loads(line) for line in path.read_bytes().splitlines(keepends=True)
                if line.endswith(b'\n')]

    def lsp_requests(self):
        return self.lsp_messages('lsp.jsonl')

    def quit_from_frame(self):
        self.take('quit-leave-overlay', ESC, .12)
        if not self.frame_ready('await-quit-line', lambda: self.mode('L') and not self.document_menu()):
            raise Infra('quit did not reach Line mode without the menu')
        self.take('quit-prompt', b':', .12)
        if not self.frame_ready('await-quit-prompt', lambda: self.vt.rows()[23].startswith(':')):
            raise Infra('quit command prompt did not paint')
        self.take('quit-accept', b'q!\r', .12)

    def close(self):
        if self.status is not None:
            return
        # Keep the master open until the editor exits; closing it first can
        # send SIGHUP to a still-live child. Retain the raw status and wire.
        failure = None
        try:
            if self.ack_frames and not self.eof:
                self.quit_from_frame()
            else:
                for _ in range(3):
                    if self.eof:
                        break
                    self.take('quit-escape',ESC,.2)
                if not self.eof:
                    self.take('quit',b':q!\r',.7)
        except (Infra, OSError) as error:
            failure = error
        end = time.monotonic() + 5
        try:
            while True:
                pid, status, usage = os.wait4(self.pid, os.WNOHANG)
                if pid:
                    break
                if time.monotonic() >= end:
                    os.kill(self.pid, signal.SIGKILL)
                    _, status, usage = os.wait4(self.pid, 0)
                    if failure is None:
                        failure = Infra('editor did not quit before the reap deadline')
                    break
                if self.eof or failure is not None:
                    time.sleep(.02)
                else:
                    try:
                        self.take('quit-drain', seconds=.1)
                    except (Infra, OSError) as error:
                        failure = error
        finally:
            os.close(self.fd)
        self.status=status
        (self.root/'full.bin').write_bytes(self.raw)
        (self.root/'metrics.json').write_text(json.dumps({'pid':self.pid,'status':status,
            'exit_code':os.waitstatus_to_exitcode(status), 'rss_peak_kib':self.rss_peak,
            'cpu_seconds':usage.ru_utime+usage.ru_stime},indent=2))
        if failure is not None:
            raise failure
        if status:
            raise Infra(f'child exit {os.waitstatus_to_exitcode(status)} (wait status {status})')


def require(condition, detail):
    if not condition:
        raise AssertionError(detail)


def navigation_contract(name, s):
    method = 'textDocument/definition'
    menu_visible = s.document_menu
    if s.has_server:
        s.lsp_ready()
    if name in MENU_CASES:
        if name == 'ctrl-click-tab-menu':
            x = s.vt.rows()[0].find(s.file.name)
            if x < 0:
                raise Infra('source tab missing from the strip')
            s.click_cell(16, x, 0)
            require('New Tab' in s.screen(), 'Ctrl-click did not open the tab menu')
        else:
            s.click(20 if name == 'ctrl-shift-click-menu' else 2, line=1, col=2)
            require(s.frame_ready('await-document-menu', menu_visible), 'document context menu missing')
        require(not s.request(method), 'context gesture sent a definition request')
        return
    if name.startswith('references-enum-'):
        reference_contract(name, s)
        return
    if name == 'ctrl-click-definition-empty-row':
        before = (s.vt.y, s.vt.x)
        s.click(16, line=6, col=2)
        require(not menu_visible() and not s.request(method), 'empty row opened a menu or queried the old caret')
        require((s.vt.y, s.vt.x) == before, 'empty row moved the caret')
        return
    if name in NO_SERVER_CASES:
        startup_error = 'wolf: No such file or directory'
        if startup_error not in s.screen():
            raise Infra('missing executable startup control absent')
        # Both gestures start with the same sticky startup error on screen.
        # A new command must be able to show its own refusal.
        if name == 'ctrl-click-definition-no-server':
            s.click(16, line=1, col=2)
        else:
            s.click(0, line=1, col=2)
            s.take('definition-key', b'gd')
        require(not menu_visible(), 'definition with no server opened a menu')
        require('no ready LSP server' in s.screen(), 'definition did not report the missing server')
        require(s.body() == 'alpha beta gamma', 'definition with no server changed documents')
        return
    if name == 'ctrl-click-definition-dirty':
        s.take('dirty-source', b'iomega ')
        if s.body() != 'omega alpha beta gamma' or s.file.read_text() != SEED:
            raise Infra('unsaved buffer control missing')
    if name == 'keyboard-definition-control':
        s.take('definition-key', b'gd')
        position = {'line': 0, 'character': 0}
    else:
        s.click(16, line=1, col=2)
        position = {'line': 1, 'character': 2}
        require(not menu_visible(), 'definition gesture opened the context menu')
    require(s.await_condition('await-definition', lambda: s.request(method)), 'definition request missing')
    requests = s.request(method)
    require(len(requests) == 1, 'one click must send exactly one definition request')
    request = requests[0]
    require(request['params'] == {'textDocument': {'uri': s.file.as_uri()}, 'position': position},
            'definition used the wrong buffer or caret')
    if name == 'ctrl-click-definition-no-result':
        require(s.await_condition('await-no-definition', lambda: 'no definition found' in s.screen()),
                'empty result was not reported')
        require(s.reply(request)['result'] == [] and s.body() == 'alpha beta gamma',
                'empty result changed documents')
        return
    require(s.await_condition('await-jump', lambda: 'DEFINITION_TARGET' in s.screen()),
            'definition did not open the server target')
    require(s.reply(request)['result'][0]['uri'] == s.target.as_uri(), 'definition fixture sent the wrong target')
    if name == 'ctrl-click-definition-outside':
        require(not s.target.is_relative_to(s.workspace), 'target was not outside the workspace')
    if name == 'ctrl-click-definition-dirty':
        changes = s.lsp_requests()
        updates = [r for r in changes[:changes.index(request)] if r.get('method') == 'textDocument/didChange']
        require(updates and updates[-1]['params']['contentChanges'] == [{'text': 'omega '+SEED}],
                'definition ran before the dirty bytes reached the server')
        require(s.file.read_text() == SEED, 'definition saved the dirty file')


def reference_contract(name, s):
    method = 'textDocument/references'
    col = ENUM_SEED.splitlines()[0].index('First')
    if name == 'references-enum-menu':
        s.click(2, col=col)
        rows = [(r.index('Find References...'), y) for y, r in enumerate(s.vt.rows())
                if 'Find References...' in r]
        if len(rows) != 1:
            raise Infra('references menu control missing')
        s.click_cell(0, *rows[0])
    else:
        s.take('move-to-variant', b'i' + b'\x1b[C'*col)
        s.take('leave-insert', ESC)
        s.take('references-key', b'gr')
    require(s.await_condition('await-reference-request', lambda: s.request(method)), 'references request missing')
    requests = s.request(method)
    expect = {'textDocument': {'uri': s.file.as_uri()}, 'position': {'line': 0, 'character': col},
              'context': {'includeDeclaration': True}}
    require(len(requests) == 1 and requests[0]['params'] == expect, 'references sent the wrong document or position')
    reply = s.reply(requests[0])
    if reply is None or len(reply['result']) != 1:
        raise Infra('fake server did not record its positive answer')
    require(s.await_condition('await-reference-picker', lambda: 'source.lu:4:12' in s.screen()),
            'positive server answer did not reach the references picker')


def contract(name,s):
    if name.startswith('escape-origin-'):
        origin=name.rsplit('-',1)[1]
        s.take('origin',{'I':b'i','W':b'w','B':b'b'}[origin])
        if not s.mode(origin):raise Infra('origin control missing')
        s.take('highlight',b'\x1bh' if origin=='I' else b'h')
        if not s.mode('H'):raise Infra('highlight control missing')
        s.take('escape',ESC,.4)
        require(s.mode(origin),'Escape did not restore '+origin)
    elif name=='empty-selection-active-pane':
        s.take('split',b'\x17v',.5)
        positions=[]
        for y,line in enumerate(s.vt.rows()):
            start=0
            while True:
                x=line.find('alpha beta gamma',start)
                if x<0:break
                positions.append((y,x));start=x+1
        if len(positions)!=2:raise Infra('two-pane fixture control missing')
        s.take('insert',b'i')
        if not s.mode('I'):raise Infra('insert control missing')
        before={at:s.vt.cells[at] for at in positions}
        s.take('empty-highlight',b'\x1bh')
        s.take('full-redraw',b':ed.redraw\r',.5)
        if not s.mode('H'):raise Infra('highlight control missing')
        active=(s.vt.y,s.vt.x)
        if active not in positions:raise Infra('active caret not at a pane start')
        require(before[active]!=s.vt.cells[active],'active empty boundary is unmarked')
        require(all(before[at]==s.vt.cells[at] for at in positions if at!=active),
                'inactive pane received an armed empty-selection marker')
    elif name=='empty-selection-marker':
        s.take('buffer-end',b'G')
        s.take('insert-at-end',b'i')
        if not s.mode('I') or '4:1' not in s.vt.rows()[23]:
            raise Infra('EOF insertion control missing')
        at=(s.vt.y,s.vt.x)
        before=s.vt.cells[at]
        s.take('empty-highlight',b'\x1bh')
        if not s.mode('H'):raise Infra('empty highlight mode control missing')
        after=s.vt.cells[at]
        s.take('empty-cut',b'\x18')
        if any(s.body(i)!=line for i,line in enumerate(SEED.splitlines())):
            raise Infra('empty selection incorrectly cut text')
        require(before!=after,'armed empty selection has no visible boundary marker')
    elif name.startswith('selection-visible-'):
        before=[s.vt.cells[s.y,s.x+i] for i in range(6)]
        s.selected()
        after=[s.vt.cells[s.y,s.x+i] for i in range(6)]
        changed=sum(a!=b for a,b in zip(before[:5],after[:5]))
        require(changed==5,f'{changed}/5 selected cells visibly changed')
        require(before[5]==after[5],'unselected neighbor changed')
    elif name.startswith('selection-sgr-'):
        before=[s.vt.cells[s.y,s.x+i] for i in range(6)]
        mark=len(s.raw)
        s.selected()
        after=[s.vt.cells[s.y,s.x+i] for i in range(6)]
        sent=sorted(set(m.group().decode() for m in re.finditer(rb'\x1b\[[0-9;:]*m',bytes(s.raw[mark:]))))
        if before[5]!=after[5]:raise Infra('unselected neighbour control changed')
        apart=sum(stands_apart(c,after[5]) for c in after[:5])
        ratio=contrast(after[0][1][1],after[5][1][1])
        require(apart==5,f'{apart}/5 selected cells stand apart: selected {after[0][1]} beside '
                f'{after[5][1]}, contrast {ratio:.2f}:1 under {SGR_FLOOR}:1, no reverse; '
                f'SGRs sent {sent!r}')
    elif name in ('copy-internal-paste','cut-internal-paste','copy-retains-selection','cut-origin-I','replace-typing-origin-I'):
        s.selected()
        if name=='replace-typing-origin-I':
            s.take('replacement',b'Q')
            require(s.body()=='Q beta gamma' and s.mode('I'),'typing did not replace selection in I')
        else:
            cut=name.startswith('cut-')
            s.take('cut' if cut else 'copy',b'\x18' if cut else b'\x03')
            if cut and not s.frame_ready('await-cut', lambda: s.body() == ' beta gamma'):
                raise Infra('cut extent control missing')
            if name=='copy-retains-selection':
                require(s.mode('H') and s.body()==SEED.splitlines()[0],'copy lost selection or changed text')
            elif name=='cut-origin-I':
                require(s.mode('I'),'cut did not restore I')
            else:
                s.normalize_insert()
                if not cut:s.take('end-of-line',b'\x05')
                s.take('internal-paste',b'\x16')
                expected=SEED.splitlines()[0] if cut else SEED.splitlines()[0]+'alpha'
                require(s.frame_ready('await-internal-paste', lambda: s.body() == expected),
                        'Ctrl-V did not paste internal register without backend')
    elif name=='h-selects-current-line':
        s.take('highlight',b'h')
        if not s.mode('H'):raise Infra('H control missing')
        s.take('delete-current-selection',b'd')
        require(s.body()=='second line','explicit h did not select current line')
    elif name in ('alt-click-add-cursor','ctrl-alt-down-I','ctrl-alt-up-I','ctrl-alt-repeat-frontier'):
        s.take('insert',b'i')
        if name=='alt-click-add-cursor':s.click(8,line=1)
        elif name=='ctrl-alt-up-I':
            s.take('down',b'\x1b[B');s.take('add-above',CA_UP)
        elif name=='ctrl-alt-down-I':s.take('add-below',CA_DOWN)
        else:
            s.take('H',b'\x1bh');s.take('add-below-one',CA_DOWN);s.take('add-below-two',CA_DOWN);s.take('change',b'c')
        s.take('type-at-cursors',b'Z')
        require(s.body()=='Zalpha beta gamma' and s.body(1)=='Zsecond line','edit did not reach both independent carets')
        if name=='ctrl-alt-repeat-frontier':require(s.body(2)=='Zthird line','repeated add did not grow to third line')
    elif name=='mouse-gesture-help':
        s.take('open-keys-help', b'\x1b?')
        if not s.await_condition('await-keys-picker', lambda: 'enter show the row' in s.screen()):
            raise Infra('keys picker control missing')
        s.take('filter-mouse-gesture', b'Ctrl+Shift+left-click')
        require(s.await_condition('await-mouse-help', lambda: 'Open the context menu' in s.screen()),
                'mouse context gesture missing from key help')
        s.take('accept-mouse-help', b'\r')
        require('Open the context menu' in s.screen(), 'accept did not show the gesture')
    elif name=='ctrl-shift-duplicate-menu':
        s.selected()
        x,y=s.x+1,s.y+1
        press=f'\x1b[<20;{x};{y}M'.encode()
        release=f'\x1b[<20;{x};{y}m'.encode()
        s.take('first-press',press)
        if not all(k in '\n'.join(s.vt.rows()) for k in ('Cut','Copy','Paste')):
            raise Infra('first context press control missing')
        s.take('duplicate-press',press)
        still_open=all(k in '\n'.join(s.vt.rows()) for k in ('Cut','Copy','Paste'))
        s.take('release',release)
        require(still_open and all(k in '\n'.join(s.vt.rows()) for k in ('Cut','Copy','Paste')),
                'identical repeated press toggled or invoked the menu')
    else:
        navigation_contract(name, s)


def self_test():
    checks=[]
    v=VT();v.feed(b'\x1b[2;7H\x1b[37;40malpha \x1b[2;7H\x1b[7malpha\x1b[27m ')
    checks.append(('observer-reverse-cells', all(v.cells[1,x][1][2]==(7,) for x in range(6,11)) and v.cells[1,11][1][2]==()))
    e=sgr_events(b'\x1b[<20;7;2M\x1b[<20;7;2m')
    checks.append(('wire-ctrl-shift-retained', len(e)==2 and all(x['mods']==20 and x['button']==0 for x in e) and e[-1]['release']))
    checks.append(('wire-right-not-control', sgr_events(b'\x1b[<2;7;2M')[0]['button']==2 and sgr_events(b'\x1b[<16;7;2M')[0]['mods']==16))
    dark,sel,rev=('rgb',18,20,26),('rgb',44,49,58),('rgb',52,80,122)
    checks.append(('contrast-adjacent-dark-shades', abs(contrast(sel,dark)-1.41)<.01 and not stands_apart(('a',(('default',),sel,())),('b',(('default',),dark,())))))
    checks.append(('contrast-visible-selection', stands_apart(('a',(('default',),rev,())),('b',(('default',),dark,())))))
    checks.append(('contrast-reverse-stands-apart', stands_apart(('a',(('index',7),('index',0),(7,))),('b',(('index',7),('index',0),())))))
    checks.append(('contrast-indexed-ramp', abs(contrast(('index',236),('index',233))-1.42)<.01))
    checks.append(('contrast-default-is-unknown', contrast(('default',),dark)==1.0))
    for name,ok in checks:print(('PASS ' if ok else 'FAIL ')+name)
    return 0 if all(ok for _,ok in checks) else 1


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--self-test',action='store_true')
    p.add_argument('--binary',type=Path)
    p.add_argument('--runtime',type=Path)
    p.add_argument('--output',type=Path)
    p.add_argument('--case',choices=CASES,action='append')
    a=p.parse_args()
    if a.self_test:return self_test()
    if not all((a.binary,a.runtime,a.output)):p.error('--binary, --runtime and --output required')
    a.binary,a.runtime,a.output=a.binary.resolve(),a.runtime.resolve(),a.output.resolve()
    a.output.mkdir(parents=True,exist_ok=True)
    outcomes=[]
    for name in a.case or CASES:
        s=None;kind='PASS';detail='contract holds'
        try:
            colors=name.rsplit('-',1)[1] if name.startswith('selection-visible-') else '256'
            s=Session(a.binary,a.runtime,a.output/name,colors,SGR_TERMS.get(name),name)
            contract(name,s)
        except AssertionError as error:kind,detail='FAIL',str(error)
        except (Infra,OSError,ValueError,IndexError) as error:kind,detail='ERROR',str(error)
        finally:
            if s is not None:
                try:s.close()
                except (Infra,OSError,ValueError,IndexError) as error:
                    detail = f'{detail}; cleanup: {error}' if kind != 'PASS' else str(error)
                    kind = 'ERROR'
        print(f'{kind} {name} {detail}',flush=True)
        outcomes.append({'name':name,'verdict':kind,'detail':detail})
    (a.output/'outcomes.json').write_text(json.dumps(outcomes,indent=2))
    if any(x['verdict']=='ERROR' for x in outcomes):return 2
    return 1 if any(x['verdict']=='FAIL' for x in outcomes) else 0

if __name__=='__main__':
    sys.exit(main())
