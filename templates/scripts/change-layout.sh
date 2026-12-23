# Where this repo keeps its change folders, for the spec tool chosen when the kit was installed.
# The shell scripts source this file; scripts/cost_report.py and scripts/eval_run.py read the same
# assignments. Values are plain words or quoted lists, one per line, so both can read them.
# kit:if openspec
SPEC_TOOL=openspec
CHANGES_DIR=openspec/changes                 # an active change: $CHANGES_DIR/<name>/
ARCHIVE_DIR=openspec/changes/archive         # an archived change: $ARCHIVE_DIR/<date>-<name>/
REQUIRED_DOCS="proposal.md design.md tasks.md"
PLAN_DOCS="design.md tasks.md"               # every changed file must be named in one of these
SPECS_REQUIRED=1                             # at least one specs/<capability>/spec.md
PLAN_STEP='the OpenSpec propose step (/opsx:propose, $openspec-propose)'
TOOL_FILES='openspec/* .claude/commands/opsx/* .claude/skills/openspec-* .agents/skills/openspec-* .agents/skills/.openspec-target'
# kit:end
# kit:if speckit
SPEC_TOOL=speckit
CHANGES_DIR=specs                            # a change: $CHANGES_DIR/<number>-<name>/, kept there after merge
ARCHIVE_DIR=                                 # no archive step
REQUIRED_DOCS="spec.md plan.md tasks.md analysis.md"
PLAN_DOCS="plan.md tasks.md"                 # every changed file must be named in one of these
SPECS_REQUIRED=0
PLAN_STEP='the change-plan skill'
TOOL_FILES='specs/* .specify/* .claude/skills/speckit-* .agents/skills/speckit-*'
# kit:end
# kit:if none
SPEC_TOOL=none
CHANGES_DIR=changes                          # a change: $CHANGES_DIR/<name>/, kept there after merge
ARCHIVE_DIR=                                 # no archive step
REQUIRED_DOCS="plan.md"
PLAN_DOCS="plan.md"                          # every changed file must be named in it
SPECS_REQUIRED=0
PLAN_STEP='the change-plan skill'
TOOL_FILES='changes/*'
# kit:end

# The folder of the active change <name>; empty if there is none. Spec Kit puts a number in front of the
# name (004-team-count, or a timestamp): there, the name works with or without it, and the latest wins.
active_change_folder() {
  if [ -d "$CHANGES_DIR/$1" ]; then
    echo "$CHANGES_DIR/$1"
  elif [ "$SPEC_TOOL" = speckit ]; then
    ls "$CHANGES_DIR" 2>/dev/null | grep -E "^[0-9]{3,}(-[0-9]{6})?-$1\$" | tail -1 | sed "s|^|$CHANGES_DIR/|"
  fi
}

# The folder of change <name>: the active one, else the latest archived one; empty if there is none.
change_folder() {
  local folder
  folder=$(active_change_folder "$1")
  if [ -n "$folder" ]; then
    echo "$folder"
  elif [ -n "$ARCHIVE_DIR" ]; then
    ls -d "$ARCHIVE_DIR"/*-"$1" 2>/dev/null | tail -1
  fi
}
