#!/usr/bin/env bash
# Install the compiler, CMake, Ninja and Python before running this script.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
work="${1:-$root/.upstream}"
jobs="${JOBS:-4}"
mkdir -p "$work"
work="$(cd "$work" && pwd)"
ns="$work/ns3"
if [[ ! -d "$ns/.git" ]]; then
  git clone --depth 1 -b ns-3.46 https://github.com/nsnam/ns-3-dev-git.git "$ns"
fi
nr="$ns/contrib/nr"
if [[ ! -d "$nr/.git" ]]; then
  git clone --depth 1 -b v4.1.1 https://gitlab.com/cttc-lena/nr.git "$nr"
fi
[[ "$(git -C "$ns" rev-parse HEAD)" == ea50b72ab79b1ec5912c66d5b384effa829f18bc ]]
[[ "$(git -C "$nr" rev-parse HEAD)" == f29ebd33450c49af934ea5dde8606f855c22c2a6 ]]
cp "$root/src/nrsched.cc" "$root/src/age-guard.h" "$ns/scratch/"
cd "$ns"
./ns3 configure --enable-modules=nr,applications,flow-monitor --enable-examples --disable-tests --build-profile=release
./ns3 build nrsched cttc-nr-multi-flow-qos-sched -j "$jobs"
printf '\nCandidate binary: %s/build/scratch/ns3.46-nrsched\n' "$ns"
