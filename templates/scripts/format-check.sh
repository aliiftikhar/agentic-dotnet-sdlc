#!/bin/bash
# C# format check (see "Build, Test, Verify" in AGENTS.md). Rules are in .editorconfig.
#   scripts/format-check.sh          check what changed on this branch (compared with origin/main)
#   scripts/format-check.sh --all    check everything (CI)
#   scripts/format-check.sh --fix    reformat instead of checking (combine with --all for everything)
# Checks the build targets in repo-profile.json (a solution or project folders). "format" there says whether
# to check whitespace only or everything `dotnet format` covers. EF migrations are excluded (generated, and protected).

set -u
repo=$(git rev-parse --show-toplevel) || exit 1
cd "$repo" || exit 1
profile=$(python3 -I scripts/repo_profile.py --shell) || exit 1
eval "$profile"   # P_... from repo-profile.json

fix=false
all=false
for arg in "$@"; do
  case "$arg" in
    --fix) fix=true ;;
    --all) all=true ;;
    *) echo "Usage: scripts/format-check.sh [--fix] [--all]" >&2; exit 2 ;;
  esac
done

dotnet_bin=$(command -v dotnet || echo /usr/local/share/dotnet/dotnet)

changed=""
if [ "$all" = false ]; then
  base=$(git merge-base HEAD origin/main 2>/dev/null || git merge-base HEAD main 2>/dev/null)
  if [ -z "$base" ]; then
    echo "Format check: can't find origin/main or main to compare against." >&2
    exit 1
  fi
  changed=$( { git diff --name-only --no-renames "$base"; git ls-files --others --exclude-standard; } | grep -E '\.(cs|csproj)$' | sort -u )
fi

targets=()
for i in "${!P_BUILD_TARGETS[@]}"; do
  if [ "$all" = true ]; then targets+=("${P_BUILD_TARGETS[$i]}"); continue; fi
  IFS=$'\t' read -ra folders <<<"${P_BUILD_WHEN[$i]}"
  while read -r file; do
    for folder in "${folders[@]}"; do
      case "$file" in "$folder"*) targets+=("${P_BUILD_TARGETS[$i]}"); break 2 ;; esac
    done
  done <<<"$changed"
done
if [ ${#targets[@]} -eq 0 ]; then
  echo "Format check: no C# projects changed; nothing to check."
  exit 0
fi

command=(format)
[ "$P_FORMAT" = whitespace ] && command+=(whitespace)
exclude=()
[ -n "$P_MIGRATIONS_PROJECT" ] && exclude=(--exclude "$P_MIGRATIONS_PROJECT/$P_MIGRATIONS_FOLDER")
verify=()
[ "$fix" = false ] && verify=(--verify-no-changes)

failed=0
for target in "${targets[@]}"; do
  file=$target
  [ -d "$target" ] && file=$(ls "${target%/}"/*.csproj 2>/dev/null | head -1)
  output=$("$dotnet_bin" "${command[@]}" "$file" ${exclude[@]+"${exclude[@]}"} ${verify[@]+"${verify[@]}"} -v q 2>&1)
  if [ $? -ne 0 ]; then
    failed=1
    { grep -E ' error [A-Z]+[0-9]*:|[Uu]nhandled|error' <<<"$output" || tail -5 <<<"$output"; } \
      | sed -E "s|^$repo/||; s| \[.*\]$||" | sort -u | head -20 >&2
  fi
done

if [ "$failed" -ne 0 ]; then
  if [ "$fix" = true ]; then echo "Format check: dotnet format failed." >&2
  else echo "Format check failed: run scripts/format-check.sh --fix and commit the result." >&2; fi
  exit 1
fi
if [ "$fix" = true ]; then echo "Format check: reformatted ${targets[*]}."; else echo "Format check passed: ${targets[*]}."; fi
