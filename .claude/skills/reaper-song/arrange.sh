#!/usr/bin/env bash
# Все партии из папки - дорожками в копию проекта, с обработкой, уровнями и заглушением второго пианино.
#   bash arrange.sh "<часть имени копии>.rpp" <папка партий> --timeline|--media
# drums_light.tsv -> «drums light», drums_kit.tsv -> «drums kit» (заглушены оба: версии - render.sh --mute "drums kit=0").
# Берёт, что есть: piano.tsv -> piano, piano_weak.tsv -> «piano слабая» (заглушена), bass.tsv -> bass, organ.tsv -> орган, back.wav -> бэк.
# Повторный вызов меняет только ноты и звук: цепочку, фейдеры и заглушение трогает лишь у новых дорожек.
# Уровни - с «Ершалаима» 01.01 (гитара -5, голос +2.5), отправная точка: дальше render.sh --stems и partbal.py.
set -euo pipefail
DIR=$(cd "$(dirname "$0")" && pwd)
PROJ=${1:?часть имени копии}; P=${2:?папка партий}; shift 2
case "${1:-}" in
  --timeline) tl=(--timeline);;
  --media) tl=();;
  *) echo "нужен --timeline (партии по guitar.wav из timeline.py) или --media (по сырому файлу дубля): иначе всё встанет со сдвигом" >&2; exit 1;;
esac
have=$( { printf 'local A = {proj = [==[%s]==]}\n' "$PROJ"; cat "$DIR/bridge/select.lua"
  echo 'for i = 0, reaper.CountTracks(0) - 1 do out("TR", (select(2, reaper.GetTrackName(reaper.GetTrack(0, i))))) end'; } | bash "$DIR/bridge/bridge.sh")
new() { ! grep -qxF "TR"$'\t'"$1" <<< "$have"; }
rv=mic; new mic && rv=guitar   # голос и гитара одной записью (Zoom): трека mic нет
a=()
midi() { # файл дорожка инструмент фейдер
  [ -f "$P/$1" ] || return 0
  local r   # при ошибке - весь ответ: одной строкой ERR причины не видно
  r=$(bash "$DIR/piano.sh" "$PROJ" "$P/$1" --track "$2" ${3:+--fx "$3"} --vol "$4" ${tl[@]+"${tl[@]}"} 2>&1) || { echo "$2: $r" >&2; return 1; }
  if grep -q '^ERR' <<< "$r"; then echo "$2: $r" >&2; return 1; fi
  grep '^notes' <<< "$r" | sed "s/^/$2: /"
}
MT="VSTi: MT-PowerDrumKit (MANDA AUDIO) (16 out)"
for t in "piano.tsv|piano||-4.5" "piano_weak.tsv|piano слабая||-4.5" "bass.tsv|bass|bass|-10.5" "organ.tsv|орган|organ-bright|-26" \
  "drums_light.tsv|drums light|$MT|-1" "drums_kit.tsv|drums kit|$MT|-4"; do
  IFS='|' read -r f n fx v <<< "$t"; [ -f "$P/$f" ] || continue
  midi "$f" "$n" "$fx" "$v"
  new "$n" || continue
  case $n in
    piano*) a+=(--addfx "$n:JS:sstillwell/hpflpf@4Front" --copyfx "$n:$rv:ReaVerb" --set "$n:hpflpf:0=110" --set "$n:hpflpf:1=9000");;
    орган) a+=(--copyfx "$n:$rv:ReaVerb@hpflpf");;
  esac
  case $n in "piano слабая"|drums*) a+=(--mute "$n=1");; esac
done
if [ -f "$P/back.wav" ]; then
  bash "$DIR/addtake.sh" "$PROJ" "$P/back.wav" --track "бэк" --vol 2.5 ${tl[@]+"${tl[@]}"} | grep -E '^(ERR|item)'
  n="бэк"; new "$n" && a+=(--addfx "$n:JS:sstillwell/hpflpf" --addfx "$n:JS:sstillwell/1175@hpflpf" --copyfx "$n:$rv:ReaVerb@1175"
    --set "$n:hpflpf:0=180" --set "$n:hpflpf:1=7000" --set "$n:1175:0=-18" --set "$n:1175:1=5" --set "$n:1175:2=3")
fi
[ ${#a[@]} -eq 0 ] || bash "$DIR/apply.sh" "${a[@]}" "$PROJ" | grep -E 'ERR|error|saved|mute'
