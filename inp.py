# Единый ввод: кнопки + BLE-клавиатура + авто-затемнение экрана.
# Событие = (вид, значение):
#   ('b', 'A'|'B'|'P')  короткое нажатие кнопки A / B / PWR(C)
#   ('b', 'a'|'b'|'p')  долгое нажатие
#   ('k', 'x')          символ с BLE-клавиатуры
#   ('k', 'ENTER')      именованная клавиша (BKSP ESC TAB UP DOWN ...)
import time
import hw

DIM_MS = 25000
OFF_MS = 90000


class Input:
    def __init__(self, d, bright=80):
        self.d = d
        self.btns = hw.make_buttons()
        self.ble = None
        self.bright = bright
        self.last = time.ticks_ms()
        self.level = 0          # 0 - ярко, 1 - тускло, 2 - выкл

    def wake(self):
        self.last = time.ticks_ms()
        if self.level:
            self.level = 0
            self.d.backlight(self.bright)

    def set_bright(self, b):
        self.bright = b
        if self.level == 0:
            self.d.backlight(b)

    def poll(self):
        now = time.ticks_ms()
        ev = None
        if self.ble is not None:
            self.ble.tick()
        for b in self.btns:
            r = b.update(now)
            if r:
                ev = ('b', b.name if r == 's' else b.name.lower())
                break
        if ev is None and self.ble is not None:
            k = self.ble.get_key()
            if k is not None:
                ev = ('k', k)
        if ev is not None:
            was_off = self.level
            self.wake()
            if was_off:
                return None     # первое нажатие только будит экран
            return ev
        idle = time.ticks_diff(now, self.last)
        if idle > OFF_MS and self.level < 2:
            self.level = 2
            self.d.backlight(0)
        elif idle > DIM_MS and self.level < 1:
            self.level = 1
            self.d.backlight(max(5, self.bright // 5))
        return None

    def wait(self, ms=0):
        """Ждать событие (ms=0 - бесконечно). None по таймауту."""
        t0 = time.ticks_ms()
        while True:
            ev = self.poll()
            if ev is not None:
                return ev
            if ms and time.ticks_diff(time.ticks_ms(), t0) > ms:
                return None
            time.sleep_ms(8)
