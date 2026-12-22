#!/bin/bash
# Mutation check for code changed on this branch (compared with origin/main or main).
# Runs Stryker.NET only on changed files in the folders under "mutation" in repo-profile.json. Files matching
# mutation.skip (e.g. repository classes) are left out: integration tests cover them, and Stryker runs the unit tests.
# Passes when every mutant in that changed code is killed: 0 survived and 0 uncovered. Not counted: mutants
# of a property's default value (`{ get; set; } = string.Empty;`, `= [];`, `= new();`), which no test can usefully
# catch, and log calls (ignore-methods in stryker-config.json).
# Required before opening a PR that touches those folders (see docs/sdlc.md).

# Usage: scripts/mutation-check.sh [file ...]
#   With files (paths from the repo root), checks only those of the changed files: quicker while fixing
#   survivors. The full check (no arguments) is what the PR needs, and the hook runs it.

set -u
repo=$(git rev-parse --show-toplevel) || exit 1
cd "$repo" || exit 1
profile=$(python3 -I scripts/repo_profile.py --shell) || exit 1
eval "$profile"   # P_... from repo-profile.json
SOURCE_PROJECT=$P_MUTATION_PROJECT
UNIT_TEST_PROJECT=$P_UNIT_TESTS   # holds stryker-config.json
if [ -z "$SOURCE_PROJECT" ]; then
  echo "Mutation check: repo-profile.json has no \"mutation\" section, so there is nothing to say which code to check." >&2
  exit 1
fi
dotnet_bin=$(command -v dotnet || echo /usr/local/share/dotnet/dotnet)

base=$(git merge-base HEAD origin/main 2>/dev/null || git merge-base HEAD main 2>/dev/null)
if [ -z "$base" ]; then
  echo "Mutation check: can't find origin/main or main to compare against, so changed files are unknown." >&2
  exit 1
fi

in_scope() {
  local pattern folder
  case "$1" in *.cs) ;; *) return 1 ;; esac
  for pattern in ${P_MUTATION_SKIP[@]+"${P_MUTATION_SKIP[@]}"}; do
    case "$1" in $pattern) return 1 ;; esac
  done
  for folder in "${P_MUTATION_FOLDERS[@]}"; do
    case "$1" in "$SOURCE_PROJECT/${folder%/}/"*) return 0 ;; esac
  done
  return 1
}
changed=$( { git diff --name-only --no-renames "$base"; git ls-files --others --exclude-standard; } \
  | sort -u | while read -r file; do in_scope "$file" && [ -f "$file" ] && echo "$file"; done )
# Whitespace-only changes (e.g. from scripts/format-check.sh --fix) change no behaviour, so they're skipped.
changed=$(while read -r file; do
  [ -z "$file" ] && continue
  if git ls-files --error-unmatch "$file" >/dev/null 2>&1 && git cat-file -e "$base:$file" 2>/dev/null \
    && git diff --quiet -w --ignore-blank-lines "$base" -- "$file"; then continue; fi
  echo "$file"
done <<<"$changed")
if [ $# -gt 0 ] && [ -n "$changed" ]; then
  wanted=$(printf '%s\n' "$@" | sed 's#^\./##')
  others=$(grep -vxF -f <(printf '%s\n' "$changed") <<<"$wanted")
  [ -n "$others" ] && printf 'Mutation check: not changed code in scope, skipped:\n%s\n' "$(sed 's/^/  /' <<<"$others")"
  changed=$(grep -xF -f <(printf '%s\n' "$wanted") <<<"$changed")
  if [ -z "$changed" ]; then
    echo "Mutation check: none of the files given are changed code in scope; nothing was checked." >&2
    exit 1
  fi
  echo "Mutation check: only the files given; run it with no arguments before the PR."
  partial=1
fi
if [ -z "$changed" ]; then
  echo "Mutation check: no changes in $SOURCE_PROJECT (${P_MUTATION_FOLDERS[*]}) apart from whitespace and skipped files; nothing to check."
  exit 0
fi

echo "Mutation check: running Stryker on changed code in:"
sed 's/^/  /' <<<"$changed"

mutate_args=()
while read -r file; do mutate_args+=(--mutate "${file#"$SOURCE_PROJECT"/}"); done <<<"$changed"

cd "$UNIT_TEST_PROJECT" || exit 1
"$dotnet_bin" tool restore >/dev/null || exit 1
rm -rf StrykerOutput
"$dotnet_bin" stryker "${mutate_args[@]}" --reporter json --reporter cleartext > StrykerOutput.log 2>&1
status=$?
report=$(ls -t StrykerOutput/*/reports/mutation-report.json 2>/dev/null | head -1)
if [ $status -ne 0 ] || [ -z "$report" ]; then
  echo "Mutation check: Stryker failed. See $UNIT_TEST_PROJECT/StrykerOutput.log" >&2
  exit 1
fi

python3 -I - "$report" "$SOURCE_PROJECT" "${partial:-0}" <<'EOF'
import json, re, sys
# A property's default value: mutating it changes what a new object starts with, which no test can usefully pin.
default_value = re.compile(r"\{\s*get;\s*(set|init);\s*\}\s*=\s*(string\.Empty|\"\"|\[\]|new\(\)|null!?)\s*;")
report = json.load(open(sys.argv[1]))
project = sys.argv[2]
tested = 0
problems = []
for path, data in report["files"].items():
    lines = data["source"].splitlines()
    for m in data["mutants"]:
        line = m["location"]["start"]["line"]
        original = lines[line - 1].strip() if line <= len(lines) else ""
        if default_value.search(original):
            continue
        if m["status"] in ("Killed", "Timeout", "Survived", "NoCoverage"):
            tested += 1
        if m["status"] in ("Survived", "NoCoverage"):
            problems.append(f'  {path.split(project + "/")[-1]}:{line} [{m["status"]}] {m["mutatorName"]}: '
                            f'"{original}"  ->  {m.get("replacement", "").strip()}')
if problems:
    print(f"Mutation check FAILED: {len(problems)} of {tested} mutants in changed code were not caught by any test.")
    print("Add or strengthen tests (existing ones too) so each change below makes a test fail:")
    print("\n".join(problems))
    sys.exit(1)
if sys.argv[3] == "1":
    print(f"Partial mutation check passed for the files given: {tested} mutants, 0 survived, 0 uncovered. "
          "Not a PR result: run scripts/mutation-check.sh with no arguments.")
else:
    print(f"Mutation check passed: {tested} mutants in changed code, 0 survived, 0 uncovered.")
EOF
