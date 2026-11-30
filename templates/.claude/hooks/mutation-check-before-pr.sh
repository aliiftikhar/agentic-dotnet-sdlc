#!/bin/bash
# Claude Code PreToolUse hook for `gh pr create` and `gh pr ready`: runs the mutation check first and
# blocks opening the PR, or marking a draft ready, until every mutant in changed UseCases/Services/Models
# code is killed. A draft (`gh pr create --draft`) opens without it; `gh pr ready` runs it.
# `if` in settings.json is best-effort and also fires on commands with $VAR, $(...) or pipes,
# so skip unless this Bash call really runs one of them.
input=$(cat)
if grep -q 'gh pr ready' <<<"$input"; then
  grep -q -- '--undo' <<<"$input" && exit 0
elif grep -q 'gh pr create' <<<"$input"; then
  grep -qE -- '--draft|[[:space:]]-d([[:space:]"]|$)' <<<"$input" && exit 0
else
  exit 0
fi
output=$("$CLAUDE_PROJECT_DIR/scripts/mutation-check.sh" 2>&1)
if [ $? -ne 0 ]; then
  printf '%s\n\nFix the tests, rerun scripts/mutation-check.sh, then open the PR or mark it ready.\n' "$output" >&2
  exit 2
fi
exit 0
