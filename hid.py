# Разбор HID-отчётов клавиатуры и рекламных пакетов BLE (раскладка US).

_PLAIN = {
    0x2C: (' ', ' '), 0x2D: ('-', '_'), 0x2E: ('=', '+'), 0x2F: ('[', '{'),
    0x30: (']', '}'), 0x31: ('\\', '|'), 0x33: (';', ':'), 0x34: ("'", '"'),
    0x35: ('`', '~'), 0x36: (',', '<'), 0x37: ('.', '>'), 0x38: ('/', '?'),
}
_NAMED = {
    0x28: 'ENTER', 0x29: 'ESC', 0x2A: 'BKSP', 0x2B: 'TAB', 0x4C: 'DEL',
    0x4F: 'RIGHT', 0x50: 'LEFT', 0x51: 'DOWN', 0x52: 'UP',
    0x4A: 'HOME', 0x4D: 'END', 0x4B: 'PGUP', 0x4E: 'PGDN',
    0x58: 'ENTER',
}
_KP = {0x54: '/', 0x55: '*', 0x56: '-', 0x57: '+', 0x63: '.', 0x62: '0'}
_SHIFT_NUM = '!@#$%^&*()'


def keycode_to_key(code, mod):
    shift = bool(mod & 0x22)
    ctrl = bool(mod & 0x11)
    if 0x04 <= code <= 0x1D:
        ch = chr(ord('a') + code - 0x04)
        if ctrl:
            return 'C-' + ch
        return ch.upper() if shift else ch
    if 0x1E <= code <= 0x27:
        i = code - 0x1E
        return _SHIFT_NUM[i] if shift else '1234567890'[i]
    if code in _PLAIN:
        return _PLAIN[code][1 if shift else 0]
    if code in _NAMED:
        return _NAMED[code]
    if code in _KP:
        return _KP[code]
    if 0x59 <= code <= 0x61:
        return str(code - 0x58)
    return None


def parse_report(prev, rep):
    """prev - список кодов прошлого отчёта, rep - bytes. -> (cur, [клавиши])"""
    if len(rep) == 9:
        rep = rep[1:]          # лишний Report ID
    if len(rep) != 8:
        return prev, []
    mod = rep[0]
    cur = [c for c in rep[2:8] if c > 3]
    keys = []
    for c in cur:
        if c not in prev:
            k = keycode_to_key(c, mod)
            if k:
                keys.append(k)
    return cur, keys


def parse_adv(data):
    """Рекламный пакет -> (name, uuid16-список, appearance)."""
    name = None
    uuids = []
    app = None
    i = 0
    n = len(data)
    while i + 1 < n:
        ln = data[i]
        if ln == 0:
            break
        t = data[i + 1]
        v = data[i + 2:i + 1 + ln]
        if t in (0x08, 0x09):
            try:
                name = bytes(v).decode()
            except Exception:
                name = None
        elif t in (0x02, 0x03):
            for j in range(0, len(v) - 1, 2):
                uuids.append(v[j] | (v[j + 1] << 8))
        elif t == 0x19 and len(v) >= 2:
            app = v[0] | (v[1] << 8)
        i += 1 + ln
    return name, uuids, app


def is_keyboard(uuids, app):
    return (0x1812 in uuids) or (app in (0x03C1, 0x03C0))
