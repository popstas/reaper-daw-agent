#!/usr/bin/env bash
# Копия с партиями (projcopy.sh) становится основным проектом, прежний остаётся рядом как <имя>.rpp.before-<суффикс>.
# Только после «да» пользователя. Потом render.sh --final.
#   bash projpromote.sh " - инструменты" "<часть имени копии>.rpp"
set -euo pipefail
DIR=$(cd "$(dirname "$0")" && pwd)
q() { printf '[==[%s]==]' "$1"; }
lua=$(mktemp); trap 'rm -f "$lua"' EXIT
{ echo "local A = {suffix = $(q "${1:?суффикс копии}"), proj = $(q "${2:?часть имени копии}")}"
  cat "$DIR/bridge/select.lua" "$DIR/bridge/projpromote.lua"; } > "$lua"
bash "$DIR/bridge/bridge.sh" -t 90 "$lua"
