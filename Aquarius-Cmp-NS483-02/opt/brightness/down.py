#!/usr/bin/env python3
"""
Скрипт уменьшения яркости на 5%.
Запускается по нажатию горячей клавиши.
"""

import sys
import os
# Добавляем путь к текущей директории для импорта utils
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from utils import (
    get_display_name,
    get_current_brightness,
    set_brightness,
    save_brightness,
    clamp_brightness
)

def main():
    """Основная функция скрипта уменьшения яркости."""
    # Получаем имя дисплея
    display_name = get_display_name()
    
    # Получаем текущую яркость
    current_brightness = get_current_brightness(display_name)
    
    # Уменьшаем на 5% (0.05)
    new_brightness = clamp_brightness(current_brightness - 0.05)
    
    # Применяем новую яркость
    if set_brightness(display_name, new_brightness):
        # Сохраняем значение
        save_brightness(new_brightness)
        print(f"Яркость уменьшена до: {new_brightness:.2f}")
        return 0
    else:
        print("Ошибка уменьшения яркости", file=sys.stderr)
        return 1

if __name__ == '__main__':
    sys.exit(main())