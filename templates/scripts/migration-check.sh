#!/bin/bash
# Migration check for this branch (compared with origin/main). See "Database Migrations" in docs/sdlc.md.
# Migrations come only from `dotnet ef migrations add`; nobody writes or edits them by hand. This fails when:
#   1. a migration already on main is changed or deleted (only the model snapshot may change, with a new one);
#   2. the branch adds more than one migration;
#   3. the model has changes no migration covers (`dotnet ef migrations has-pending-model-changes`);
#   4. the new migration or the snapshot differs from what the tool generates: the migration is removed, the
#      snapshot restored from the merge base, and `dotnet ef migrations add` rerun with the same name.
# The files are put back afterwards. Needs no database. Usage: scripts/migration-check.sh

# The projects and the migrations folder come from "migrations" in repo-profile.json.

set -u
repo=$(git rev-parse --show-toplevel) || exit 1
cd "$repo" || exit 1
profile=$(python3 -I scripts/repo_profile.py --shell) || exit 1
eval "$profile"   # P_... from repo-profile.json
PROJECT=$P_MIGRATIONS_PROJECT
if [ -z "$PROJECT" ]; then
  echo "Migration check: repo-profile.json has no \"migrations\" section." >&2
  exit 1
fi
ef_args=(--project "$PROJECT" --startup-project "$P_MIGRATIONS_STARTUP")
# Settings the app needs at design time, such as a connection string that is never used; the environment wins.
for setting in ${P_MIGRATIONS_ENV[@]+"${P_MIGRATIONS_ENV[@]}"}; do
  name=${setting%%=*}
  [ -n "${!name:-}" ] || export "$setting"
done

dir=$PROJECT/$P_MIGRATIONS_FOLDER
# The model snapshot the tool keeps (<DbContext>ModelSnapshot.cs), on this branch or on main.
snapshot=$( { ls "$dir"/*ModelSnapshot.cs 2>/dev/null; git ls-tree --name-only origin/main -- "$dir/" 2>/dev/null | grep 'ModelSnapshot\.cs$'; } | head -1)
snapshot=${snapshot:-$dir/ModelSnapshot.cs}
dotnet_bin=$(command -v dotnet || echo /usr/local/share/dotnet/dotnet)

base=$(git merge-base HEAD origin/main 2>/dev/null || git merge-base HEAD main 2>/dev/null)
if [ -z "$base" ]; then
  echo "Migration check: can't find origin/main or main to compare against." >&2
  exit 1
fi

model_changed=$( { git diff --name-only --no-renames "$base" -- "${P_MODEL_PATHS[@]}" "$dir"; git ls-files --others --exclude-standard -- "${P_MODEL_PATHS[@]}" "$dir"; } | sort -u )
if [ -z "$model_changed" ]; then
  echo "Migration check: nothing under ${P_MODEL_PATHS[*]} changed."
  exit 0
fi

# Migration files changed on this branch, committed or not: "<status> <path>"
changes=$( { git diff --name-status --no-renames "$base" -- "$dir"; \
  git ls-files --others --exclude-standard -- "$dir" | sed 's/^/A\t/'; } | sort -u -k2 )

problems=""
added=()
while IFS=$'\t' read -r status path; do
  [ -z "$path" ] && continue
  [ "$path" = "$snapshot" ] && continue
  if [ "$status" = A ]; then
    case "$path" in
      *.Designer.cs) ;;
      *.cs) added+=("$path") ;;
      *) problems+="  $path: not a migration file\n" ;;
    esac
  else
    problems+="  $path: a migration on main was changed or deleted ($status). Old migrations are never edited.\n"
  fi
done <<<"$changes"

if grep -q "	$snapshot\$" <<<"$changes" && [ ${#added[@]} -eq 0 ]; then
  problems+="  $snapshot: changed without a new migration. Create migrations only with dotnet ef migrations add.\n"
fi
if [ ${#added[@]} -gt 1 ]; then
  problems+="  ${#added[@]} new migrations (${added[*]##*/}). Keep one per change: remove them with
  'dotnet ef migrations remove ${ef_args[*]}' (once per migration) and add one.\n"
fi
for migration in ${added[@]+"${added[@]}"}; do
  [ -f "${migration%.cs}.Designer.cs" ] || problems+="  $migration: no matching .Designer.cs, so it wasn't made by dotnet ef migrations add.\n"
done

if [ -n "$problems" ]; then
  printf 'Migration check failed:\n%b' "$problems"
  exit 1
fi

"$dotnet_bin" tool restore >/dev/null || exit 1

output=$("$dotnet_bin" ef migrations has-pending-model-changes "${ef_args[@]}" 2>&1)
if [ $? -ne 0 ]; then
  if grep -q "Changes have been made to the model" <<<"$output"; then
    echo "Migration check failed: the model has changes that no migration covers. Run"
    echo "  dotnet ef migrations add <Name> ${ef_args[*]} --output-dir $P_MIGRATIONS_FOLDER"
  else
    echo "Migration check: dotnet ef couldn't build or load the model:"
    grep -vE '^(warn|info):|^ {6}' <<<"$output" | tail -15
  fi
  exit 1
fi

if [ ${#added[@]} -eq 0 ]; then
  echo "Migration check passed: no new migration, and the model matches the snapshot."
  exit 0
fi

# Regenerate the new migration and compare.
migration=${added[0]}
id=$(basename "$migration" .cs)   # <timestamp>_<Name>
name=${id#*_}
backup=$(mktemp -d)
cp "$migration" "${migration%.cs}.Designer.cs" "$snapshot" "$backup/"

restore() {
  rm -f "$dir"/*_"$name".cs "$dir"/*_"$name".Designer.cs
  cp "$backup/$id.cs" "$backup/$id.Designer.cs" "$dir/"
  cp "$backup/$(basename "$snapshot")" "$snapshot"
  rm -rf "$backup"
}
trap restore EXIT

rm -f "$migration" "${migration%.cs}.Designer.cs"
if git cat-file -e "$base:$snapshot" 2>/dev/null; then
  git show "$base:$snapshot" > "$snapshot"
else
  rm -f "$snapshot"
fi

output=$("$dotnet_bin" ef migrations add "$name" "${ef_args[@]}" --output-dir "$P_MIGRATIONS_FOLDER" 2>&1)
if [ $? -ne 0 ]; then
  echo "Migration check: dotnet ef migrations add failed while regenerating $name:"
  grep -vE '^(warn|info):|^ {6}' <<<"$output" | tail -15
  exit 1
fi
new_cs=$(ls "$dir"/*_"$name".cs 2>/dev/null | grep -v '\.Designer\.cs$' | head -1)
new_id=$(basename "$new_cs" .cs)

# Compare without byte-order marks or carriage returns, and with the regenerated migration's id (its
# timestamp) in place of the original's: EF Core 11 also writes the id in the migration's class name and
# the snapshot's LastMigrationId.
clean() { sed -e '1s/^\xEF\xBB\xBF//' -e 's/\r$//' -e "s/$id/$new_id/g" "$1"; }
failed=""
diff -q <(clean "$backup/$id.cs") <(clean "$new_cs") >/dev/null ||
  failed+="  $migration\n$(diff <(clean "$backup/$id.cs") <(clean "$new_cs") | head -20)\n"
diff -q <(clean "$backup/$id.Designer.cs") <(clean "$dir/$new_id.Designer.cs") >/dev/null ||
  failed+="  ${migration%.cs}.Designer.cs\n"
diff -q <(clean "$backup/$(basename "$snapshot")") <(clean "$snapshot") >/dev/null ||
  failed+="  $snapshot\n"

if [ -n "$failed" ]; then
  printf 'Migration check failed: these differ from what dotnet ef migrations add generates (edited or written by hand?).\n%b' "$failed"
  echo "Fix: 'dotnet ef migrations remove ${ef_args[*]}', then 'dotnet ef migrations add $name ${ef_args[*]} --output-dir $P_MIGRATIONS_FOLDER'."
  exit 1
fi
echo "Migration check passed: $id is what dotnet ef migrations add generates."

# Not a failure: operations that can lose data or break the deployed app, for the owner's review.
risky=$(sed -n '/void Up(/,/void Down(/p' "$backup/$id.cs" | grep -oE 'migrationBuilder\.(DropTable|DropColumn|RenameTable|RenameColumn|AlterColumn|DropIndex|Sql)\b' | sort -u)
if [ -n "$risky" ]; then
  echo "Warning: $id's Up method can lose data or break the deployed app; say why in the PR:"
  sed 's/^migrationBuilder\./  /' <<<"$risky"
  if [ -n "${GITHUB_ACTIONS:-}" ]; then
    echo "::warning file=$migration::Migration drops, renames or alters columns or tables; check it before applying."
  fi
fi
