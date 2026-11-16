#!/usr/bin/env bash
# Headroom check (prereg/headroom.md): N0 on the 71 main tasks, 3 runs each, task by task, graded
# with SWE-bench only. Resumable: finished runs are skipped. At a Claude usage limit it waits
# 30 minutes and tries again; an image pull or other failure gets three tries, then stops the chain.
# Start from scripts/ as a user service (see README).
set -u
PY=../.venv/bin/python

tasks=$($PY -c "
import sys; sys.path.insert(0, '.')
from common import load_tasks
print('\n'.join(t['instance_id'] for t in load_tasks() if t['split'] == 'main'))")

for t in $tasks; do
  echo "=== [$(date '+%m-%d %H:%M')] $t"
  fails=0
  while true; do
    out=$($PY run.py --split headroom --task "$t" --no-regress --remove-images 2>&1); code=$?
    printf '%s\n' "$out"
    [ $code -eq 0 ] && break
    if printf '%s' "$out" | grep -q "usage limit"; then
      echo "[$(date +%H:%M)] usage limit; waiting 30 min"; sleep 1800
    else
      fails=$((fails + 1))
      [ $fails -ge 3 ] && { echo "run.py failed on $t three times"; exit 1; }
      echo "[$(date +%H:%M)] run.py failed on $t; retrying in 5 min"; sleep 300
    fi
  done
done
echo "=== [$(date '+%m-%d %H:%M')] headroom run complete"
