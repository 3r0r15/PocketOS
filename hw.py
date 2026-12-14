# Железо M5StickC Plus2: экран ST7789 135x240, кнопки, зуммер, батарея.
# Распиновка (docs.m5stack.com): MOSI 15, CLK 13, DC 14, RST 12, CS 5, BL 27,
# BtnA 37, BtnB 39, BtnC/PWR 35, HOLD 4, зуммер 2, батарея ADC 38.
import time
import struct
import framebuf
from machine import Pin, SPI, PWM, ADC

# ---- настройки экрана ------------------------------------------------------
# ROTATION 3 или 1 - альбомная ориентация (повернуть на 180 градусов).
ROTATION = 3
BGR = False        # если красный и синий перепутаны - поставьте True

W = 240
H = 135

# RGB565
BLACK = 0x0000
WHITE = 0xFFFF
RED = 0xF800
GREEN = 0x07E0
BLUE = 0x001F
YELLOW = 0xFFE0
CYAN = 0x07FF
ORANGE = 0xFD20
GRAY = 0x8410
DGRAY = 0x2104
MGRAY = 0x4208
NAVY = 0x0010


def rgb(r, g, b):
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


class Display:
    def __init__(self):
        self.cs = Pin(5, Pin.OUT, value=1)
        self.dc = Pin(14, Pin.OUT, value=0)
        # SPI создаём ДО RST: у HSPI miso по умолчанию = GPIO12 (он же RST)
        self.spi = SPI(1, baudrate=26000000, polarity=0, phase=0,
                       sck=Pin(13), mosi=Pin(15))
        self.rst = Pin(12, Pin.OUT, value=1)
        self.bl = PWM(Pin(27), freq=1000)
        self.backlight(0)
        self._luts = {}
        if ROTATION == 1:
            self.madctl, self.xo, self.yo = 0x60, 40, 53
        else:
            self.madctl, self.xo, self.yo = 0xA0, 40, 52
        if BGR:
            self.madctl |= 0x08
        self._init()
        self.fill(BLACK)

    # ---- низкий уровень ----
    def _cmd(self, c, data=None):
        self.cs(0)
        self.dc(0)
        self.spi.write(bytes([c]))
        if data is not None:
            self.dc(1)
            self.spi.write(data)
        self.cs(1)

    def _init(self):
        self.rst(1)
        time.sleep_ms(10)
        self.rst(0)
        time.sleep_ms(10)
        self.rst(1)
        time.sleep_ms(120)
        c = self._cmd
        c(0x01)
        time.sleep_ms(150)
        c(0x11)
        time.sleep_ms(120)
        c(0x3A, b'\x55')
        c(0xB2, b'\x0C\x0C\x00\x33\x33')
        c(0xB7, b'\x35')
        c(0xBB, b'\x19')
        c(0xC0, b'\x2C')
        c(0xC2, b'\x01')
        c(0xC3, b'\x12')
        c(0xC4, b'\x20')
        c(0xC6, b'\x0F')
        c(0xD0, b'\xA4\xA1')
        c(0xE0, b'\xD0\x04\x0D\x11\x13\x2B\x3F\x54\x4C\x18\x0D\x0B\x1F\x23')
        c(0xE1, b'\xD0\x04\x0C\x11\x13\x2C\x3F\x44\x51\x2F\x1F\x1F\x20\x23')
        c(0x36, bytes([self.madctl]))
        c(0x21)             # INVON (панель требует инверсии)
        c(0x13)
        time.sleep_ms(10)
        c(0x29)
        time.sleep_ms(50)

    def _win(self, x0, y0, x1, y1):
        xo = self.xo
        yo = self.yo
        self._cmd(0x2A, struct.pack('>HH', x0 + xo, x1 + xo))
        self._cmd(0x2B, struct.pack('>HH', y0 + yo, y1 + yo))
        self._cmd(0x2C)

    # ---- публичный API ----
    def backlight(self, pct):
        pct = max(0, min(100, pct))
        try:
            self.bl.duty_u16(pct * 655)
        except AttributeError:
            self.bl.duty(pct * 10)

    def rect(self, x, y, w, h, c):
        if x < 0:
            w += x
            x = 0
        if y < 0:
            h += y
            y = 0
        if x + w > W:
            w = W - x
        if y + h > H:
            h = H - y
        if w <= 0 or h <= 0:
            return
        self._win(x, y, x + w - 1, y + h - 1)
        row = bytes([c >> 8, c & 255]) * w
        per = max(1, 2048 // (2 * w))
        chunk = row * per
        write = self.spi.write
        self.cs(0)
        self.dc(1)
        while h >= per:
            write(chunk)
            h -= per
        if h:
            write(row * h)
        self.cs(1)

    def fill(self, c=BLACK):
        self.rect(0, 0, W, H, c)

    def frame(self, x, y, w, h, c):
        self.rect(x, y, w, 1, c)
        self.rect(x, y + h - 1, w, 1, c)
        self.rect(x, y, 1, h, c)
        self.rect(x + w - 1, y, 1, h, c)

    def _lut(self, fg, bg, scale):
        k = (fg, bg, scale)
        lut = self._luts.get(k)
        if lut is None:
            if len(self._luts) > 24:
                self._luts.clear()
            on = bytes([fg >> 8, fg & 255]) * scale
            off = bytes([bg >> 8, bg & 255]) * scale
            lut = [b''.join([on if (nib & m) else off for m in (8, 4, 2, 1)])
                   for nib in range(16)]
            self._luts[k] = lut
        return lut

    def text(self, x, y, s, fg=WHITE, bg=BLACK, scale=1):
        """Строка шрифтом 8x8 (ASCII). Ширина символа = 8*scale."""
        n = len(s)
        maxc = (W - x) // (8 * scale)
        if n > maxc:
            s = s[:maxc]
            n = maxc
        if n <= 0 or y >= H:
            return
        buf = bytearray(n * 8)
        fb = framebuf.FrameBuffer(buf, n * 8, 8, framebuf.MONO_HLSB)
        fb.text(s, 0, 0, 1)
        lut = self._lut(fg, bg, scale)
        w = n * 8 * scale
        self._win(x, y, x + w - 1, y + 8 * scale - 1)
        write = self.spi.write
        self.cs(0)
        self.dc(1)
        for r in range(8):
            base = r * n
            row = b''.join([lut[buf[base + i] >> 4] + lut[buf[base + i] & 15]
                            for i in range(n)])
            for _ in range(scale):
                write(row)
        self.cs(1)

    def text_line(self, x, y, s, nchars, fg=WHITE, bg=BLACK, scale=1):
        """Строка фиксированной ширины (добивается пробелами)."""
        s = (s + ' ' * nchars)[:nchars]
        self.text(x, y, s, fg, bg, scale)


# ---- кнопки -----------------------------------------------------------------
class Btn:
    def __init__(self, gpio, name, long_ms=450):
        self.p = Pin(gpio, Pin.IN)
        self.name = name
        self.long_ms = long_ms
        self.down = (self.p.value() == 0)   # нажата при старте - игнорируем
        self.fired = True
        self.t0 = time.ticks_ms()
        self.t_rel = time.ticks_add(self.t0, -1000)

    def update(self, now):
        v = (self.p.value() == 0)
        if v and not self.down:
            if time.ticks_diff(now, self.t_rel) < 25:
                return None
            self.down = True
            self.fired = False
            self.t0 = now
            return None
        if v and self.down and not self.fired:
            if time.ticks_diff(now, self.t0) >= self.long_ms:
                self.fired = True
                return 'l'
            return None
        if (not v) and self.down:
            self.down = False
            self.t_rel = now
            if not self.fired:
                return 's'
        return None


def make_buttons():
    return [Btn(37, 'A'), Btn(39, 'B'), Btn(35, 'P')]


# ---- звук, батарея, питание --------------------------------------------------
def beep(freq=2000, ms=40):
    try:
        try:
            p = PWM(Pin(2), freq=freq, duty_u16=32768)
        except TypeError:
            p = PWM(Pin(2), freq=freq, duty=512)
        time.sleep_ms(ms)
        p.deinit()
        Pin(2, Pin.OUT).value(0)
    except Exception:
        pass


def battery():
    """(вольты, проценты) - приблизительно, делитель 1:2 на GPIO38."""
    try:
        adc = ADC(Pin(38))
        try:
            adc.atten(ADC.ATTN_11DB)
        except Exception:
            pass
        try:
            mv = adc.read_uv() / 1000
        except AttributeError:
            mv = adc.read() * 3300 / 4095
        v = mv * 2 / 1000
        pct = int((v - 3.3) / (4.15 - 3.3) * 100)
        return v, max(0, min(100, pct))
    except Exception:
        return 0.0, 0


def power_off():
    import machine
    Pin(4, Pin.OUT).value(0)   # на батарее питание отключится
    time.sleep_ms(300)
    machine.deepsleep()        # при USB-питании - просто глубокий сон
