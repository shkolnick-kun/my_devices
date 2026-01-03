#!/usr/bin/env python3
"""
Скрипт инициализации: определяет имя основного дисплея и сохраняет его.
Запускается один раз вручную при первой настройке.
"""

import sys
import os
# Добавляем путь к текущей директории для импорта utils
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from utils import get_display_name, save_brightness

def main():
    """Основная функция скрипта инициализации."""
    print("Инициализация системы управления яркостью...")
    
    # Определяем имя дисплея (принудительно определяем)
    display_name = get_display_name(force_detect=True)
    
    print(f"Имя дисплея определено: {display_name}")
    print(f"Сохранено в /opt/brightness/output.txt")
    
    # Устанавливаем начальное значение яркости (100%)
    save_brightness(1.0)
    print("Установлено начальное значение яркости: 1.0")
    
    # Проверяем, что xrandr доступен
    try:
        import subprocess
        subprocess.run(['xrandr', '--version'], check=True, capture_output=True)
        print("xrandr доступен и работает корректно.")
    except Exception as e:
        print(f"Внимание: xrandr недоступен или не работает: {e}")
        print("Убедитесь, что xrandr установлен и X-сервер запущен.")
    
    print("Инициализация завершена успешно.")

if __name__ == '__main__':
    main()