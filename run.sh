#!/usr/bin/env bash
# Run subtitles.py with the given arguments, show its output, and save it
# (errors included) to data/intermediate/run.log, replaced on each run.
#
# Example: bash run.sh list data/game/02082.img
set -o pipefail

project_folder="$(cd "$(dirname "$0")" && pwd)"
log_file="$project_folder/data/intermediate/run.log"
mkdir -p "$(dirname "$log_file")"

python3 "$project_folder/subtitles.py" "$@" 2>&1 | tee "$log_file"
