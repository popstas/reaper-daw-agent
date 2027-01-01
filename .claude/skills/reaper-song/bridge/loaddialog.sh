#!/usr/bin/env bash
# Мост молчит (BRIDGE_DOWN), а reaper.exe жив: при загрузке проекта были зажаты Ctrl+Shift, REAPER ждёт ответа в окне
# «Project Load Options» (загрузить с FX offline?). Отвечает «No» только в этом окне, после 30 с простоя пользователя nb.
#   bash bridge/loaddialog.sh     -> pressed No | no dialog | still waiting for idle
set -euo pipefail
DIR=$(cd "$(dirname "$0")" && pwd); . "$DIR/../env.sh"
scp -q "$DIR/loaddialog.ps1" "$DIR/loaddialog-task.ps1" "$HOST:"
ssh -o BatchMode=yes "$HOST" 'powershell -NoProfile -ExecutionPolicy Bypass -File loaddialog-task.ps1 & del loaddialog-task.ps1 loaddialog.ps1 zz-dlg.txt' < /dev/null
