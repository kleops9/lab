#!/usr/bin/env bash
# Main run, task by task: write the task's two artifacts, run and grade its 12 runs, then delete
# its image, so only one task image is on disk at a time. Resumable: finished work is skipped.
# At a Claude usage limit it waits 30 minutes and tries again; any other failure stops the chain.
# Start from scripts/ as a user service (see README).
set -u
PY=../.venv/bin/python

step() {  # run a command; retry after a usage limit; return its status otherwise
  while true; do
    out=$("$@" 2>&1); code=$?
    printf '%s\n' "$out"
    if [ $code -eq 0 ]; then return 0; fi
    if printf '%s' "$out" | grep -q "usage limit"; then
      echo "[$(date +%H:%M)] usage limit; waiting 30 min"; sleep 1800
    else
      return $code
    fi
  done
}

tasks=$($PY -c "
import sys; sys.path.insert(0, '.')
from common import load_tasks
print('\n'.join(t['instance_id'] for t in load_tasks() if t['split'] == 'main'))")

for t in $tasks; do
  echo "=== [$(date '+%m-%d %H:%M')] $t"
  # twice: the second call is a no-op unless the tests artifact came out empty (one fresh attempt)
  for i in 1 2; do
    step $PY make_artifacts.py --split main --task "$t" || { echo "make_artifacts failed on $t"; exit 1; }
  done
  state=$($PY -c "
import sys; sys.path.insert(0, '.')
from run import artifacts_ready, tests_dir
from common import read_json
m = read_json(tests_dir('$t') / 'meta.json') or {}
if artifacts_ready('$t', 'ST'): print('ready')
elif m.get('status') == 'no_tests' and m.get('attempt', 1) >= 2: print('dropped')
else: print('not_ready')")
  if [ "$state" = dropped ]; then
    echo "DROPPED $t: tests artifact empty after two attempts (pre-registration §3)"; continue
  elif [ "$state" != ready ]; then
    echo "artifacts for $t not usable; see artifacts/$t/*/meta.json"; exit 1
  fi
  step $PY run.py --split main --task "$t" --remove-images || { echo "run.py failed on $t"; exit 1; }
done
echo "=== [$(date '+%m-%d %H:%M')] main run complete"
