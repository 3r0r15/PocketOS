# Виртуальная клавиатура в стиле Bruce.
# Управление: B - вправо, PWR(C) - влево, долгое B - вниз, долгое PWR - вверх,
# A - нажать клавишу, долгое A - отмена. BLE-клавиатура тоже работает.
import hw
from ui import pad

U = 24      # ширина клетки
Y0 = 36     # верх сетки
RH = 24     # высота ряда


def _ch(s):
    return [(c, c, 1) for c in s]


_DEL = ('<-', 'BKSP', 1)
_SP = ('SP', ' ', 1)
_OK = ('OK', 'OK', 1)

LAYERS = [
    [_ch('1234567890'),
     _ch('qwertyuiop'),
     _ch('asdfghjkl') + [_DEL],
     [('ab', 'SHF', 1)] + _ch('zxcvbnm') + [_SP, _OK]],
    [_ch('1234567890'),
     _ch('QWERTYUIOP'),
     _ch('ASDFGHJKL') + [_DEL],
     [('AB', 'SHF', 1)] + _ch('ZXCVBNM') + [_SP, _OK]],
    [_ch('!@#$%^&*()'),
     _ch('-_=+[]{}\\|'),
     _ch(";:'\",./?`") + [_DEL],
     [('#!', 'SHF', 1)] + _ch('<>~') + [('->', '    ', 1), ('SPACE', ' ', 3), ('OK', 'OK', 2)]],
]

SPECIAL = ('SHF', 'BKSP', 'OK', ' ', '    ')


def _geom(layer):
    out = []
    for row in LAYERS[layer]:
        x = 0
        r = []
        for label, val, span in row:
            r.append((x * U, (x + span) * U, label, val))
            x += span
        out.append(r)
    return out


GEOM = [_geom(i) for i in range(3)]


def edit(app, prompt='Text', text='', maxlen=120, start_layer=0):
    d = app.d
    inp = app.inp
    layer = start_layer
    cur = [0, 0]                      # (ряд, индекс)
    d.fill(hw.BLACK)
    d.text_line(0, 0, ' ' + prompt, 30, hw.BLACK, hw.CYAN, 1)

    def draw_input():
        s = (text + '_')[-15:]
        d.text_line(0, 12, s, 15, hw.WHITE, hw.BLACK, 2)
        d.text_line(0, 29, ' %d chars   layer: %s' % (len(text), ('abc', 'ABC', '#+=')[layer]),
                    30, hw.GRAY, hw.BLACK, 1)

    def draw_key(r, i, sel):
        x0, x1, label, val = GEOM[layer][r][i]
        y = Y0 + r * RH
        if sel:
            fg, bg = hw.BLACK, hw.YELLOW
        elif val in SPECIAL:
            fg, bg = hw.WHITE, hw.MGRAY
        else:
            fg, bg = hw.WHITE, hw.DGRAY
        d.rect(x0 + 1, y + 1, x1 - x0 - 2, RH - 2, bg)
        sc = 2 if len(label) == 1 else 1
        tw = len(label) * 8 * sc
        d.text(x0 + (x1 - x0 - tw) // 2, y + (RH - 8 * sc) // 2, label, fg, bg, sc)

    def draw_all():
        for r in range(4):
            for i in range(len(GEOM[layer][r])):
                draw_key(r, i, r == cur[0] and i == cur[1])

    def clamp():
        row = GEOM[layer][cur[0]]
        if cur[1] >= len(row):
            cur[1] = len(row) - 1

    def move(dx, dy):
        r, i = cur
        draw_key(r, i, False)
        if dy:
            x0, x1 = GEOM[layer][r][i][0], GEOM[layer][r][i][1]
            xm = (x0 + x1) // 2
            r = (r + dy) % 4
            row = GEOM[layer][r]
            j = len(row) - 1
            for k in range(len(row)):
                if row[k][0] <= xm < row[k][1]:
                    j = k
                    break
            i = j
        if dx:
            i += dx
            if i >= len(GEOM[layer][r]):
                r = (r + 1) % 4
                i = 0
            elif i < 0:
                r = (r - 1) % 4
                i = len(GEOM[layer][r]) - 1
        cur[0], cur[1] = r, i
        draw_key(r, i, True)

    def add(s):
        nonlocal text, layer
        if len(text) + len(s) <= maxlen:
            text += s
        if layer == 1 and len(s) == 1 and s.isalpha():
            layer = 0
            clamp()
            draw_all()
        draw_input()

    draw_input()
    draw_all()
    while True:
        k, v = inp.wait()
        if k == 'b':
            if v == 'B':
                move(1, 0)
            elif v == 'P':
                move(-1, 0)
            elif v == 'b':
                move(0, 1)
            elif v == 'p':
                move(0, -1)
            elif v == 'a':
                return None
            elif v == 'A':
                app.click()
                val = GEOM[layer][cur[0]][cur[1]][3]
                if val == 'SHF':
                    layer = (layer + 1) % 3
                    clamp()
                    draw_all()
                    draw_input()
                elif val == 'BKSP':
                    text = text[:-1]
                    draw_input()
                elif val == 'OK':
                    return text
                else:
                    add(val)
        else:
            if len(v) == 1:
                add(v)
            elif v == 'ENTER':
                return text
            elif v == 'BKSP':
                text = text[:-1]
                draw_input()
            elif v == 'ESC':
                return None
            elif v == 'TAB':
                add('    ')
