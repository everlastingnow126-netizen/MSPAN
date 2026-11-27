#!/bin/bash
# 批量构建 wt / 5x / gaa 三个样本(解压 → 重建 → 配准 → 聚合)
set -u
cd "$(dirname "$0")/.."
PY=.venv/Scripts/python.exe

for s in wt 5x gaa; do
  echo "========== $s =========="
  if [ ! -d "data/raw/$s" ]; then
    unzip -o -q "data/raw/$s.zip" -d data/raw/ && echo "解压完成"
  fi
  $PY src/rebuild_volumes.py "$s" || { echo "rebuild $s 失败"; continue; }
  $PY src/register_ccf.py "$s" lipid || { echo "register $s 失败"; continue; }
  $PY src/aggregate.py "$s" || { echo "aggregate $s 失败"; continue; }
done
echo "ALL_SAMPLES_DONE"
