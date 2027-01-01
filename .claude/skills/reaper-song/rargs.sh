# Временные правки render.sh и macrender.sh: один разбор и одна Lua-таблица A. Подключать: . "$DIR/rargs.sh"
#   redit --опция значение   запомнить правку (код 1 - это не правка)
#   redit_lua                строки table.insert(A.<список>, ...) для temp.lua; A = {solo = {}, ..., itemvol = {}}
solo=() mute=() bypass=() addfx=() copyfx=() set=() vol=() itemvol=()
q() { printf '[==[%s]==]' "$1"; }
redit() {
  case $1 in
    --solo) solo+=("$2");; --mute) mute+=("$2");; --bypass) bypass+=("$2");; --addfx) addfx+=("$2");;
    --copyfx) copyfx+=("$2");; --set) set+=("$2");; --vol) vol+=("$2");; --itemvol) itemvol+=("$2");;
    *) return 1;;
  esac
}
redit_lua() {
  local s t r f pv src
  for s in "${solo[@]+"${solo[@]}"}"; do echo "table.insert(A.solo, $(q "$s"))"; done
  for s in "${mute[@]+"${mute[@]}"}"; do echo "table.insert(A.mute, {$(q "${s%%=*}"), ${s#*=}})"; done
  for s in "${bypass[@]+"${bypass[@]}"}"; do echo "table.insert(A.bypass, {$(q "${s%%:*}"), $(q "${s#*:}")})"; done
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
}
