#!/usr/bin/env bash
# Model comparison report from harness eval results: a table and SVG charts in evals/results/report/.
#   scripts/eval-report.sh evals/results/<run-a>.jsonl evals/results/<run-b>.jsonl ...
#   scripts/eval-report.sh --out /tmp/report evals/results/*.jsonl
set -u
repo=$(git rev-parse --show-toplevel) || exit 1
exec python3 "$repo/scripts/eval_report.py" "$@"
