#!/bin/bash
# 退出碼對應：0／10 發布；20 資料異常，不存也不發布；30 來源沒到齊或異常行情已回復；成功來源仍保存。
cd "$(dirname "$0")/.."; OUT="${GITHUB_OUTPUT:-/dev/stdout}"
python3 -m twpulse daily --public; code=$?
alarm=; save=no; deploy=no
case $code in
  0|10) save=yes; rm -rf _site
        if python3 -m twpulse bundle _site && msg=$(python3 ops/check_site.py _site); then deploy=yes; echo "$msg"; else echo "$msg"; alarm="網站檢查沒過，保留上次版本：$(echo "$msg" | tail -1)"; fi ;;
  20) alarm="資料異常，沒有發布，保留上次版本" ;;
  30) save=yes
      if [ -n "$SLOT" ] && [ "$SLOT" != "21 0 * * 2-6" ]; then echo "這次來源還沒到齊，下個時段再抓"; else alarm="官方來源沒有到齊，保留上次版本"; fi ;;
  *)  alarm="程式錯誤，退出碼 $code" ;;
esac
if [[ "$code" == 0 || "$code" == 10 || "$code" == 30 ]]; then
  if health_msg=$(python3 ops/check_status.py "${SLOT:-}"); then
    if [ -n "$health_msg" ]; then alarm="${alarm:+$alarm；}$health_msg"; fi
  else
    alarm="${alarm:+$alarm；}無法讀取來源健康狀態，請檢查執行紀錄"
  fi
fi
{ echo "save=$save"; echo "deploy=$deploy"; echo "alarm=$alarm"; } >> "$OUT"
