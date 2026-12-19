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
# kit:else
SPEC_TOOL=none
CHANGES_DIR=changes                          # a change: $CHANGES_DIR/<name>/, kept there after merge
ARCHIVE_DIR=                                 # no archive step
REQUIRED_DOCS="plan.md"
PLAN_DOCS="plan.md"                          # every changed file must be named in it
SPECS_REQUIRED=0
PLAN_STEP='the change-plan skill'
TOOL_FILES='changes/*'
# kit:end

# The folder of change <name>: the active one, else the latest archived one; empty if there is none.
change_folder() {
  if [ -d "$CHANGES_DIR/$1" ]; then
    echo "$CHANGES_DIR/$1"
  elif [ -n "$ARCHIVE_DIR" ]; then
    ls -d "$ARCHIVE_DIR"/*-"$1" 2>/dev/null | tail -1
  fi
}
