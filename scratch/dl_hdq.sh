#!/bin/bash
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
mkdir -p scratch/staging_hdq
while IFS=$'\t' read -r url out; do
  [ -s "$out" ] && continue
  curl -sS -L --retry 2 --max-time 60 -A "$UA" -o "$out" "$url" || true
  sleep 0.2
done < scratch/hdq_dl.tsv
echo DONE
