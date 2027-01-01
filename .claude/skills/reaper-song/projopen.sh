#!/usr/bin/env bash
# Открыть проект с nb в текущей вкладке REAPER (путь от папки проектов).
#   bash projopen.sh "Пилот - Двор/Пилот - Двор.rpp"
set -euo pipefail
DIR=$(cd "$(dirname "$0")" && pwd); . "$DIR/env.sh"
q() { printf '[==[%s]==]' "$1"; }
rel=${1:?путь проекта от папки проектов}
lua=$(mktemp); trap 'rm -f "$lua"' EXIT
{ echo "local A = {root = $(q "$REAPER_NB_PROJECTS"), rel = $(q "${rel//\//\\}")}"; cat "$DIR/bridge/projopen.lua"; } > "$lua"
bash "$DIR/bridge/bridge.sh" -t 90 "$lua"
