#!/bin/bash
# v0.3 validation run (PROTOCOL A5/A6): frozen v0.3.0 --abstract-only on the 360 papers, first vs pinned latest, fresh cache.
set -u
cd /home/claude/drift/preprint-drift
test -z "$(git status --porcelain -- src)" || { echo "tool src not clean; refusing"; exit 9; }
R=/home/claude/drift/v03_validation/run; C=/home/claude/drift/v03_validation/cache
mkdir -p $R/reports_v03 $C
echo "commit $(git rev-parse HEAD) version $(preprint-drift --version 2>&1) start $(date -u +%FT%TZ)" >> $R/run_meta.txt
tail -n +2 /home/claude/drift/v03_validation/private/sample.csv | python3 -c "
import csv,sys
for r in csv.reader(sys.stdin): print(r[0], r[2])" | while read id latest; do
  out=$R/reports_v03/${id//\//_}.json
  [ -s "$out" ] && continue
  preprint-drift "$id" --from 1 --to "$latest" --abstract-only --cache-dir $C --json "$out" --quiet >/dev/null 2>>$R/errors_v03.log
  echo "$id $latest exit=$?" >> $R/exits_v03.log
done
echo "end $(date -u +%FT%TZ)" >> $R/run_meta.txt
echo DONE >> $R/exits_v03.log
