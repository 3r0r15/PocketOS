# Удерживаем питание на батарее (HOLD = GPIO4). Без этого устройство
# выключится сразу после отпускания кнопки C.
from machine import Pin
_hold = Pin(4, Pin.OUT)
_hold.value(1)
