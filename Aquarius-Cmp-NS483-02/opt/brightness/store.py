#!/usr/bin/env python3
"""
Скрипт сохранения текущей яркости в файл.
Запускается при завершении сессии LightDM.
"""

import sys
import os
# Добавляем путь к текущей директории для импорта utils
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from utils import get_display_name, get_current_brightness, save_brightness

def main():
    """Основная функция скрипта сохранения."""
    # Получаем имя дисплея
    display_name = get_display_name()
    
    # Получаем текущую яркость
    brightness = get_current_brightness(display_name)
    
    # Сохраняем в файл
    if save_brightness(brightness):
        print(f"Яркость сохранена для {display_name}: {brightness:.2f}")
        return 0
    else:
        print("Ошибка сохранения яркости", file=sys.stderr)
        return 1

if __name__ == '__main__':
    sys.exit(main())