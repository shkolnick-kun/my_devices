# i18n/__init__.py
# Общий модуль i18n для tkpr.
#
# Copyright (C) 2024  tkpr contributors
# AGPL-3.0-or-later

import gettext

DOMAIN = "tkpr"
LOCALEDIR = "/usr/share/locale"

_cache = {}


def _normalize_lang(lang):
    """'ru_RU.UTF-8' -> 'ru'; 'C'/'POSIX'/'' -> None."""
    if not lang:
        return None
    lang = lang.split(".")[0].split("@")[0]
    if lang in ("C", "POSIX"):
        return None
    return lang.split("_")[0]


def translation(lang=None):
    """Вернуть gettext-объект для языка lang.

    lang=None  -> язык из окружения (LANGUAGE/LC_ALL/LC_MESSAGES/LANG)
    lang='ru'  -> принудительно русский
    lang='C'   -> без перевода (NullTranslations)
    """
    key = lang if lang is not None else "__env__"
    if key in _cache:
        return _cache[key]

    if lang == "C":
        trans = gettext.NullTranslations()
    else:
        kwargs = {}
        if lang:
            norm = _normalize_lang(lang)
            if norm is None:
                trans = gettext.NullTranslations()
                _cache[key] = trans
                return trans
            kwargs["languages"] = [norm]
        trans = gettext.translation(DOMAIN, LOCALEDIR, fallback=True, **kwargs)

    _cache[key] = trans
    return trans


def setup(lang=None):
    """Инициализировать gettext и вернуть объект с .gettext/.ngettext."""
    return translation(lang)


def get_user_lang(env):
    """Определить язык из словаря окружения пользователя.

    Возвращает нормализованный код ('ru') или None.
    """
    if not env:
        return None
    for key in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        val = env.get(key)
        if val:
            first = val.split(":")[0]
            norm = _normalize_lang(first)
            if norm:
                return norm
    return None

