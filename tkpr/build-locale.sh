#!/bin/sh
# build-locale.sh — сборка переводов tkpr
set -e

cd "$(dirname "$0")"

DOMAIN=tkpr
POT=locale/$DOMAIN.pot
PY_FILES="tkprd.py tkprctl.py tkpr-gui.py tkpr-notify.py"

case "${1:-all}" in
    pot)
        xgettext --language=Python \
                 --keyword=_ \
                 --keyword=ngettext:1,2 \
                 --from-code=UTF-8 \
                 --add-comments=TRANSLATORS \
                 --package-name=tkpr \
                 -o "$POT" $PY_FILES
        echo "Updated $POT"
        ;;
    po)
        for po in locale/*.po; do
            [ -e "$po" ] || continue
            msgmerge --update --backup=none --no-fuzzy-matching "$po" "$POT"
            echo "Updated $po"
        done
        ;;
    mo)
        for po in locale/*.po; do
            [ -e "$po" ] || continue
            lang=$(basename "$po" .po)
            mkdir -p "build/locale/$lang/LC_MESSAGES"
            msgfmt -c -o "build/locale/$lang/LC_MESSAGES/$DOMAIN.mo" "$po"
            echo "Compiled $lang"
        done
        ;;
    all)
        "$0" pot
        "$0" po
        "$0" mo
        ;;
    *)
        echo "Usage: $0 [pot|po|mo|all]" >&2
        exit 1
        ;;
esac
