#!/bin/bash
# Protected-paths check for this branch (compared with origin/main). See "Branches, pull requests and protected paths" in docs/sdlc.md.
# Agents change these paths only when the repo owner asked; the owner approves the PR with the
# `protected-ok` label, which makes CI skip this check.
# The list below is the kit's own; the project adds its own paths under "protected" in repo-profile.json,
# and the migrations folder is always included. Keep the "ask" rules in .claude/settings.json the same
# (the migrations folder is a "deny" rule there: migrations come only from `dotnet ef migrations add`).
# kit:if speckit
# The rules there name the folders in .specify/, not all of it: the skills write .specify/feature.json, the
# git-ignored note of which change is being worked on.
# kit:end
# Entries are shell patterns matched against the start of each changed path.
# A new or changed NuGet package (PackageReference in a .csproj, PackageVersion in a .props file) needs it too.
protected=(
  .github/
  .githooks/
  .claude/
  .codex/
  .agents/
# kit:if speckit
  .specify/
# kit:end
  scripts/
  .config/dotnet-tools.json
  dotnet-tools.json
  global.json
  .editorconfig
  Directory.Build.props
  Directory.Packages.props
  repo-profile.json
  docs/sdlc.md
)

set -u
repo=$(git rev-parse --show-toplevel) || exit 1
cd "$repo" || exit 1
profile=$(python3 -I scripts/repo_profile.py --shell) || exit 1
eval "$profile"   # P_... from repo-profile.json
protected+=(${P_PROTECTED[@]+"${P_PROTECTED[@]}"})
[ -n "$P_MIGRATIONS_PROJECT" ] && protected+=("$P_MIGRATIONS_PROJECT/$P_MIGRATIONS_FOLDER/")

base=$(git merge-base HEAD origin/main 2>/dev/null || git merge-base HEAD main 2>/dev/null)
if [ -z "$base" ]; then
  echo "Protected-paths check: can't find origin/main or main to compare against." >&2
  exit 1
fi

changed=$( { git diff --name-only --no-renames "$base"; git ls-files --others --exclude-standard; } | sort -u )

is_protected() {
  local path
  for path in "${protected[@]}"; do
    case "$1" in
      $path*) return 0 ;;   # unquoted: entries are patterns
    esac
  done
  return 1
}

hits=$(while read -r file; do
  [ -n "$file" ] && is_protected "$file" && echo "$file"
done <<<"$changed")

# New or changed packages: added lines naming one in the .csproj and .props diff (committed or not).
packages=$( { git diff --no-renames -U0 "$base" -- '*.csproj' '*.props'
              git ls-files --others --exclude-standard -- '*.csproj' '*.props' | while read -r f; do sed 's/^/+/' "$f"; done
            } | grep -E '^\+[^+]*<(PackageReference|PackageVersion|GlobalPackageReference) ' | sed 's/^+[[:space:]]*//' )
if [ -n "$packages" ]; then
  hits=$(printf '%s\n%s' "$hits" "$(sed 's/^/package: /' <<<"$packages")" | sed '/^$/d')
fi

if [ -n "$hits" ]; then
  echo "Protected-paths check failed: this branch changes files that need the repo owner's approval:" >&2
  sed 's/^/  /' <<<"$hits" >&2
  echo "If the owner asked for this change, they approve it by adding the protected-ok label to the PR. Agents never add it." >&2
  exit 1
fi
echo "Protected-paths check: no protected files changed."
