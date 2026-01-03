#!/usr/bin/env python3
"""
Общие утилиты для управления яркостью.
Содержит функции для работы с дисплеями, файлами и xrandr.
"""

import subprocess
import os
import sys
import time

def get_display_name(force_detect=False):
    """
    Получает имя основного дисплея.
    
    Args:
        force_detect (bool): Если True, игнорирует сохраненное значение 
                            и определяет дисплей заново.
    
    Returns:
        str: Имя дисплея (например, 'eDP-1')
    """
    output_file = '/opt/brightness/output.txt'
    
    # Если не принудительно определяем и файл существует
    if not force_detect and os.path.exists(output_file):
        try:
            with open(output_file, 'r') as f:
                display_name = f.read().strip()
                if display_name:
                    return display_name
        except Exception as e:
            print(f"Ошибка чтения {output_file}: {e}", file=sys.stderr)
    
    # Определяем дисплей через xrandr
    try:
        result = subprocess.run(
            ['xrandr'], 
            capture_output=True, 
            text=True, 
            check=True
        )
        
        # Ищем подключенные дисплеи
        for line in result.stdout.split('\n'):
            if ' connected' in line:
                display_name = line.split()[0]
                
                # Сохраняем для будущего использования
                try:
                    with open(output_file, 'w') as f:
                        f.write(display_name)
                except:
                    pass  # Не критично, если не сохранится
                
                return display_name
        
        # Если не нашли подключенных дисплеев
        return 'eDP-1'  # Значение по умолчанию для встроенных дисплеев
        
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        print(f"Ошибка определения дисплея: {e}", file=sys.stderr)
        return 'eDP-1'  # Значение по умолчанию

def get_current_brightness(display_name=None):
    """
    Получает текущую яркость дисплея через xrandr.
    
    Args:
        display_name (str, optional): Имя дисплея. Если None, определяется автоматически.
    
    Returns:
        float: Текущее значение яркости (от 0.1 до 1.0)
    """
    if display_name is None:
        display_name = get_display_name()
    
    try:
        result = subprocess.run(
            ['xrandr', '--verbose'],
            capture_output=True,
            text=True,
            check=True
        )
        
        # Ищем строку с яркостью для нашего дисплея
        lines = result.stdout.split('\n')
        found_display = False
        
        for line in lines:
            # Ищем начало секции нашего дисплея
            if display_name in line and ' connected' in line:
                found_display = True
            elif found_display:
                # Если нашли секцию дисплея, ищем Brightness
                if 'Brightness:' in line:
                    # Извлекаем значение яркости
                    brightness_str = line.split(':')[1].strip()
                    return float(brightness_str)
                # Если встретили следующую секцию дисплея, прекращаем поиск
                elif len(line.strip()) > 0 and ' ' not in line and ':' not in line:
                    break
        
        # Если не нашли, возвращаем значение по умолчанию
        return 1.0
        
    except (subprocess.CalledProcessError, ValueError) as e:
        print(f"Ошибка получения текущей яркости: {e}", file=sys.stderr)
        return 1.0

def get_saved_brightness():
    """
    Читает сохраненное значение яркости из файла.
    
    Returns:
        float: Сохраненное значение яркости (от 0.1 до 1.0)
    """
    value_file = '/opt/brightness/value.txt'
    
    if os.path.exists(value_file):
        try:
            with open(value_file, 'r') as f:
                value_str = f.read().strip()
                if value_str:
                    value = float(value_str)
                    # Проверяем корректность значения
                    if 0.1 <= value <= 1.0:
                        return value
                    else:
                        print(f"Некорректное значение в файле: {value}", file=sys.stderr)
        except (ValueError, IOError) as e:
            print(f"Ошибка чтения {value_file}: {e}", file=sys.stderr)
    
    # Значение по умолчанию
    return 1.0

def save_brightness(brightness):
    """
    Сохраняет значение яркости в файл.
    
    Args:
        brightness (float): Значение яркости для сохранения
    
    Returns:
        bool: True если успешно, False если ошибка
    """
    try:
        # Проверяем корректность значения
        if brightness < 0.1:
            brightness = 0.1
        elif brightness > 1.0:
            brightness = 1.0
        
        with open('/opt/brightness/value.txt', 'w') as f:
            f.write(f"{brightness:.2f}")
        return True
    except IOError as e:
        print(f"Ошибка сохранения яркости: {e}", file=sys.stderr)
        return False

def set_brightness(display_name, brightness):
    """
    Устанавливает яркость для указанного дисплея через xrandr.
    
    Args:
        display_name (str): Имя дисплея
        brightness (float): Значение яркости (от 0.1 до 1.0)
    
    Returns:
        bool: True если успешно, False если ошибка
    """
    try:
        # Проверяем корректность значения
        if brightness < 0.1:
            brightness = 0.1
        elif brightness > 1.0:
            brightness = 1.0
        
        # Форматируем значение с двумя знаками после запятой
        brightness_str = f"{brightness:.2f}"
        
        result = subprocess.run(
            ['xrandr', '--output', display_name, '--brightness', brightness_str],
            check=True,
            capture_output=True,
            text=True
        )
        return True
    except subprocess.CalledProcessError as e:
        print(f"Ошибка установки яркости: {e}", file=sys.stderr)
        print(f"stderr: {e.stderr}", file=sys.stderr)
        return False

def wait_for_x_server(timeout=10):
    """
    Ожидает готовности X-сервера.
    
    Args:
        timeout (int): Максимальное время ожидания в секундах
    
    Returns:
        bool: True если X-сервер готов, False если таймаут
    """
    start_time = time.time()
    while time.time() - start_time < timeout:
        try:
            # Пытаемся выполнить простую команду xrandr
            result = subprocess.run(
                ['xrandr', '--version'],
                capture_output=True,
                timeout=1
            )
            if result.returncode == 0:
                return True
        except (subprocess.TimeoutExpired, FileNotFoundError, subprocess.CalledProcessError):
            pass
        
        time.sleep(0.5)
    
    return False

def clamp_brightness(value, min_val=0.1, max_val=1.0):
    """
    Ограничивает значение яркости в заданном диапазоне.
    
    Args:
        value (float): Исходное значение
        min_val (float): Минимальное значение (по умолчанию 0.1)
        max_val (float): Максимальное значение (по умолчанию 1.0)
    
    Returns:
        float: Значение в диапазоне [min_val, max_val]
    """
    if value < min_val:
        return min_val
    elif value > max_val:
        return max_val
    else:
        return value

def round_brightness(value, decimals=2):
    """
    Округляет значение яркости до указанного количества знаков.
    
    Args:
        value (float): Исходное значение
        decimals (int): Количество знаков после запятой
    
    Returns:
        float: Округленное значение
    """
    return round(value, decimals)