# MicroPython для лёгких программ: REPL-оболочка и запуск скриптов из /scripts.
import os
import gc
import hw
import vkb
from ui import Console, menu, pad, mpver

SCRIPTS = '/scripts'


class Abort(BaseException):
    """Прерывание программы (долгое A)."""


class Dev:
    """Объект `dev` для программ: экран, звук, ввод."""
    W = 240
    H = 135
    BLACK = hw.BLACK
    WHITE = hw.WHITE
    RED = hw.RED
    GREEN = hw.GREEN
    BLUE = hw.BLUE
    YELLOW = hw.YELLOW
    CYAN = hw.CYAN
    ORANGE = hw.ORANGE
    GRAY = hw.GRAY

    def __init__(self, app, con):
        self._app = app
        self._con = con

    def clear(self, c=hw.BLACK):
        self._app.d.fill(c)

    def rect(self, x, y, w, h, c=hw.WHITE):
        self._app.d.rect(x, y, w, h, c)

    def frame(self, x, y, w, h, c=hw.WHITE):
        self._app.d.frame(x, y, w, h, c)

    def pixel(self, x, y, c=hw.WHITE):
        self._app.d.rect(x, y, 1, 1, c)

    def text(self, x, y, s, fg=hw.WHITE, bg=hw.BLACK, scale=1):
        self._app.d.text(x, y, str(s), fg, bg, scale)

    def line(self, x0, y0, x1, y1, c=hw.WHITE):
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        d = self._app.d
        while True:
            d.rect(x0, y0, 1, 1, c)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def beep(self, freq=2000, ms=50):
        hw.beep(freq, ms)

    def battery(self):
        return hw.battery()

    def poll(self):
        """Опросить ввод. Возвращает событие или None. Долгое A - прервать."""
        self._con.render()        # дорисовать отложенный вывод
        ev = self._app.inp.poll()
        if ev == ('b', 'a') or ev == ('k', 'C-c'):
            raise Abort()
        return ev

    def wait(self):
        while True:
            ev = self.poll()
            if ev is not None:
                return ev
            _sleep(8)

    def sleep(self, ms):
        import time
        t0 = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), t0) < ms:
            self.poll()
            time.sleep_ms(5)

    def ticks(self):
        import time
        return time.ticks_ms()


def _sleep(ms):
    import time
    time.sleep_ms(ms)


def _ls():
    try:
        return sorted([f for f in os.listdir(SCRIPTS) if f.endswith('.py')])
    except OSError:
        return []


def _path(name):
    if not name.endswith('.py'):
        name += '.py'
    return SCRIPTS + '/' + name


def make_ns(app, con):
    from rpn import RPN
    dev = Dev(app, con)

    def _print(*a, sep=' ', end='\n', **kw):
        con.write(sep.join([str(x) for x in a]) + end)

    def _input(prompt=''):
        s = vkb.edit(app, (prompt or 'input')[:28], '')
        if s is None:
            raise Abort()
        con.write(prompt + s + '\n', hw.CYAN)
        return s

    def ls():
        for f in _ls():
            _print(f)

    def cat(name):
        with open(_path(name)) as f:
            _print(f.read())

    def rm(name):
        os.remove(_path(name))

    def save(name, text):
        try:
            os.mkdir(SCRIPTS)
        except OSError:
            pass
        with open(_path(name), 'w') as f:
            f.write(text)
        _print('saved', _path(name))

    def new(name):
        """Написать скрипт построчно через экранную/BLE-клавиатуру."""
        lines = []
        while True:
            s = vkb.edit(app, '%s  line %d (empty=end)' % (name, len(lines) + 1), '')
            if s is None or s == '':
                break
            lines.append(s)
        if lines:
            save(name, '\n'.join(lines) + '\n')

    def run(name):
        src = open(_path(name)).read()
        exec(compile(src, name, 'exec'), make_ns(app, con))

    ns = {
        '__name__': '__main__',
        'print': _print, 'input': _input,
        'dev': dev, 'rpn': app.rpn, 'rgb': hw.rgb,
        'ls': ls, 'cat': cat, 'rm': rm, 'save': save, 'new': new, 'run': run,
        'help': lambda: _print('dev.text/rect/line/beep/poll/wait\nrpn.run("3 4 +")  ls() new() run()'),
    }
    return ns


class Shell:
    def __init__(self, app):
        self.app = app
        self.d = app.d
        self.con = Console(self.d, 0, 13)
        self.ns = make_ns(app, self.con)
        self.line = ''
        self.pending = []
        self.hist = []
        self.hi = 0
        self.done = False

    def draw_input(self):
        prompt = '... ' if self.pending else '>>> '
        s = (prompt + self.line + '_')[-30:]
        self.d.text_line(0, 118, s, 30, hw.YELLOW, hw.DGRAY, 1)

    def draw_hint(self):
        self.d.text_line(0, 127, 'A:kbd B/P:scroll A+:quit', 30, hw.GRAY, hw.BLACK, 1)

    def full(self):
        self.d.fill(hw.BLACK)
        self.con.render(True)
        self.draw_input()
        self.draw_hint()

    def execute(self, src, single):
        ns = self.ns
        code = None
        try:
            if single:
                try:
                    code = compile(src, '<shell>', 'eval')
                except SyntaxError:
                    code = None
            if code is not None:
                res = eval(code, ns)
                if res is not None:
                    ns['_'] = res
                    self.con.write(repr(res) + '\n', hw.GREEN)
            else:
                exec(compile(src, '<shell>', 'exec'), ns)
        except Abort:
            self.con.write('^ aborted\n', hw.ORANGE)
        except Exception as e:
            self.con.write('%s: %s\n' % (type(e).__name__, e), hw.RED)
        gc.collect()
        self.con.render(True)

    def submit(self):
        line = self.line
        self.line = ''
        self.con.write(('... ' if self.pending else '>>> ') + line + '\n', hw.CYAN)
        if line.strip() and (not self.hist or self.hist[-1] != line):
            self.hist.append(line)
            if len(self.hist) > 30:
                self.hist.pop(0)
        self.hi = len(self.hist)
        if self.pending:
            if line.strip() == '':
                src = '\n'.join(self.pending) + '\n'
                self.pending = []
                self.execute(src, False)
            else:
                self.pending.append(line)
        elif line.rstrip().endswith(':'):
            self.pending.append(line)
        elif line.strip() in ('exit()', 'quit()'):
            self.done = True
        elif line.strip():
            self.execute(line, True)

    def hist_move(self, d):
        if not self.hist:
            return
        self.hi = max(0, min(len(self.hist), self.hi + d))
        self.line = self.hist[self.hi] if self.hi < len(self.hist) else ''

    def loop(self):
        self.con.write('MicroPython %s\nhelp() for tips\n' % mpver(), hw.GREEN)
        self.full()
        inp = self.app.inp
        while not self.done:
            k, v = inp.wait()
            if k == 'b':
                if v == 'A':
                    s = vkb.edit(self.app, 'Python' + (' (block)' if self.pending else ''), self.line)
                    if s is not None:
                        self.line = s
                        self.full()
                        if s.strip() or self.pending:
                            self.submit()
                    else:
                        self.full()
                elif v == 'B':
                    self.con.scroll_by(5)
                elif v == 'P':
                    self.con.scroll_by(-5)
                elif v == 'b':
                    self.hist_move(-1)
                elif v == 'p':
                    self.hist_move(1)
                elif v == 'a':
                    break
            else:
                if len(v) == 1:
                    self.line += v
                elif v == 'ENTER':
                    self.submit()
                elif v == 'BKSP':
                    self.line = self.line[:-1]
                elif v == 'ESC':
                    self.line = ''
                    self.pending = []
                elif v == 'TAB':
                    self.line += '    '
                elif v == 'UP':
                    self.hist_move(-1)
                elif v == 'DOWN':
                    self.hist_move(1)
                elif v == 'PGUP':
                    self.con.scroll_by(8)
                elif v == 'PGDN':
                    self.con.scroll_by(-8)
                elif v == 'C-c':
                    self.line = ''
                    self.pending = []
                elif v == 'C-d':
                    break
            self.draw_input()


LAST = None


def run_shell(app):
    global LAST
    LAST = Shell(app)
    LAST.loop()


def run_scripts(app):
    sel = 0
    while True:
        files = _ls()
        if not files:
            from ui import message
            message(app, 'Scripts', ['No scripts in /scripts', '', 'Create one in the Python', 'shell:  new("a.py")', 'or copy files via mpremote.'])
            return
        i = menu(app, 'Scripts  (A run, A+ back)', files, sel)
        if i < 0:
            return
        sel = i
        run_file(app, files[i])


LASTCON = None


def run_file(app, name):
    global LASTCON
    d = app.d
    d.fill(hw.BLACK)
    con = Console(d, 0, 14, True)
    LASTCON = con
    ns = make_ns(app, con)
    gc.collect()
    try:
        src = open(_path(name)).read()
        exec(compile(src, name, 'exec'), ns)
        con.write('\n[done]', hw.GREEN)
    except Abort:
        con.write('\n[aborted]', hw.ORANGE)
    except Exception as e:
        con.write('\n%s: %s' % (type(e).__name__, e), hw.RED)
    con.render(True)
    d.text_line(0, 127, ' any key = back', 30, hw.BLACK, hw.GRAY, 1)
    app.inp.wait()
    gc.collect()
