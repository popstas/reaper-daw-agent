#!/usr/bin/env bash
# Копия проекта рядом с оригиналом (<имя><суффикс>.rpp), открытая в той же вкладке REAPER; оригинал не меняется.
#   bash projcopy.sh "<часть имени>.rpp" " - пианино"
set -euo pipefail
DIR=$(cd "$(dirname "$0")" && pwd)
q() { printf '[==[%s]==]' "$1"; }
lua=$(mktemp); trap 'rm -f "$lua"' EXIT
{ echo "local A = {proj = $(q "${1:?часть имени проекта}"), suffix = $(q "${2:?суффикс копии}")}"
  cat "$DIR/bridge/select.lua" "$DIR/bridge/projcopy.lua"; } > "$lua"
bash "$DIR/bridge/bridge.sh" -t 60 "$lua"
