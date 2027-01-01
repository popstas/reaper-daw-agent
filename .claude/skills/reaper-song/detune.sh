#!/usr/bin/env bash
# Подстроить пианино, бас и орган копии под строй гитары.
#   bash detune.sh <центы> "<часть имени копии>.rpp"
# Центы печатает chordsheet.py («строй гитары +22 центов»); с 15 расхождение слышно, меньше - не трогать.
# После - fetch.sh и freeze.sh --mac, затем стемы: строй каждого (librosa.estimate_tuning) рядом с гитарой.
set -euo pipefail
DIR=$(cd "$(dirname "$0")" && pwd)
C=${1:?центы}; PROJ=${2:?часть имени копии}
[[ $C =~ ^[+-]?[0-9]+$ ]] || { echo "центы - целое число: $C" >&2; exit 1; }
{ printf 'local A = {proj = [==[%s]==], cents = %d}\n' "$PROJ" "$((10#${C#[+-]} * (${C%%[0-9]*}1)))"; cat "$DIR/bridge/select.lua" "$DIR/bridge/detune.lua"; } | bash "$DIR/bridge/bridge.sh"
