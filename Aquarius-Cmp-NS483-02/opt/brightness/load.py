#!/usr/bin/env python3
"""
Скрипт загрузки яркости из файла и применения к дисплею.
Запускается при старте сессии LightDM.
"""

import sys
import os
# Добавляем путь к текущей директории для импорта utils
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from utils import (
    get_display_name,
    get_saved_brightness,
    set_brightness
)

def main():
    """Основная функция скрипта загрузки."""
    # Получаем имя дисплея
    display_name = get_display_name()

    # Получаем сохраненное значение яркости
    brightness = get_saved_brightness()

    print(f"Загружаю яркость для {display_name}: {brightness:.2f}")

    # Устанавливаем яркость
    if set_brightness(display_name, brightness):
        print(f"Яркость успешно установлена: {brightness:.2f}")
        return 0
    else:
        print("Не удалось установить яркость", file=sys.stderr)
        return 1

if __name__ == '__main__':
    sys.exit(main())
