#!/bin/sh
# Отключение стандартных кнопок
gsettings set org.cinnamon.keybindings.media-keys screen-brightness-up "['']"
gsettings set org.cinnamon.keybindings.media-keys screen-brightness-down "['']"

# Создание кастомных настроек
gsettings set org.cinnamon.desktop.keybindings custom-list "['custom0', 'custom1']"

# Увеличение яркости
gsettings set org.cinnamon.desktop.keybindings.custom-keybinding:/org/cinnamon/desktop/keybindings/custom-keybindings/custom0/ name "Brightness up"
gsettings set org.cinnamon.desktop.keybindings.custom-keybinding:/org/cinnamon/desktop/keybindings/custom-keybindings/custom0/ command "python3 /opt/brightness/up.py"
gsettings set org.cinnamon.desktop.keybindings.custom-keybinding:/org/cinnamon/desktop/keybindings/custom-keybindings/custom0/ binding "['XF86MonBrightnessUp']"

# Уменьшение яркости
gsettings set org.cinnamon.desktop.keybindings.custom-keybinding:/org/cinnamon/desktop/keybindings/custom-keybindings/custom1/ name "Brightness down"
gsettings set org.cinnamon.desktop.keybindings.custom-keybinding:/org/cinnamon/desktop/keybindings/custom-keybindings/custom1/ command "python3 /opt/brightness/down.py"
gsettings set org.cinnamon.desktop.keybindings.custom-keybinding:/org/cinnamon/desktop/keybindings/custom-keybindings/custom1/ binding "['XF86MonBrightnessDown']"
