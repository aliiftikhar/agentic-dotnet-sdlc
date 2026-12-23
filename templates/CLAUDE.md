@AGENTS.md

## Claude Code

All project instructions live in `AGENTS.md` and the documents it links, which Codex and other coding agents also read. Add or change instructions there, not here. Only Claude-specific notes belong in this file.

A Stop hook (`.claude/hooks/verify-changes.sh`) builds what you changed, runs the unit tests and checks C# formatting (and, when the model changed, the migrations) when you finish a turn, from `repo-profile.json`. If it reports failures, fix them before finishing.

The `verifier` subagent (`.claude/agents/verifier.md`) is the Verify step in `docs/sdlc.md`: start it last, with everything committed, with the Agent tool and only the change name.

PreToolUse hooks run before `gh pr create` and `gh pr ready` and block until they pass:
<!-- kit:if openspec -->
- `.claude/hooks/spec-check-before-pr.sh` runs `scripts/spec-check.sh`: the branch needs an OpenSpec change, and every changed file must be named in its `design.md` or `tasks.md`. It is skipped when the command has `--label no-spec`, which you add only when the repo owner says the change is no-spec.
<!-- kit:end -->
<!-- kit:if speckit -->
- `.claude/hooks/spec-check-before-pr.sh` runs `scripts/spec-check.sh`: the branch needs a change folder in `specs/`, and every changed file must be named in its `plan.md` or `tasks.md`. It is skipped when the command has `--label no-spec`, which you add only when the repo owner says the change is no-spec.
<!-- kit:end -->
<!-- kit:if none -->
- `.claude/hooks/spec-check-before-pr.sh` runs `scripts/spec-check.sh`: the branch needs a change folder with a `plan.md`, and every changed file must be named in it. It is skipped when the command has `--label no-spec`, which you add only when the repo owner says the change is no-spec.
<!-- kit:end -->
<!-- kit:if mutation -->
- `.claude/hooks/mutation-check-before-pr.sh` runs `scripts/mutation-check.sh` and blocks until every mutant in changed code is killed.
<!-- kit:end -->

A PreToolUse hook (`.claude/hooks/protect-failing-test.sh`) blocks edits to the test files recorded in an active change's `failing-test.md` (see "Bug fixes" in `docs/sdlc.md`). Make the fix in production code; if the test is wrong, ask the repo owner.

Permission rules in `.claude/settings.json` deny merging PRs, starting workflows (deploys) and skipping git hooks, and ask the owner before you edit a protected path (see "Branches, pull requests and protected paths" in `docs/sdlc.md`). The `ask` list must match `scripts/protected-paths.sh`.
