# M5StickC Plus2: RPN-калькулятор + MicroPython-оболочка + BLE-клавиатура
import gc
import sys
import time
import hw
import cfg
from inp import Input
from rpn import RPN
import ui

VERSION = '1.0'
APP = None   # для отладки из REPL: import main; main.APP


class App:
    def __init__(self):
        self.cfg = cfg.load()
        self.d = hw.Display()
        self.d.backlight(self.cfg['bright'])
        self.inp = Input(self.d, self.cfg['bright'])
        self.ble = None
        self.rpn = RPN()
        self.rpn.deg = self.cfg['deg']

    def click(self):
        if self.cfg['beep']:
            hw.beep(3200, 8)

    def ble_start(self):
        if self.ble is None:
            import blekbd
            self.ble = blekbd.BleKbd()
            self.inp.ble = self.ble


def splash(app):
    d = app.d
    d.fill(hw.BLACK)
    d.text(24, 30, 'RPN + PY', hw.YELLOW, hw.BLACK, 4)
    d.text(24, 72, 'M5StickC Plus2  v' + VERSION, hw.CYAN, hw.BLACK, 1)
    d.text(24, 88, 'BLE keyboard  Bruce-style kbd', hw.GRAY, hw.BLACK, 1)
    hw.beep(1500, 50)
    hw.beep(2200, 70)
    time.sleep_ms(700)


def status(app):
    v, p = hw.battery()
    lines = [
        'Battery: %.2fV ~%d%%' % (v, p),
        'Free RAM: %d B' % gc.mem_free(),
        'MicroPython ' + ui.mpver(),
        'BLE: ' + (app.ble.status_text() if app.ble else 'off'),
        'Angle: ' + ('DEG' if app.rpn.deg else 'RAD'),
        'Stack: %d items' % len(app.rpn.st),
        '',
        'Controls:',
        ' A short=select  A long=back',
        ' B=next  PWR=prev',
        ' B long=down  PWR long=up',
    ]
    ui.message(app, 'Status', lines)


def settings(app):
    sel = 0
    while True:
        c = app.cfg
        items = ['Bright: %d%%' % c['bright'],
                 'Beep: ' + ('ON' if c['beep'] else 'OFF'),
                 'Angle: ' + ('DEG' if c['deg'] else 'RAD'),
                 'BLE auto: ' + ('ON' if c['ble_auto'] else 'OFF'),
                 'Back']
        i = ui.menu(app, 'Settings', items, sel)
        if i < 0 or i == 4:
            return
        sel = i
        if i == 0:
            c['bright'] = 20 if c['bright'] >= 100 else c['bright'] + 20
            app.inp.set_bright(c['bright'])
        elif i == 1:
            c['beep'] = not c['beep']
        elif i == 2:
            c['deg'] = not c['deg']
            app.rpn.deg = c['deg']
        elif i == 3:
            c['ble_auto'] = not c['ble_auto']
        cfg.save(c)


def main():
    global APP
    app = App()
    APP = app
    splash(app)
    c = app.cfg
    if c['ble_auto'] and c.get('kbd'):
        try:
            import binascii
            app.ble_start()
            k = c['kbd']
            app.ble.connect(binascii.unhexlify(k[0]), k[1], k[2])
        except Exception:
            pass
    sel = 0
    while True:
        items = ['1 RPN calc', '2 Python', '3 Scripts',
                 '4 BLE kbd', '5 Settings', '6 Status', '7 Power off']
        i = ui.menu(app, 'M5 RPN+PY  v' + VERSION, items, sel)
        if i < 0:
            continue
        sel = i
        gc.collect()
        try:
            if i == 0:
                import calc
                calc.run(app)
            elif i == 1:
                import pyshell
                pyshell.run_shell(app)
            elif i == 2:
                import pyshell
                pyshell.run_scripts(app)
            elif i == 3:
                import bleui
                bleui.run(app)
            elif i == 4:
                settings(app)
            elif i == 5:
                status(app)
            elif i == 6:
                app.d.fill(hw.BLACK)
                app.d.text(40, 55, 'BYE', hw.YELLOW, hw.BLACK, 4)
                hw.beep(2200, 60)
                hw.beep(1500, 90)
                time.sleep_ms(600)
                app.d.backlight(0)
                hw.power_off()
        except Exception as e:
            try:
                sys.print_exception(e)     # трассировка уходит в USB-консоль
            except Exception:
                pass
            gc.collect()
            ui.message(app, 'Error', [type(e).__name__, str(e)[:28], '', 'Back to menu.'], color=hw.RED)


try:
    main()
except KeyboardInterrupt:
    pass   # Ctrl-C по USB - выйти в REPL для разработки
