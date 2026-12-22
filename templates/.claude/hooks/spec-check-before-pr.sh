#!/bin/bash
# Claude Code PreToolUse hook for `gh pr create` and `gh pr ready`: runs the spec check first and blocks
# opening the PR, or marking a draft ready, until the branch has a change folder (OpenSpec or plan.md) and every changed file
# is named in its design or tasks. A draft (`gh pr create --draft`) opens without it; `gh pr ready` runs it.
# `if` in settings.json is best-effort and also fires on commands with $VAR, $(...) or pipes,
# so skip unless this Bash call really runs one of them.
input=$(cat)
if grep -q 'gh pr ready' <<<"$input"; then
  grep -q -- '--undo' <<<"$input" && exit 0
  # The no-spec label is the owner's skip (see docs/sdlc.md); on `gh pr ready` it's already on the PR.
  gh pr view --json labels --jq '.labels[].name' 2>/dev/null | grep -qx no-spec && exit 0
elif grep -q 'gh pr create' <<<"$input"; then
  grep -qE -- '--draft|[[:space:]]-d([[:space:]"]|$)' <<<"$input" && exit 0
  # The no-spec label is the owner's skip (see docs/sdlc.md); CI honours it too.
  grep -qE '(--label|-l)[ =]+(\\?["'"'"'])?no-spec' <<<"$input" && exit 0
else
  exit 0
fi
output=$("$CLAUDE_PROJECT_DIR/scripts/spec-check.sh" 2>&1)
if [ $? -ne 0 ]; then
  printf '%s\n\nFix the plan or the change, rerun scripts/spec-check.sh, then open the PR or mark it ready. If the change should skip this, ask the repo owner whether to open the PR with --label no-spec.\n' "$output" >&2
  exit 2
fi
exit 0
