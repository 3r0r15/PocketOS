# Экраны BLE: сканирование, подключение, тест клавиш.
import time
import binascii
import hw
import cfg
from ui import menu, message, title, Console
import vkb


def _addr_str(a):
    return binascii.hexlify(a).decode()


def run(app):
    app.ble_start()
    sel = 0
    while True:
        b = app.ble
        items = ['Scan & connect',
                 'Disconnect' if b.state == 'ready' else 'Reconnect last',
                 'Test keys',
                 'Auto: ' + ('ON' if app.cfg['ble_auto'] else 'OFF'),
                 'Forget bonds',
                 'Back']
        ttl = 'BLE ' + b.status_text()
        i = menu(app, ttl[:29], items, sel)
        if i < 0 or i == 5:
            return
        sel = i
        if i == 0:
            scan_flow(app)
        elif i == 1:
            if b.state == 'ready':
                b.disconnect()
            else:
                k = app.cfg.get('kbd')
                if k:
                    connect_flow(app, binascii.unhexlify(k[0]), k[1], k[2])
                else:
                    message(app, 'BLE', ['No saved keyboard.', 'Use "Scan & connect".'])
        elif i == 2:
            test_keys(app)
        elif i == 3:
            app.cfg['ble_auto'] = not app.cfg['ble_auto']
            cfg.save(app.cfg)
        elif i == 4:
            b.forget()
            app.cfg['kbd'] = None
            cfg.save(app.cfg)
            message(app, 'BLE', ['Bonds erased.', 'Remove the device from', 'the keyboard too.'])


def scan_flow(app):
    b = app.ble
    d = app.d
    try:
        b.scan(7000)
    except Exception as e:
        message(app, 'BLE scan error', [type(e).__name__, str(e)[:28], '', 'Try again or reboot.'], color=hw.RED)
        return
    d.fill(hw.BLACK)
    title(app, 'Scanning... (A+ cancel)')
    t0 = time.ticks_ms()
    while b.scanning and time.ticks_diff(time.ticks_ms(), t0) < 9000:
        ev = app.inp.poll()
        if ev == ('b', 'a'):
            break
        d.text_line(8, 40, 'found: %d' % len(b.found), 20, hw.WHITE, hw.BLACK, 2)
        time.sleep_ms(100)
    try:
        b.ble.gap_scan(None)
    except Exception:
        pass
    b.scanning = False
    devs = b.devices()
    if not devs:
        message(app, 'BLE', ['Nothing found.', '', 'Put the keyboard into', 'pairing mode and retry.'])
        return
    names = []
    for addr, at, name, rssi, kb in devs:
        label = (name or _addr_str(addr)[-8:])
        names.append(('*' if kb else ' ') + label)
    i = menu(app, 'Pick (* = keyboard)', names, 0)
    if i < 0:
        return
    addr, at, name, rssi, kb = devs[i]
    connect_flow(app, addr, at, name or _addr_str(addr)[-8:])


def connect_flow(app, addr, atype, name):
    b = app.ble
    d = app.d
    b.connect(addr, atype, name)
    d.fill(hw.BLACK)
    title(app, 'Connect: ' + name[:16])
    last = None
    while True:
        ev = app.inp.poll()
        if ev == ('b', 'a'):
            b.disconnect()
            return
        if b.need_input:
            s = vkb.edit(app, 'Passkey shown on keyboard', '', 6)
            if s is None or not s.isdigit():
                b.disconnect()
                return
            b.provide_passkey(s)
            d.fill(hw.BLACK)
            title(app, 'Connect: ' + name[:16])
            last = None
        st = (b.state, b.passkey, b.msg)
        if st != last:
            last = st
            d.rect(0, 12, 240, 123, hw.BLACK)
            d.text(4, 20, b.state.upper(), hw.YELLOW, hw.BLACK, 2)
            if b.passkey is not None:
                d.text(4, 48, 'Type on keyboard:', hw.WHITE, hw.BLACK, 1)
                d.text(4, 62, '%06d' % b.passkey, hw.GREEN, hw.BLACK, 3)
                d.text(4, 90, 'then press Enter', hw.WHITE, hw.BLACK, 1)
            if b.msg:
                d.text(4, 110, b.msg[:28], hw.RED, hw.BLACK, 1)
            d.text_line(0, 127, ' A+ = cancel', 30, hw.GRAY, hw.BLACK, 1)
        if b.state == 'ready':
            app.cfg['kbd'] = [_addr_str(b.addr), b.atype, name]
            cfg.save(app.cfg)
            hw.beep(2400, 60)
            message(app, 'BLE', ['Connected!', name, '', 'Type on the keyboard:', 'it works in Calc,', 'Python and text input.'])
            return
        if b.state == 'error':
            message(app, 'BLE error', [b.msg, '', 'Tips: put keyboard in', 'pairing mode; remove old', 'pairing on it; try', 'MITM=False in blekbd.py'], color=hw.RED)
            return
        time.sleep_ms(30)


def test_keys(app):
    d = app.d
    d.fill(hw.BLACK)
    con = Console(d, 0, 14)
    con.write('Press keys on the BLE\nkeyboard. A+ = exit\n', hw.GREEN)
    while True:
        ev = app.inp.wait()
        if ev == ('b', 'a'):
            return
        con.write('%s %s\n' % ev)
        con.render(True)
