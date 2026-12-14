# RPN-калькулятор: экранная клавиатура 8x4 + стек (T, Z, Y, X).
# Кнопки: B вправо, PWR влево, долгое B вниз, долгое PWR вверх,
#         A нажать клавишу, долгое A - выход в меню.
# BLE-клавиатура: цифры, + - * / ^, пробел/Enter, слова (sin, sqrt, swap ...).
import hw
from rpn import CalcError, fmt

KEYS = [
    [('7', '7'), ('8', '8'), ('9', '9'), ('/', '/'), ('SWP', 'swap'), ('DUP', 'dup'), ('DRP', 'drop'), ('2nd', '2ND')],
    [('4', '4'), ('5', '5'), ('6', '6'), ('*', '*'), ('SQ', 'sq'), ('RT', 'sqrt'), ('1/x', 'inv'), ('y^x', 'pow')],
    [('1', '1'), ('2', '2'), ('3', '3'), ('-', '-'), ('SIN', 'sin'), ('COS', 'cos'), ('TAN', 'tan'), ('LN', 'ln')],
    [('0', '0'), ('.', '.'), ('+/-', 'chs'), ('+', '+'), ('ENT', 'enter'), ('PI', 'pi'), ('DEL', 'back'), ('CLR', 'clr')],
]
ALT = {
    (0, 4): ('ROL', 'roll'), (0, 5): ('OVR', 'over'), (0, 6): ('LST', 'last'),
    (1, 4): ('MOD', 'mod'), (1, 5): ('ABS', 'abs'), (1, 6): ('N!', 'fact'), (1, 7): ('EXP', 'exp'),
    (2, 4): ('ASN', 'asin'), (2, 5): ('ACS', 'acos'), (2, 6): ('ATN', 'atan'), (2, 7): ('LOG', 'log'),
    (3, 5): ('EEX', 'eex'), (3, 6): ('DRG', 'drg'), (3, 7): ('SUM', 'sum'),
}
KY = 62      # верх клавиатуры
KW = 30
KH = 18
QUIT_WORDS = ('quit', 'exit', 'q')


class Calc:
    def __init__(self, app):
        self.app = app
        self.d = app.d
        self.r = app.rpn
        self.alt = False
        self.sel = [3, 4]            # курсор: сразу на ENT
        self.word = ''
        self.msg = ''
        self.done = False

    # ---------- отрисовка ----------
    def key_def(self, r, c):
        if self.alt and (r, c) in ALT:
            return ALT[(r, c)]
        return KEYS[r][c]

    def draw_key(self, r, c):
        label, cmd = self.key_def(r, c)
        selected = (r == self.sel[0] and c == self.sel[1])
        if selected:
            fg, bg = hw.BLACK, hw.YELLOW
        elif cmd == '2ND' and self.alt:
            fg, bg = hw.BLACK, hw.ORANGE
        elif cmd == 'enter':
            fg, bg = hw.WHITE, 0x0320
        elif cmd.isdigit() or cmd == '.':
            fg, bg = hw.WHITE, hw.DGRAY
        elif cmd in ('+', '-', '*', '/'):
            fg, bg = hw.WHITE, 0x4000
        else:
            fg, bg = hw.WHITE, hw.NAVY
        x = c * KW
        y = KY + r * KH
        self.d.rect(x + 1, y + 1, KW - 2, KH - 2, bg)
        tw = len(label) * 8
        self.d.text(x + (KW - tw) // 2, y + (KH - 8) // 2, label, fg, bg, 1)

    def draw_keys(self):
        for r in range(4):
            for c in range(8):
                self.draw_key(r, c)

    def draw_status(self):
        r = self.r
        if self.msg:
            self.d.text_line(0, 0, ' ' + self.msg, 30, hw.WHITE, hw.RED, 1)
            return
        ble = self.app.ble
        bt = ' BT' if (ble is not None and ble.state == 'ready') else '   '
        s = ' RPN %s%s n=%d' % ('DEG' if r.deg else 'RAD', ' 2ND' if self.alt else '    ', len(r.st))
        s = (s + ' ' * 30)[:26] + bt
        self.d.text_line(0, 0, s, 30, hw.BLACK, hw.CYAN, 1)

    def draw_stack(self):
        r = self.r
        vals = [fmt(v) for v in r.st[-4:]]
        if self.word:
            vals = vals[-3:] + [self.word + '_']
        elif r.entry:
            vals = vals[-3:] + [r.entry + '_']
        while len(vals) < 4:
            vals.insert(0, '')
        names = ('T:', 'Z:', 'Y:', 'X:')
        ys = (10, 20, 30, 42)
        for i in range(3):
            v = vals[i]
            self.d.text_line(0, ys[i], names[i] + (' ' * 28 + v)[-28:], 30, hw.GRAY, hw.BLACK, 1)
        v = vals[3]
        fg = hw.YELLOW if (self.word or r.entry) else hw.WHITE
        self.d.text_line(0, ys[3], 'X:' + (' ' * 13 + v)[-13:], 15, fg, hw.BLACK, 2)

    def full(self):
        self.d.fill(hw.BLACK)
        self.draw_status()
        self.draw_stack()
        self.draw_keys()

    def refresh(self):
        self.draw_status()
        self.draw_stack()

    # ---------- логика ----------
    def run_cmd(self, cmd):
        r = self.r
        self.msg = ''
        was_alt = self.alt
        try:
            if cmd == '2ND':
                self.alt = not self.alt
            else:
                self.alt = False
                if len(cmd) == 1 and cmd.isdigit():
                    r.digit(cmd)
                elif cmd == '.':
                    r.dot()
                elif cmd == 'chs':
                    r.chs()
                elif cmd == 'back':
                    if r.entry:
                        r.back()
                    else:
                        r.exec('drop')
                else:
                    r.exec(cmd)
        except CalcError as e:
            self.msg = str(e).upper()
        if self.alt != was_alt:
            self.draw_keys()
        self.refresh()

    def exec_word(self):
        w = self.word
        self.word = ''
        if not w:
            return
        if w in QUIT_WORDS:
            self.done = True
            return
        self.run_cmd(w)

    def on_char(self, ch):
        r = self.r
        self.msg = ''
        if ch.isalpha() or (self.word and ch in '_!'):
            if not self.word and ch in 'eE' and r.entry and 'E' not in r.entry and r.entry[-1:].isdigit():
                r.eex()
            else:
                self.word += ch.lower()
            self.refresh()
            return
        if self.word:
            self.exec_word()
        if ch.isdigit():
            self.run_cmd(ch)
        elif ch == '.':
            self.run_cmd('.')
        elif ch == '-' and not r.entry and len(r.st) < 2:
            r.entry = '-'            # начало отрицательного числа
            self.refresh()
        elif ch in '+-*/^%':
            self.run_cmd(ch)
        elif ch == '!':
            self.run_cmd('fact')
        elif ch == ' ':
            try:
                r.commit()
            except CalcError as e:
                self.msg = str(e).upper()
            self.refresh()

    def on_named(self, name):
        r = self.r
        self.msg = ''
        if name == 'ENTER':
            if self.word:
                self.exec_word()
                self.refresh()
            else:
                self.run_cmd('enter')
        elif name == 'BKSP' or name == 'DEL':
            if self.word:
                self.word = self.word[:-1]
                self.refresh()
            else:
                self.run_cmd('back')
        elif name in ('ESC', 'C-c'):
            self.word = ''
            r.entry = ''
            self.refresh()
        elif name == 'UP':
            self.run_cmd('swap')
        elif name == 'DOWN':
            self.run_cmd('roll')
        elif name == 'TAB':
            self.run_cmd('2ND')
        elif name == 'C-q':
            self.done = True

    def move(self, dx, dy):
        r0, c0 = self.sel
        r, c = r0, c0
        if dx:
            c += dx
            if c > 7:
                c = 0
                r = (r + 1) % 4
            elif c < 0:
                c = 7
                r = (r - 1) % 4
        if dy:
            r = (r + dy) % 4
        self.sel = [r, c]
        self.draw_key(r0, c0)
        self.draw_key(r, c)

    def loop(self):
        self.full()
        inp = self.app.inp
        while not self.done:
            k, v = inp.wait()
            if k == 'b':
                if v == 'B':
                    self.move(1, 0)
                elif v == 'P':
                    self.move(-1, 0)
                elif v == 'b':
                    self.move(0, 1)
                elif v == 'p':
                    self.move(0, -1)
                elif v == 'A':
                    self.app.click()
                    self.run_cmd(self.key_def(self.sel[0], self.sel[1])[1])
                    self.draw_key(self.sel[0], self.sel[1])
                elif v == 'a':
                    break
            else:
                if len(v) == 1:
                    self.on_char(v)
                else:
                    self.on_named(v)


LAST = None


def run(app):
    global LAST
    LAST = Calc(app)
    LAST.loop()
