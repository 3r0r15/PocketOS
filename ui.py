# Общие экранные компоненты: меню, сообщения, консоль.
import sys
import time
import hw


def mpver():
    try:
        return 'v' + '.'.join([str(x) for x in sys.implementation.version[:3]])
    except Exception:
        return '?'


def pad(s, n):
    return (s + ' ' * n)[:n]


def title(app, text, bg=hw.CYAN):
    app.d.text_line(0, 0, ' ' + text, 30, hw.BLACK, bg, 1)


def menu(app, ttl, items, sel=0):
    """Список на 6 строк. Возвращает индекс или -1 (A-long / Esc)."""
    d = app.d
    n = len(items)
    rows = 6
    top = 0
    d.fill(hw.BLACK)
    title(app, ttl)
    drawn = [None]

    def draw():
        nonlocal top
        if sel < top:
            top = sel
        if sel >= top + rows:
            top = sel - rows + 1
        for i in range(rows):
            idx = top + i
            y = 12 + i * 20
            if idx < n:
                fg, bg = (hw.BLACK, hw.YELLOW) if idx == sel else (hw.WHITE, hw.BLACK)
                d.rect(0, y, 240, 20, bg)
                d.text(4, y + 2, items[idx][:14], fg, bg, 2)
            else:
                d.rect(0, y, 240, 20, hw.BLACK)

    draw()
    while True:
        ev = app.inp.wait()
        k, v = ev
        if k == 'b':
            if v in ('B', 'b'):
                sel = (sel + 1) % n
            elif v in ('P', 'p'):
                sel = (sel - 1) % n
            elif v == 'A':
                app.click()
                return sel
            elif v == 'a':
                return -1
        else:
            if v in ('DOWN', 'RIGHT'):
                sel = (sel + 1) % n
            elif v in ('UP', 'LEFT'):
                sel = (sel - 1) % n
            elif v == 'ENTER':
                return sel
            elif v == 'ESC':
                return -1
            elif len(v) == 1 and v.isdigit() and 1 <= int(v) <= n:
                return int(v) - 1
        draw()


def message(app, ttl, lines, wait=True, color=hw.CYAN):
    d = app.d
    d.fill(hw.BLACK)
    title(app, ttl, color)
    y = 14
    for ln in lines[:13]:
        d.text(2, y, ln[:29], hw.WHITE, hw.BLACK, 1)
        y += 9
    if wait:
        d.text_line(0, 127, ' any key = back', 30, hw.GRAY, hw.BLACK, 1)
        app.inp.wait()


class Console:
    """Прокручиваемый текстовый вывод 30 символов в строке."""
    COLS = 30

    def __init__(self, d, y0=0, rows=14, overlay=False):
        self.overlay = overlay
        self.d = d
        self.y0 = y0
        self.rows = rows
        self.lines = []          # (текст, цвет)
        self.cur = ''
        self.curfg = hw.WHITE
        self.scroll = 0
        self.dirty = True
        self.t_last = 0

    def _emit(self, s, fg):
        c = self.COLS
        if not s:
            self.lines.append(('', fg))
        else:
            for i in range(0, len(s), c):
                self.lines.append((s[i:i + c], fg))
        if len(self.lines) > 150:
            del self.lines[:len(self.lines) - 150]

    def write(self, s, fg=hw.WHITE):
        s = str(s).replace('\r', '').replace('\t', '    ')
        if self.cur == '':
            self.curfg = fg
        parts = (self.cur + s).split('\n')
        for p in parts[:-1]:
            self._emit(p, self.curfg)
            self.curfg = fg
        self.cur = parts[-1]
        while len(self.cur) > self.COLS:
            self._emit(self.cur[:self.COLS], self.curfg)
            self.cur = self.cur[self.COLS:]
        self.scroll = 0
        self.dirty = True
        self.render()

    def clear(self):
        self.lines = []
        self.cur = ''
        self.scroll = 0
        self.dirty = True
        self.render(True)

    def scroll_by(self, n):
        mx = max(0, len(self.lines) + (1 if self.cur else 0) - self.rows)
        self.scroll = max(0, min(mx, self.scroll + n))
        self.dirty = True
        self.render(True)

    def render(self, force=False):
        now = time.ticks_ms()
        if not self.dirty:
            return
        if not force and time.ticks_diff(now, self.t_last) < 70:
            return
        self.t_last = now
        self.dirty = False
        allv = self.lines + ([(self.cur, self.curfg)] if self.cur else [])
        end = len(allv) - self.scroll
        start = max(0, end - self.rows)
        view = allv[start:end]
        for i in range(self.rows):
            y = self.y0 + i * 9
            if i < len(view):
                t, fg = view[i]
            elif self.overlay:
                continue          # не стираем рисунок программы
            else:
                t, fg = '', hw.WHITE
            self.d.text_line(0, y, t, self.COLS, fg, hw.BLACK, 1)
