#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
exe="${1:-.upstream/ns3/build/scratch/ns3.46-nrsched}"
out="${2:-build/results}"
jobs="${JOBS:-4}"
python -m unittest discover -s tests -v
mkdir -p "$out"
python tools/integration.py "$exe" "$out/native-checks.json"
python tools/campaign.py "$exe" "$out/light" --loads 1,6,16 --jobs "$jobs"
python tools/campaign.py "$exe" "$out/tight" --loads 6,10,16 --seeds 201,202,203,204,205 --edges 360 --burst 28 --deadline 5 --jobs "$jobs"
python tools/campaign.py "$exe" "$out/shadow" --loads 3,6,10,16 --seeds 301,302,303,304,305,306,307,308 --edges 220,360 --burst 28 --deadline 10 --condition NLOS --jobs "$jobs"
for case in light tight shadow; do
  python tools/report.py "$out/$case/summary.json" "$out/$case/report.html"
  python tools/compare.py "$out/$case/runs.json" >"$out/$case/paired.json"
done
