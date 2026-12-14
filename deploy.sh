#!/bin/sh
# Загрузка проекта на M5StickC Plus2 с уже установленным MicroPython.
# Использование: ./deploy.sh /dev/ttyUSB0   (Windows: COM5, macOS: /dev/cu.usbserial-*)
# Нужен mpremote:  pip install mpremote
PORT=${1:-auto}
mpremote connect $PORT fs mkdir :scripts 2>/dev/null
mpremote connect $PORT cp boot.py cfg.py hw.py inp.py ui.py vkb.py rpn.py hid.py \
    calc.py pyshell.py blekbd.py bleui.py main.py : || exit 1
mpremote connect $PORT cp scripts/*.py :scripts/ || exit 1
mpremote connect $PORT reset
echo "Готово."
