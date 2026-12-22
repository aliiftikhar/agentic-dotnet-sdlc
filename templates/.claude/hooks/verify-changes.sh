#!/bin/bash
# Claude Code Stop hook: before Claude finishes a turn, build the projects it changed,
# run the unit tests, check C# formatting (scripts/format-check.sh) and, when the model or migrations
# changed, check migrations came from the EF tool (scripts/migration-check.sh). On failure it blocks once (exit 2) and hands the errors back
# to Claude to fix; it never blocks twice in a row, so it can't loop.

# What to build, test and check comes from repo-profile.json.

input=$(cat)
repo=$(git rev-parse --show-toplevel 2>/dev/null) || exit 0
cd "$repo" || exit 0
if ! profile=$(python3 -I scripts/repo_profile.py --shell 2>&1); then
  printf 'The build and tests were not run: %s\n' "$profile" >&2
  grep -qE '"stop_hook_active" *: *true' <<<"$input" && exit 0
  exit 2
fi
eval "$profile"   # P_... from repo-profile.json

dotnet_bin=$(command -v dotnet || echo /usr/local/share/dotnet/dotnet)
[ -x "$dotnet_bin" ] || exit 0

base=$(git merge-base HEAD origin/main 2>/dev/null || git merge-base HEAD main 2>/dev/null)
if [ -z "$base" ]; then
  printf '{"systemMessage": "Verify hook: no main branch to compare against, so the build and tests were not run."}\n'
  exit 0
fi

# --no-renames lists both the old and new path of a moved file, so both projects get built
changed=$( { git diff --name-only --no-renames "$base"; git ls-files --others --exclude-standard; } \
  | grep -E '\.(cs|razor|cshtml|csproj|props|targets)$' | sort -u )
[ -z "$changed" ] && exit 0

# Skip when nothing has changed since the last successful check
state=$( { git diff --no-renames "$base"; git ls-files --others --exclude-standard -z; \
  git ls-files --others --exclude-standard -z | xargs -0 cat 2>/dev/null; } | shasum | cut -d' ' -f1 )
stamp="$(git rev-parse --git-dir)/claude-verify-ok"
[ -f "$stamp" ] && [ "$(cat "$stamp")" = "$state" ] && exit 0

# touches <path prefix>...: some changed file is under one of them
touches() {
  local file prefix
  while read -r file; do
    for prefix in "$@"; do
      case "$file" in "$prefix"*) return 0 ;; esac
    done
  done <<<"$changed"
  return 1
}

builds=()
for i in "${!P_BUILD_TARGETS[@]}"; do
  IFS=$'\t' read -ra paths <<<"${P_BUILD_WHEN[$i]}"
  touches "${paths[@]}" && builds+=("${P_BUILD_TARGETS[$i]}")
done
# Shared build files (Directory.Build.props and the like) can break any of them.
grep -qE '^[^/]+\.(props|targets)$' <<<"$changed" && builds=("${P_BUILD_TARGETS[@]}")

failures=""
for project in ${builds[@]+"${builds[@]}"}; do
  output=$("$dotnet_bin" build "$project" 2>&1) || failures+="Build failed: $project
$(grep -E ' error [A-Z]+[0-9]+' <<<"$output" | sed 's/ \[.*\]$//' | sort -u | head -15)

"
done

UNIT_TEST_PROJECT=$P_UNIT_TESTS
if [ ${#builds[@]} -gt 0 ]; then
  output=$("$dotnet_bin" build "$UNIT_TEST_PROJECT" 2>&1)
  if [ $? -ne 0 ]; then
    failures+="Build failed: $UNIT_TEST_PROJECT
$(grep -E ' error [A-Z]+[0-9]+' <<<"$output" | sed 's/ \[.*\]$//' | sort -u | head -15)

"
  else
    output=$("$dotnet_bin" test "$UNIT_TEST_PROJECT" --no-build 2>&1) || failures+="Unit tests failed:
$(grep -E '^\s*Failed |Failed!' <<<"$output" | head -15)

"
  fi
fi

output=$("$repo/scripts/format-check.sh" 2>&1) || failures+="Formatting (run scripts/format-check.sh --fix):
$output

"

if [ -x scripts/migration-check.sh ] && [ -n "$P_MIGRATIONS_PROJECT" ] && touches "${P_MODEL_PATHS[@]}" "$P_MIGRATIONS_PROJECT/$P_MIGRATIONS_FOLDER/"; then
  output=$("$repo/scripts/migration-check.sh" 2>&1) || failures+="$output

"
fi

if [ -z "$failures" ]; then
  echo "$state" > "$stamp"
  exit 0
fi

if grep -qE '"stop_hook_active" *: *true' <<<"$input"; then
  # Already blocked once this turn: tell the user instead of blocking again
  printf '{"systemMessage": "Verify hook: build, unit tests, format or migration check still failing after one fix attempt."}\n'
  exit 0
fi

printf 'The build, unit tests, format or migration check fail for the changes you made. Fix these before finishing:\n\n%s' "$failures" >&2
exit 2
