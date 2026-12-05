#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
method=${1:?method}
mode=${2:?mode}
extra=${3:?extra}
label=${4:?label}
[[ $method == DISK || $method == PIMD ]]
[[ $label =~ ^[A-Za-z0-9_-]+$ && $extra =~ ^[0-9]+$ ]]
[[ $mode == toy && $extra -ge 1 && $extra -le 50 ||
   $mode == dfn && $extra -ge 1 && $extra -le 10 ]]
export BATTERY_METHOD="$method" BATTERY_MODE="$mode" BATTERY_EXTRA="$extra"
export BATTERY_OUTPUT="$PWD/raw/extended-validation/$label"
mkdir -p raw/extended-validation
mkdir "$BATTERY_OUTPUT"
/home/wang/miniconda3/envs/kitty/bin/python -B scripts/platemo_initial.py "$BATTERY_OUTPUT"
here="$PWD/environment/octave-debs/root/usr"
export OCTAVE_HOME="$here"
export LD_LIBRARY_PATH="$here/lib:$here/lib/x86_64-linux-gnu:$here/lib/x86_64-linux-gnu/octave/5.2.0:$here/lib/x86_64-linux-gnu/lapack"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export OCTAVE_HISTFILE=/dev/null
nice -n 10 "$here/bin/octave-cli" --no-init-file --no-site-file --quiet \
    --eval "addpath('$PWD/scripts/platemo_compat'); run_platemo_validation" 2>&1 |
    tee "$BATTERY_OUTPUT/octave.log"
