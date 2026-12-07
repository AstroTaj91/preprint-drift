#!/bin/bash
# E1: run the frozen preprint-drift (tag v0.1.0-eval) on every sampled paper, first vs pinned latest version.
set -u
cd /home/claude/drift/preprint-drift
test -z "$(git status --porcelain)" || { echo "tool tree not clean; refusing"; exit 9; }
echo "commit $(git rev-parse HEAD) tag $(git describe --tags)" > /home/claude/drift/e1/run_meta.txt
tail -n +2 /home/claude/drift/eval/sample.csv | python3 -c "
import csv,sys
for r in csv.reader(sys.stdin): print(r[0], r[2])" | while read id latest; do
  out=/home/claude/drift/e1/reports/${id//\//_}.json
  [ -s "$out" ] && continue
  preprint-drift "$id" --from 1 --to "$latest" --json "$out" --quiet >/dev/null 2>>/home/claude/drift/e1/errors.log
  echo "$id $latest exit=$?" >> /home/claude/drift/e1/exits.log
done
echo DONE >> /home/claude/drift/e1/exits.log
