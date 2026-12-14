# Настройки в /config.json
import json

_PATH = '/config.json'
DEFAULT = {
    'bright': 80,      # яркость, %
    'beep': True,      # звук нажатий
    'ble_auto': True,  # автоподключение к последней клавиатуре
    'kbd': None,       # [addr_hex, addr_type, name]
    'deg': True,       # градусы по умолчанию
}


def load():
    c = dict(DEFAULT)
    try:
        with open(_PATH) as f:
            c.update(json.load(f))
    except Exception:
        pass
    return c


def save(c):
    try:
        with open(_PATH, 'w') as f:
            json.dump(c, f)
    except Exception:
        pass
