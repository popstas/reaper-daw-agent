#!/usr/bin/env bash
# Рендер локальной копии проекта на маке (REAPER_MAC_HOST), в разы быстрее nb. Подробности - references/mac-render.md.
#   bash macrender.sh [опции] <папка проекта> <имя> [куда]
# Правки те же, что у render.sh: --solo, --mute, --bypass, --addfx, --copyfx, --set, --vol, --itemvol, а также --nomaster.
#   --stems      мастер + стемы незаглушенных треков за один проход (правки применяются и к ним)
#   --calib DIR  с --stems: поправка модели (calib.py) в DIR/calib.json
#   --keep       положить mp3 на nb в C:\rec\2026\<имя>, где пользователь сравнивает рендеры
#   --rpp ФАЙЛ   какой .rpp из папки (по умолчанию самый свежий)
# Окружение: REAPER_MAC_HOST (.env), MACRENDER_REAPER (путь к бинарнику на маке), MACRENDER_SLOTS (2),
# MACRENDER_IDLE (30, ждать простоя пользователя мака, с). --final и рендер вкладки - только render.sh на nb.
set -euo pipefail
DIR=$(cd "$(dirname "$0")" && pwd)
. "$DIR/env.sh"
. "$DIR/rargs.sh"
export REAPER_NB_HOST REAPER_MAC_HOST="${REAPER_MAC_HOST:?задай REAPER_MAC_HOST в .env в корне репозитория (см. .env.example)}"
args=("$@")
while [ $# -gt 0 ]; do
  case $1 in
    --solo|--mute|--bypass|--addfx|--copyfx|--set|--vol|--itemvol) redit "$1" "$2"; shift 2;;
    *) shift;;
  esac
done
lua=$(mktemp); trap 'rm -f "$lua"' EXIT
redit_lua > "$lua"
python3 "$DIR/macrender.py" --edits-lua "$lua" ${args[@]+"${args[@]}"}
