# BLE-хост для HID-клавиатур (HID over GATT, сервис 0x1812).
# Только "сырой" модуль bluetooth - без aioble. Экспериментальный код:
# сопряжение у разных клавиатур отличается.
import gc
import bluetooth
import time
import json
import os
import binascii
import hid

_SCAN_RESULT = 5
_SCAN_DONE = 6
_PERIPHERAL_CONNECT = 7
_PERIPHERAL_DISCONNECT = 8
_SERVICE_RESULT = 9
_SERVICE_DONE = 10
_CHAR_RESULT = 11
_CHAR_DONE = 12
_DESC_RESULT = 13
_DESC_DONE = 14
_WRITE_DONE = 17
_NOTIFY = 18
_ENCRYPTION_UPDATE = 28
_GET_SECRET = 29
_SET_SECRET = 30
_PASSKEY_ACTION = 31

_PK_INPUT = 2
_PK_DISPLAY = 3
_PK_NUMCMP = 4

_U_HID = bluetooth.UUID(0x1812)
_U_REPORT = bluetooth.UUID(0x2A4D)
_U_BOOT_IN = bluetooth.UUID(0x2A22)
_U_PROTO = bluetooth.UUID(0x2A4E)
_U_CCCD = bluetooth.UUID(0x2902)

_BONDS = '/bonds.json'
_Q_MAX = 48
DEBUG = True         # печатать события в USB-консоль (mpremote repl)
MITM = True          # False - если клавиатура не подключается из-за запроса ключа


def _ms():
    return time.ticks_ms()


class BleKbd:
    def __init__(self):
        self.ble = bluetooth.BLE()
        self.ble.active(True)
        for kw in ({'bond': True}, {'mitm': MITM}, {'io': 0}, {'le_secure': True}):
            try:
                self.ble.config(**kw)
            except Exception:
                pass
        self.ble.irq(self._irq)
        self.secrets = {}
        self.dirty = False
        self._load()
        self.q = []
        self.found = {}
        self.scanning = False
        self.state = 'idle'
        self.msg = ''
        self.conn = None
        self.addr = None
        self.atype = 0
        self.name = ''
        self.keys = []
        self.prev = []
        self.passkey = None
        self.need_input = None
        self.auto = False
        self.reconn_until = 0
        self.t0 = _ms()
        self.t_try = 0
        self.user_off = False
        self.retry = False
        self._reset_disc()

    # ---------- публичный API ----------
    def status_text(self):
        s = self.state
        if s == 'ready':
            return 'connected: ' + (self.name or 'keyboard')
        if s == 'error':
            return 'error: ' + self.msg
        if s == 'idle' and self.reconn_until:
            return 'lost, retrying'
        return s

    def get_key(self):
        return self.keys.pop(0) if self.keys else None

    def scan(self, ms=6000):
        if self.state in ('connecting', 'pairing', 'discovering', 'subscribing'):
            return
        self.found = {}
        self.scanning = True
        try:
            self.ble.gap_scan(None)
        except Exception:
            pass
        self.ble.gap_scan(ms, 30000, 30000, True)   # ms=0 значило бы "бесконечно" 

    def devices(self):
        """Список (addr, atype, name, rssi, is_kbd): клавиатуры первыми."""
        out = []
        for addr, v in self.found.items():
            out.append((addr, v[0], v[1] or '', v[2], v[3]))
        out.sort(key=lambda t: (not t[4], -t[3]))
        return out

    def connect(self, addr, atype, name='', auto=True):
        self._drop()
        self.addr = bytes(addr)
        self.atype = atype
        self.name = name
        self.auto = auto
        self.user_off = False
        self.passkey = None
        self.need_input = None
        self.retry = False
        self._start_connect()

    def disconnect(self):
        self.user_off = True
        self.auto = False
        self.reconn_until = 0
        self._drop()
        self._set('idle')

    def provide_passkey(self, value):
        if self.need_input:
            conn, action = self.need_input
            self.need_input = None
            try:
                self.ble.gap_passkey(conn, action, int(value))
            except Exception as e:
                self._fail('passkey: %s' % e)

    def forget(self):
        self.secrets = {}
        self.dirty = False
        try:
            os.remove(_BONDS)
        except OSError:
            pass
        self.disconnect()

    def tick(self):
        n = 0
        while self.q and n < 40:
            self._handle(self.q.pop(0))
            n += 1
        now = _ms()
        st = self.state
        dt = time.ticks_diff(now, self.t0)
        if st == 'connecting' and dt > 10000:
            try:
                self.ble.gap_connect(None)
            except Exception:
                pass
            self._fail('connect timeout')
        elif st == 'pairing' and dt > 30000:
            self._start_disc()            # некоторые клавиатуры не требуют шифрования
        elif st in ('discovering', 'subscribing') and dt > 20000:
            self._fail('timeout in ' + st)
        elif st in ('idle', 'error') and self.auto and self.reconn_until and not self.user_off:
            if time.ticks_diff(self.reconn_until, now) < 0:
                self.reconn_until = 0
            elif time.ticks_diff(now, self.t_try) > 12000:
                self._start_connect()
        if self.dirty and self.state in ('ready', 'idle', 'error'):
            self._save()

    # ---------- внутреннее ----------
    def _set(self, st, msg=''):
        if DEBUG:
            print('BLE state ->', st, msg)
        self.state = st
        self.msg = msg
        self.t0 = _ms()

    def _fail(self, msg):
        self._drop()
        self._set('error', msg)

    def _drop(self):
        if self.conn is not None:
            try:
                self.ble.gap_disconnect(self.conn)
            except Exception:
                pass
        self.conn = None
        self.prev = []
        self.rep_handles = set()

    def _reset_disc(self):
        self.svc = None
        self.chars = []
        self.cccds = []
        self.wq = []
        self.cur_w = None
        self.rep_handles = set()

    def _start_connect(self):
        gc.collect()
        self._reset_disc()
        self.t_try = _ms()
        self._set('connecting')
        try:
            self.ble.gap_scan(None)
            self.scanning = False
        except Exception:
            pass
        try:
            self.ble.gap_connect(self.atype, self.addr, 8000)
        except Exception as e:
            self._fail('connect: %s' % e)

    def _start_disc(self):
        gc.collect()
        self._set('discovering')
        self._reset_disc()
        try:
            self.ble.gattc_discover_services(self.conn, _U_HID)
        except Exception as e:
            self._fail('disc: %s' % e)

    def _next_write(self):
        while self.wq:
            item = self.wq.pop(0)
            self.cur_w = item
            h, data, mode = item
            try:
                self.ble.gattc_write(self.conn, h, data, mode)
            except Exception as e:
                self._fail('write: %s' % e)
                return
            if mode == 1:
                return
        self.cur_w = None
        self._set('ready')
        self.reconn_until = 0

    def _build_targets(self):
        chars = sorted(self.chars)              # кортежи из int: по value handle
        cccd = {}
        for idx in range(len(chars)):
            c = chars[idx]
            hi = chars[idx + 1][3] if idx + 1 < len(chars) else 0xFFFF
            for dh in self.cccds:
                if c[0] < dh < hi:
                    cccd[c[0]] = dh
                    break
        boot = [c for c in chars if c[2] == 2 and (c[1] & 0x10) and c[0] in cccd]
        proto = [c for c in chars if c[2] == 3]
        reps = [c for c in chars if c[2] == 1 and (c[1] & 0x10) and c[0] in cccd]
        self.wq = []
        self.rep_handles = set()
        if boot and proto:
            self.wq.append((proto[0][0], b'\x00', 0))       # Boot Protocol
            self.wq.append((cccd[boot[0][0]], b'\x01\x00', 1))
            self.rep_handles.add(boot[0][0])
        elif reps:
            for c in reps:
                self.wq.append((cccd[c[0]], b'\x01\x00', 1))
                self.rep_handles.add(c[0])
        elif boot:
            self.wq.append((cccd[boot[0][0]], b'\x01\x00', 1))
            self.rep_handles.add(boot[0][0])
        else:
            self._fail('no input report')
            return
        self._set('subscribing')
        self._next_write()

    def _on_scan(self, atype, addr, advt, rssi, data):
        name, uuids, app = hid.parse_adv(data)
        kb = hid.is_keyboard(uuids, app)
        old = self.found.get(addr)
        if old:
            if not name:
                name = old[1]
            kb = kb or old[3]
        if len(self.found) < 40 or old:
            self.found[addr] = [atype, name, rssi, kb]

    def _irq(self, ev, data):
        # ВАЖНО: на ESP32 обработчик выполняется в задаче NimBLE с очень маленьким
        # стеком. Здесь только копируем данные в очередь (без вложенных вызовов,
        # без print, без обращений к BLE API); всё остальное делает _handle()
        # из tick() в основном потоке. UUID из data не храним - они переиспользуются.
        q = self.q
        if ev == _GET_SECRET:
            sec_type, index, key = data
            if key is None:
                i = 0
                for (t, _k), value in self.secrets.items():
                    if t == sec_type:
                        if i == index:
                            return value
                        i += 1
                return None
            return self.secrets.get((sec_type, bytes(key)), None)
        elif ev == _SET_SECRET:
            sec_type, key, value = data
            key = (sec_type, bytes(key))
            value = bytes(value) if value else None
            if value is None:
                if key in self.secrets:
                    del self.secrets[key]
                    self.dirty = True
                    return True
                return False
            self.secrets[key] = value
            self.dirty = True
            return True
        elif ev == _SCAN_RESULT:
            if len(q) < _Q_MAX:
                q.append((5, data[0], bytes(data[1]), data[3], bytes(data[4])))
        elif ev == _SCAN_DONE:
            q.append((6,))
        elif ev == _PERIPHERAL_CONNECT:
            q.append((7, data[0]))
        elif ev == _PERIPHERAL_DISCONNECT:
            q.append((8, data[0]))
        elif ev == _ENCRYPTION_UPDATE:
            q.append((28, data[0], data[1]))
        elif ev == _PASSKEY_ACTION:
            q.append((31, data[0], data[1], data[2]))
        elif ev == _SERVICE_RESULT:
            q.append((9, data[1], data[2], data[3] == _U_HID))
        elif ev == _SERVICE_DONE:
            q.append((10,))
        elif ev == _CHAR_RESULT:
            u = data[4]
            k = 1 if u == _U_REPORT else (2 if u == _U_BOOT_IN else (3 if u == _U_PROTO else 0))
            q.append((11, data[1], data[2], data[3], k))
        elif ev == _CHAR_DONE:
            q.append((12,))
        elif ev == _DESC_RESULT:
            if data[2] == _U_CCCD:
                q.append((13, data[1]))
        elif ev == _DESC_DONE:
            q.append((14,))
        elif ev == _WRITE_DONE:
            q.append((17, data[2]))
        elif ev == _NOTIFY:
            q.append((18, data[1], bytes(data[2])))

    def _handle(self, it):
        """Обработка события из очереди - в основном потоке, стека хватает."""
        ev = it[0]
        if DEBUG and ev != 5 and ev != 18:
            print('BLE ev', ev, it[1:])
        if ev == 5:
            self._on_scan(it[1], it[2], 0, it[3], it[4])
        elif ev == 6:
            self.scanning = False
        elif ev == 7:
            if self.state != 'connecting':
                return
            self.conn = it[1]
            self._set('pairing')
            try:
                self.ble.gap_pair(self.conn)
            except Exception as e:
                self._fail('pair: %s' % e)
        elif ev == 8:
            was = self.state
            self.conn = None
            self.prev = []
            if was in ('ready', 'pairing', 'discovering', 'subscribing'):
                if was == 'ready' and self.auto and not self.user_off:
                    self.reconn_until = time.ticks_add(_ms(), 120000)
                    self.t_try = _ms()
                    self._set('idle')
                elif was != 'ready':
                    self._set('error', 'disconnected during ' + was)
                else:
                    self._set('idle')
        elif ev == 28:
            if it[2]:
                self.passkey = None
                if self.state == 'pairing':
                    self._start_disc()
                elif self.state == 'subscribing':
                    self._next_write()
            elif self.state == 'pairing':
                self._fail('pairing failed')
        elif ev == 31:
            conn, action, pk = it[1], it[2], it[3]
            try:
                if action == _PK_DISPLAY:
                    pk = int.from_bytes(os.urandom(4), 'little') % 1000000
                    self.passkey = pk
                    self.ble.gap_passkey(conn, action, pk)
                elif action == _PK_NUMCMP:
                    self.passkey = pk
                    self.ble.gap_passkey(conn, action, 1)
                elif action == _PK_INPUT:
                    self.need_input = (conn, action)
            except Exception as e:
                self._fail('passkey: %s' % e)
        elif ev == 9:
            if it[3]:
                self.svc = (it[1], it[2])
        elif ev == 10:
            if self.svc is None:
                self._fail('no HID service')
            else:
                self.ble.gattc_discover_characteristics(self.conn, self.svc[0], self.svc[1])
        elif ev == 11:
            self.chars.append((it[2], it[3], it[4], it[1]))     # value_h, props, kind, def_h
        elif ev == 12:
            self.ble.gattc_discover_descriptors(self.conn, self.svc[0], self.svc[1])
        elif ev == 13:
            self.cccds.append(it[1])
        elif ev == 14:
            self._build_targets()
        elif ev == 17:
            status = it[1]
            if status == 0:
                self._next_write()
            elif status in (5, 15) and not self.retry and self.cur_w is not None:
                self.retry = True
                self.wq.insert(0, self.cur_w)
                try:
                    self.ble.gap_pair(self.conn)
                except Exception as e:
                    self._fail('pair: %s' % e)
            else:
                self._fail('write status %d' % status)
        elif ev == 18:
            if it[1] in self.rep_handles:
                self.prev, ks = hid.parse_report(self.prev, it[2])
                if ks:
                    self.keys.extend(ks)
                    if len(self.keys) > 32:
                        del self.keys[:len(self.keys) - 32]

    # ---------- хранилище связей ----------
    def _load(self):
        try:
            with open(_BONDS) as f:
                d = json.load(f)
            for k, v in d.items():
                t, key = k.split(':')
                self.secrets[(int(t), binascii.unhexlify(key))] = binascii.unhexlify(v)
        except Exception:
            pass

    def _save(self):
        self.dirty = False
        try:
            d = {}
            for (t, key), v in self.secrets.items():
                d['%d:%s' % (t, binascii.hexlify(key).decode())] = binascii.hexlify(v).decode()
            with open(_BONDS, 'w') as f:
                json.dump(d, f)
        except Exception:
            pass

