#!/usr/bin/env bash
# Тяжёлый расчёт в одном из 4 мест на все сессии: мест нет - ждёт. Для серии песен, когда сессий много, а машина одна.
#   bash heavy.sh uv run analyze.py "<папка>"
# Мест - HEAVY_SLOTS (4). Потоков на расчёт - 2, приоритет низкий. Место освобождается вместе с процессом.
set -euo pipefail
D=${HEAVY_DIR:-$HOME/.cache/reaper-song/heavy}; mkdir -p "$D"; t=0
while :; do
  for i in $(seq 1 "${HEAVY_SLOTS:-4}"); do
    exec 9> "$D/$i.lock"
    if flock -n 9; then
      [ "$t" -gt 0 ] && echo "heavy: ждал места $t с" >&2
      export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2 NUMBA_NUM_THREADS=2
      [ "$(nice)" -ge 10 ] || renice -n 10 -p $$ >/dev/null
      "$@" & p=$!; trap 'kill $p 2>/dev/null' INT TERM; wait $p; exit $?
    fi
  done
  sleep 2; t=$((t + 2))
done
