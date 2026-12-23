#!/bin/bash
# Claude Code PreToolUse hook for file edits: blocks changes to the test files a bug fix recorded in
# an active change folder's failing-test.md (see "Bug fixes" in docs/sdlc.md). The test proves
# the bug, so the fix goes in production code. Bash edits aren't seen here; scripts/spec-check.sh catches those.
input=$(cat)
file=$(grep -oE '"file_path" *: *"[^"]*"' <<<"$input" | head -1 | sed -E 's/.*: *"([^"]*)"/\1/')
[ -z "$file" ] && exit 0
file=${file#"$CLAUDE_PROJECT_DIR"/}

# A record that is already on main belongs to a bug fix that was merged: its tests may change again.
base=$(git -C "$CLAUDE_PROJECT_DIR" merge-base HEAD origin/main 2>/dev/null || git -C "$CLAUDE_PROJECT_DIR" merge-base HEAD main 2>/dev/null)

changes_dir=$(sed -nE 's/^CHANGES_DIR=([^ ]*).*/\1/p' "$CLAUDE_PROJECT_DIR/scripts/change-layout.sh" | head -1)
for record in "$CLAUDE_PROJECT_DIR/${changes_dir:-openspec/changes}"/*/failing-test.md; do
  [ -f "$record" ] || continue
  [ -n "$base" ] && git -C "$CLAUDE_PROJECT_DIR" cat-file -e "$base:${record#"$CLAUDE_PROJECT_DIR"/}" 2>/dev/null && continue
  locked=$(awk '/^Test files:/{on=1; next} on && /^- `/{print; next} on && NF{on=0}' "$record" \
    | sed -E 's/^- `([^`]*)`.*/\1/')
  while read -r path; do
    if [ -n "$path" ] && [ "$file" = "$path" ]; then
      echo "Blocked: $path is the failing test recorded in ${record#"$CLAUDE_PROJECT_DIR"/}. It proves the bug, so make the fix in production code without changing it. If the test itself is wrong, stop and ask the repo owner." >&2
      exit 2
    fi
  done <<<"$locked"
done
exit 0
