#!/usr/bin/env bash
# Партия piano.py (notes.tsv) в живую сессию REAPER: MIDI-трек с VSTi, сохранение.
#   bash piano.sh "<часть имени>.rpp" notes.tsv [--track piano] [--fx "VSTi: 4Front Piano Module (4Front)"] [--ref guitar] [--vol -12]
# Время нот - время файла дубля трека --ref: сдвиг после обрезки (trim.sh) учитывается. Повторный вызов заменяет ноты,
# цепочку и фейдер трека не трогает (--fx и --vol действуют только при создании).
set -euo pipefail
DIR=$(cd "$(dirname "$0")" && pwd)
PROJ=${1:?часть имени проекта}; TSV=${2:?notes.tsv}; shift 2
track=piano fx='VSTi: 4Front Piano Module (4Front)' ref=guitar vol=-12
while [ $# -gt 0 ]; do
  case $1 in
    --track) track=$2;; --fx) fx=$2;; --ref) ref=$2;; --vol) vol=$2;;
    *) echo "неизвестная опция $1" >&2; exit 1;;
  esac; shift 2
done
q() { printf '[==[%s]==]' "$1"; }
lua=$(mktemp); trap 'rm -f "$lua"' EXIT
{ echo "local A = {proj = $(q "$PROJ"), track = $(q "$track"), fx = $(q "$fx"), ref = $(q "$ref"), vol = $vol, notes = {"
  awk -F'\t' '{printf "{%s,%s,%s,%s},\n",$1,$2,$3,$4}' "$TSV"
  echo "}}"; cat "$DIR/bridge/select.lua" "$DIR/bridge/piano.lua"; } > "$lua"
bash "$DIR/bridge/bridge.sh" -t 60 "$lua"
