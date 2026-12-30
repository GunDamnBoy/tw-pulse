#!/bin/bash
# 累積的歷史放在 state 分支，永遠只有一個提交，程式庫不會越長越大。
set -euo pipefail
cd "$(dirname "$0")/.."
FILES=(data/official.sqlite data/raw site/data/public/index.json)
case "$1" in
load)
  code=0; git ls-remote --exit-code --heads origin state >/dev/null || code=$?
  case $code in
    0) git fetch -q --depth=1 origin state; git show FETCH_HEAD:state.tar.xz | tar xJ; echo "已取回歷史" ;;
    2) tar xJf bootstrap/state.tar.xz; echo "第一次執行，使用隨附的起始資料" ;;
    *) echo "連不上 GitHub，停止，避免用舊資料蓋掉歷史"; exit 1 ;;
  esac
  python3 -c "
import sqlite3; c=sqlite3.connect('data/official.sqlite'); assert c.execute('PRAGMA quick_check').fetchone()[0]=='ok'
print('目前累積', c.execute(\"SELECT COUNT(DISTINCT trade_day) FROM arrival WHERE dataset='quote'\").fetchone()[0], '個交易日')" ;;
save)
  python3 -c "import sqlite3; sqlite3.connect('data/official.sqlite').execute('VACUUM')"
  find data/raw -name '*.gz' -not -path '*/N0*' -not -path '*/W0*' -mtime +13 -delete   # 原檔留兩週，重大訊息與外資類股持股永久留（官方只給最新一天）；取得時間與雜湊永久保留
  tar cJf /tmp/state.tar.xz "${FILES[@]}"
  export GIT_AUTHOR_NAME=twpulse-bot GIT_COMMITTER_NAME=twpulse-bot GIT_AUTHOR_EMAIL=twpulse-bot@users.noreply.github.com GIT_COMMITTER_EMAIL=twpulse-bot@users.noreply.github.com
  blob=$(git hash-object -w /tmp/state.tar.xz)
  tree=$(printf '100644 blob %s\tstate.tar.xz\n' "$blob" | git mktree)
  git push -q --force origin "$(git commit-tree "$tree" -m "歷史 $(date -u +%F)"):refs/heads/state"
  n=$(($(wc -c < /tmp/state.tar.xz) / 1000000)); echo "已存回歷史 ${n} MB"
  if [ "$n" -ge 80 ]; then echo "::warning::歷史檔已 ${n} MB，GitHub 單檔上限是 100 MB，請安排精簡"; fi ;;
esac
