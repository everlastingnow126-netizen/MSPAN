#!/bin/bash
# 从 Zenodo 下载 MetaVision3D 公开数据(记录 14212427)
# 该网络环境下 zenodo.org 被本地 DNS 污染,需先通过 DoH 解析真实 IP 再用 --resolve 直连
set -u
cd "$(dirname "$0")/.."
mkdir -p data/raw
LOG=data/raw/download.log
echo "=== download start $(date) ===" >> "$LOG"

ZENODO_IPS="188.185.42.113 137.138.121.78 188.185.45.63 188.185.51.60 188.185.40.132 188.185.47.192"

pick_ip() {
  for ip in $ZENODO_IPS; do
    code=$(curl -sS --max-time 20 --resolve "zenodo.org:443:$ip" -r 0-1023 -o /dev/null -w "%{http_code}" \
      "https://zenodo.org/api/records/14212427/files/wt2.zip/content" 2>/dev/null || echo 000)
    if [ "$code" = "206" ] || [ "$code" = "200" ]; then
      echo "$ip"; return 0
    fi
  done
  # 全部失败则重新通过 DoH 解析
  curl -sS --max-time 15 "https://dns.alidns.com/resolve?name=zenodo.org&type=A" 2>/dev/null \
    | grep -o '"data":"[0-9.]*"' | cut -d'"' -f4 | head -1
}

IP=$(pick_ip)
if [ -z "${IP:-}" ]; then echo "no reachable zenodo ip" >> "$LOG"; exit 1; fi
echo "using zenodo ip: $IP" >> "$LOG"

FILES="wt2.zip wt.zip 5x.zip gaa.zip"
for f in $FILES; do
  url="https://zenodo.org/api/records/14212427/files/$f/content"
  for attempt in 1 2 3 4 5 6 7 8; do
    echo "[$(date)] $f attempt $attempt" >> "$LOG"
    curl -sS --resolve "zenodo.org:443:$IP" -C - --retry 3 --retry-delay 5 \
      --connect-timeout 30 --speed-time 60 --speed-limit 1000 \
      -o "data/raw/$f" "$url" && break
    sleep 10
    IP=$(pick_ip)
    [ -z "${IP:-}" ] && { echo "lost all ips" >> "$LOG"; exit 1; }
    echo "switched to ip: $IP" >> "$LOG"
  done
done
echo "=== download done $(date) ===" >> "$LOG"
ls -la data/raw >> "$LOG"
