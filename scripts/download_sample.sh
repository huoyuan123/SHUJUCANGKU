#!/usr/bin/env bash
# 分片并行下载 128MB 淘宝行为数据公开子集（curl + xargs）
set -u
URL="https://www.kaggle.com/api/v1/datasets/download/yijiajia/taobao-userbehavior"
TOTAL=134707448
CHUNK=$((4*1024*1024))
OUT="data/taobao_behavior_sample.zip"
PARTS="data/parts"
mkdir -p "$PARTS"
rm -f "$PARTS"/p*

ranges="$PARTS/ranges.txt"
: > "$ranges"
i=0
s=0
while [ $s -lt $TOTAL ]; do
  e=$((s+CHUNK-1))
  [ $e -ge $TOTAL ] && e=$((TOTAL-1))
  echo "$i $s $e" >> "$ranges"
  i=$((i+1))
  s=$((s+CHUNK))
done
echo "chunks=$i"

export URL PARTS TOTAL
cat "$ranges" | xargs -P 8 -n 3 bash -c '
  idx=$0; s=$1; e=$2
  part="$PARTS/p$(printf %04d $idx)"
  exp=$((e-s+1))
  for t in 1 2 3 4 5; do
    curl -sL --max-time 900 -r "$s-$e" -o "$part" "$URL"
    if [ -f "$part" ] && [ "$(stat -c%s "$part")" -eq "$exp" ]; then exit 0; fi
    sleep 2
  done
  echo "FAIL $idx $s-$e"
  exit 1
'

ok=1
for part in "$PARTS"/p*; do
  exp=$(grep -E "^$(printf %d $((10#${part##*/p}))) " "$ranges" | awk '{print $3-$2+1}')
  if [ "$(stat -c%s "$part" 2>/dev/null || echo 0)" -ne "$exp" ]; then
    echo "bad $part"; ok=0
  fi
done
if [ $ok -ne 1 ]; then echo "存在失败分片"; exit 1; fi

cat "$PARTS"/p* > "$OUT"
echo "done $(stat -c%s "$OUT") bytes"
