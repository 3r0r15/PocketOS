# Движок RPN-калькулятора. Не зависит от железа.
# Целые числа считаются точно (длинная арифметика MicroPython),
# дробные - во float (на ESP32 это одинарная точность, ~7 цифр).
import math

MAXSTACK = 32


class CalcError(Exception):
    pass


def fmt(x):
    if isinstance(x, int):
        s = str(x)
        if len(s) <= 14:
            return s
        sign = '-' if x < 0 else ''
        d = s.lstrip('-')
        m = (d[0] + '.' + d[1:7]).rstrip('0').rstrip('.')
        return '%s%sE%d' % (sign, m, len(d) - 1)
    s = '%.7g' % x
    if 'e' in s:
        m, e = s.split('e')
        s = m + 'E' + str(int(e))
    return s


def _isbad(x):
    return (not isinstance(x, int)) and (x != x or x == float('inf') or x == float('-inf'))


def _div(a, b):
    if b == 0:
        raise ZeroDivisionError
    if isinstance(a, int) and isinstance(b, int) and a % b == 0:
        return a // b
    return a / b


def _pow(a, b):
    if isinstance(a, int) and isinstance(b, int) and b >= 0:
        if abs(a) > 1 and b > 3000:
            raise OverflowError
        return a ** b
    if a == 0 and b < 0:
        raise ZeroDivisionError
    return math.pow(a, b)


def _fact(x):
    if x < 0 or x != int(x):
        raise ValueError
    n = int(x)
    if n > 400:
        raise OverflowError
    r = 1
    for i in range(2, n + 1):
        r *= i
    return r


def _inv(x):
    if x == 0:
        raise ZeroDivisionError
    if x == 1 or x == -1:
        return int(x)
    return 1 / x


def _sqrt(x):
    if x < 0:
        raise ValueError
    if isinstance(x, int):
        r = int(math.sqrt(x)) if x < (1 << 52) else None
        if r is not None and r * r == x:
            return r
    return math.sqrt(x)


def _ln(x):
    if x <= 0:
        raise ValueError
    return math.log(x)


def _log(x):
    if x <= 0:
        raise ValueError
    if isinstance(x, int):
        # точные степени десяти
        s = str(x)
        if s[0] == '1' and s[1:].strip('0') == '':
            return len(s) - 1
    return math.log(x) / math.log(10)


def _mod(a, b):
    if b == 0:
        raise ZeroDivisionError
    return a % b


def _int(x):
    return x if isinstance(x, int) else int(x)


BIN = {
    'add': lambda a, b: a + b,
    'sub': lambda a, b: a - b,
    'mul': lambda a, b: a * b,
    'div': _div,
    'pow': _pow,
    'mod': _mod,
}

UN = {
    'sqrt': _sqrt,
    'sq': lambda x: x * x,
    'cube': lambda x: x * x * x,
    'inv': _inv,
    'abs': abs,
    'ln': _ln,
    'log': _log,
    'exp': math.exp,
    'fact': _fact,
    'int': _int,
    'neg': lambda x: -x,
}

ALIAS = {
    '+': 'add', '-': 'sub', '*': 'mul', '/': 'div', '^': 'pow',
    'x^y': 'pow', 'y^x': 'pow', '%': 'mod',
    'chs': 'neg', 'n': 'neg', '!': 'fact', 'sqr': 'sq', 'rt': 'sqrt',
    '1/x': 'inv', 'recip': 'inv', 'lg': 'log', 'e^x': 'exp',
    'enter': 'enter', 'ent': 'enter', 'del': 'drop', 'pop': 'drop',
    'r': 'roll', 'rdn': 'roll', 'lastx': 'last', 'lst': 'last',
    'ac': 'clr', 'c': 'clr', 'clear': 'clr',
}

TRIG = ('sin', 'cos', 'tan', 'asin', 'acos', 'atan')


class RPN:
    def __init__(self):
        self.st = []
        self.entry = ''
        self.lastx = 0
        self.deg = True

    # ---------- ввод числа ----------
    def digit(self, c):
        e = self.entry
        if e in ('0', '-0'):
            e = e[:-1]
        mant = e.split('E')[0]
        if 'E' not in e and len(mant.replace('-', '').replace('.', '')) >= 14:
            return
        if 'E' in e and len(e.split('E')[1].replace('-', '')) >= 2:
            return
        self.entry = e + c

    def dot(self):
        if '.' in self.entry or 'E' in self.entry:
            return
        if self.entry in ('', '-'):
            self.entry += '0'
        self.entry += '.'

    def eex(self):
        if 'E' in self.entry:
            return
        if self.entry in ('', '-'):
            self.entry += '1'
        self.entry += 'E'

    def chs(self):
        e = self.entry
        if e:
            if 'E' in e:
                m, x = e.split('E')
                x = x[1:] if x.startswith('-') else '-' + x
                self.entry = m + 'E' + x
            else:
                self.entry = e[1:] if e.startswith('-') else '-' + e
        else:
            self.exec('neg')

    def back(self):
        self.entry = self.entry[:-1]
        if self.entry == '-':
            self.entry = ''

    def _parse(self, s):
        if s.endswith('E') or s.endswith('E-'):
            s = s.rstrip('-').rstrip('E')
        if s in ('', '-'):
            return None
        if '.' in s or 'E' in s:
            v = float(s)
            if _isbad(v):
                raise CalcError('overflow')
            return v
        return int(s)

    def commit(self):
        if self.entry:
            v = self._parse(self.entry)
            self.entry = ''
            if v is not None:
                self.push(v)

    def push(self, v):
        if len(self.st) >= MAXSTACK:
            raise CalcError('stack full')
        self.st.append(v)

    def enter(self):
        if self.entry:
            self.commit()
        elif self.st:
            self.push(self.st[-1])

    # ---------- операции ----------
    def _need(self, n):
        if len(self.st) < n:
            raise CalcError('need %d value%s' % (n, '' if n == 1 else 's'))

    def _apply(self, f, n):
        self.commit()
        self._need(n)
        args = self.st[-n:]
        del self.st[-n:]
        try:
            r = f(*args)
        except ZeroDivisionError:
            self.st.extend(args)
            raise CalcError('divide by 0')
        except (ValueError, OverflowError, TypeError):
            self.st.extend(args)
            raise CalcError('math error')
        if _isbad(r):
            self.st.extend(args)
            raise CalcError('math error')
        self.lastx = args[-1]
        self.st.append(r)

    def _trig(self, name, x):
        deg = self.deg
        if name in ('sin', 'cos', 'tan'):
            if deg:
                a = x % 360 if not isinstance(x, int) else x % 360
                if name == 'sin' and a % 90 == 0:
                    return (0, 1, 0, -1)[int(a // 90)]
                if name == 'cos' and a % 90 == 0:
                    return (1, 0, -1, 0)[int(a // 90)]
                if name == 'tan':
                    if a % 180 == 0:
                        return 0
                    if a % 180 == 90:
                        raise ValueError
                x = a * math.pi / 180
            return getattr(math, name)(x)
        r = getattr(math, name)(x)
        return r * 180 / math.pi if deg else r

    def exec(self, name):
        """Выполнить команду/операцию по имени (регистр не важен)."""
        name = name.lower()
        name = ALIAS.get(name, name)
        if name in BIN:
            self._apply(BIN[name], 2)
        elif name in UN:
            self._apply(UN[name], 1)
        elif name in TRIG:
            self._apply(lambda x: self._trig(name, x), 1)
        elif name == 'pi':
            self.commit()
            self.push(math.pi)
        elif name == 'e':
            self.commit()
            self.push(math.e)
        elif name == 'enter':
            self.enter()
        elif name == 'swap':
            self.commit()
            self._need(2)
            self.st[-1], self.st[-2] = self.st[-2], self.st[-1]
        elif name == 'dup':
            self.commit()
            self._need(1)
            self.push(self.st[-1])
        elif name == 'drop':
            self.commit()
            self._need(1)
            self.st.pop()
        elif name == 'over':
            self.commit()
            self._need(2)
            self.push(self.st[-2])
        elif name == 'roll':
            self.commit()
            self._need(2)
            self.st.insert(0, self.st.pop())
        elif name == 'last':
            self.commit()
            self.push(self.lastx)
        elif name == 'clr':
            self.st = []
            self.entry = ''
        elif name == 'sum':
            self.commit()
            self._need(1)
            t = 0
            for v in self.st:
                t += v
            self.st = [t]
        elif name == 'deg':
            self.deg = True
        elif name == 'rad':
            self.deg = False
        elif name == 'drg':
            self.deg = not self.deg
        elif name == 'eex':
            self.eex()
        else:
            raise CalcError('unknown: ' + name[:12])

    def token(self, tok):
        """Один токен строки: число или команда."""
        t = tok.strip()
        if not t:
            return
        try:
            v = int(t)
        except ValueError:
            try:
                v = float(t)
                if _isbad(v):
                    raise CalcError('bad number')
            except ValueError:
                self.exec(t)
                return
        self.commit()
        self.push(v)

    def run(self, line):
        """Выполнить строку вида '3 4 + 2 *'. Возвращает X (или None)."""
        for tok in line.replace(',', ' ').split():
            self.token(tok)
        self.commit()
        return self.st[-1] if self.st else None

    @property
    def x(self):
        return self.st[-1] if self.st else 0
