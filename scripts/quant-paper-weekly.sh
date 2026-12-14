#!/bin/sh
# Weekly paper-trading run: refresh data, fill pending signals, record new ones.
# Installed by scripts/quant-paper-weekly.plist (see README "量化模块").
set -eu
cd "$(dirname "$0")/.."
mkdir -p "$HOME/Library/Logs"
{
  echo "=== $(date '+%Y-%m-%d %H:%M:%S') ==="
  .venv/bin/finance-lab quant paper run
} >> "$HOME/Library/Logs/finance-lab-quant-paper.log" 2>&1
