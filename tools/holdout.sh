#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
exe="${1:-.upstream/ns3/build/scratch/ns3.46-nrsched}"
out="${2:-build/v11}"
jobs="${JOBS:-4}"
mkdir -p "$out"
guard="$(mktemp)"
trap 'rm -f "$guard"' EXIT
"${CXX:-c++}" -std=c++17 -Wall -Wextra -Werror -Isrc tests/guard.cc -o "$guard"
"$guard"
python -m unittest discover -s tests -v
python tools/integration.py "$exe" "$out/native-checks.json"
python tools/campaign.py "$exe" "$out/nlos" --loads 3,6,10,16 --seeds 701,702,703,704,705,706,707,708 --edges 220,300,360 --burst 28 --deadline 10 --condition NLOS --modes RR,PF,Qos,AgePf,CostPf --jobs "$jobs"
python tools/campaign.py "$exe" "$out/los" --loads 6,10,16 --seeds 801,802,803,804,805,806 --edges 360 --burst 28 --deadline 5 --modes RR,PF,Qos,AgePf,CostPf --jobs "$jobs"
for case in los nlos; do
  python tools/report.py "$out/$case/summary.json" "$out/$case/report.html"
  python tools/compare.py "$out/$case/runs.json" >"$out/$case/paired.json"
  python - "$out/$case/runs.json" <<'PY'
import gzip, sys
from pathlib import Path
p=Path(sys.argv[1])
p.with_suffix('.json.gz').write_bytes(gzip.compress(p.read_bytes(), mtime=0))
p.unlink()
PY
done

python tools/preview.py "$out/nlos/summary.json" "$out/preview.svg"
