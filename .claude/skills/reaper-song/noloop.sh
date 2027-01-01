#!/usr/bin/env bash
# Снять Loop source у MIDI-айтемов открытого проекта и сохранить: без этого дорожка в конце играет первую ноту ещё раз.
#   bash noloop.sh "<часть имени проекта>.rpp"
# piano.sh с 01.01.2027 ставит айтемы уже без него, скрипт - для проектов, собранных раньше.
set -euo pipefail
DIR=$(cd "$(dirname "$0")" && pwd)
PROJ=${1:?часть имени проекта}
{ printf 'local A = {proj = [==[%s]==]}\n' "$PROJ"; cat "$DIR/bridge/select.lua" "$DIR/bridge/noloop.lua"; } | bash "$DIR/bridge/bridge.sh" | tee /dev/stderr | grep -q '^OK' 
