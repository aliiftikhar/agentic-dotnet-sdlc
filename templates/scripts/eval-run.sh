#!/bin/bash
# Harness evals: give real tasks to an agent in a history-free snapshot and score the result.
# See "Evals" in docs/sdlc.md. The projects come from repo-profile.json; models and limits are at the top of scripts/eval_run.py.
#   scripts/eval-run.sh --check [--tasks <ids>]          check the tasks still fit the code (no agent, free)
#   scripts/eval-run.sh --agent claude|codex|copilot [--model <name>] [--effort <level>] [--tasks <ids>] [--ref <ref>] [--keep]
#       [--provider openrouter]   claude only: a model through OpenRouter, key in $OPENROUTER_API_KEY
#       [--plan-model <name>] [--build-model <name>] [--verify-model <name>]   a model per step (default: --model)
#       [--run-id <id>]   continue a run that a usage limit or API outage stopped (exit 75; the id is printed)
# scripts/eval-configs.sh runs several model-per-step configurations in turn and waits out usage limits.
# scripts/eval-report.sh compares results files: a table and SVG charts in evals/results/report/.
# <ids> is a comma-separated list of task ids or set names from evals/sets/ (e.g. --tasks smoke).
# Runs locally only, with the owner's own Claude Code, Codex and Copilot sign-ins. Each task runs in a temporary
# folder with no git remote, deleted afterwards (unless --keep). --ref evaluates a harness branch before merge.
set -u
repo=$(git rev-parse --show-toplevel) || exit 1
exec python3 "$repo/scripts/eval_run.py" "$@"
