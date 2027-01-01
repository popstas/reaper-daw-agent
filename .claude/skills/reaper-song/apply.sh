#!/usr/bin/env bash
# Применить правки в живой сессии REAPER и сохранить проект (одним undo-шагом).
#   bash apply.sh [опции] <часть имени проекта>
# Опции - как у render.sh, но правки остаются:
#   --addfx ТРЕК:ИМЯ[@ПОСЛЕ]   вставить FX (ИМЯ как в TrackFX_AddByName: JS:guitar/chorus) после FX с подстрокой ПОСЛЕ
#                               (без @ - в конец); ставится до --set, так что --set может настроить его
#   --copyfx ТРЕК:ИСТ:FX[@ПОСЛЕ] копия FX с трека ИСТ (подстрока имени) со всем состоянием (ReaVerb с импульсом) в ТРЕК
#                               после FX с подстрокой ПОСЛЕ (без @ - в конец); ставится после --addfx и до --set
#   --set ТРЕК:FX:ПАРАМ=ЗНАЧ    параметр FX: номер (позиция токена в .rpp минус 1) или подстрока имени; JSFX - родные единицы
#   --vol ТРЕК=dB               фейдер
#   --itemvol ТРЕК=dB           громкость всех айтемов трека
#   --mute ТРЕК=1|0             заглушить или включить трек (версии партий: играет одна из пары)
#   --env ТРЕК=ОТ-ДО:dB         громкость на участке огибающей после цепочки: mic=1:29-1:42:+3 (время проекта, м:сс[.д]);
#                               dB - сверх фейдера, края 0.15 с снаружи участка; 0 - снять прежний подъём
# Вкладка выбирается по части пути проекта. Проект с несохранёнными правками не трогается.
# Печатает было -> стало по каждой правке.
set -euo pipefail
DIR=$(cd "$(dirname "$0")" && pwd)
addfx=() copyfx=() set=() vol=() itemvol=() mute=() env=()
while [ $# -gt 0 ]; do
  case $1 in
    --addfx) addfx+=("$2"); shift 2;;
    --copyfx) copyfx+=("$2"); shift 2;;
    --set) set+=("$2"); shift 2;;
    --vol) vol+=("$2"); shift 2;;
    --itemvol) itemvol+=("$2"); shift 2;;
    --mute) mute+=("$2"); shift 2;;
    --env) env+=("$2"); shift 2;;
    -*) echo "неизвестная опция $1" >&2; exit 1;;
    *) break;;
  esac
done
PROJ=${1:?часть имени проекта}
q() { printf '[==[%s]==]' "$1"; }
lua=$(mktemp); trap 'rm -f "$lua"' EXIT
{
  echo "local A = {proj = $(q "$PROJ"), addfx = {}, copyfx = {}, set = {}, vol = {}, itemvol = {}, mute = {}, env = {}}"
  for s in "${addfx[@]+"${addfx[@]}"}"; do
    t=${s%%:*}; r=${s#*:}
    if [[ $r == *@* ]]; then echo "table.insert(A.addfx, {$(q "$t"), $(q "${r%@*}"), $(q "${r##*@}")})"
    else echo "table.insert(A.addfx, {$(q "$t"), $(q "$r")})"; fi
  done
  for s in "${copyfx[@]+"${copyfx[@]}"}"; do
    t=${s%%:*}; r=${s#*:}; src=${r%%:*}; r=${r#*:}
    if [[ $r == *@* ]]; then echo "table.insert(A.copyfx, {$(q "$t"), $(q "$src"), $(q "${r%@*}"), $(q "${r##*@}")})"
    else echo "table.insert(A.copyfx, {$(q "$t"), $(q "$src"), $(q "$r")})"; fi
  done
  for s in "${set[@]+"${set[@]}"}"; do
    t=${s%%:*}; r=${s#*:}; f=${r%:*}; pv=${r##*:}
    echo "table.insert(A.set, {$(q "$t"), $(q "$f"), $(q "${pv%%=*}"), ${pv#*=}})"
  done
  for s in "${vol[@]+"${vol[@]}"}"; do echo "table.insert(A.vol, {$(q "${s%%=*}"), ${s#*=}})"; done
  for s in "${itemvol[@]+"${itemvol[@]}"}"; do echo "table.insert(A.itemvol, {$(q "${s%%=*}"), ${s#*=}})"; done
  for s in "${mute[@]+"${mute[@]}"}"; do echo "table.insert(A.mute, {$(q "${s%%=*}"), ${s#*=}})"; done
  for s in "${env[@]+"${env[@]}"}"; do
    [[ $s =~ ^(.+)=([0-9]+):([0-9.]+)-([0-9]+):([0-9.]+):([+-]?[0-9.]+)$ ]] || { echo "не разобрать --env $s (нужно mic=1:29-1:42:+3)" >&2; exit 1; }
    echo "table.insert(A.env, {$(q "${BASH_REMATCH[1]}"), ${BASH_REMATCH[2]} * 60 + ${BASH_REMATCH[3]}, ${BASH_REMATCH[4]} * 60 + ${BASH_REMATCH[5]}, ${BASH_REMATCH[6]#+}})"
  done
  cat "$DIR/bridge/apply.lua"
} > "$lua"
bash "$DIR/bridge/bridge.sh" -t 120 "$lua"
