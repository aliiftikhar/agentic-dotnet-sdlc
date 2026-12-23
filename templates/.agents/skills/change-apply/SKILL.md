---
name: change-apply
# kit:if speckit
description: Build an approved change from its plan in specs/<number>-<name>/ with Spec Kit, task by task, ticking tasks off. Use only after the repo owner approved the plan.
# kit:end
# kit:if none
description: Build an approved change from its plan, changes/<name>/plan.md, task by task, ticking tasks off. Use only after the repo owner approved the plan.
# kit:end
---

# Apply a change

<!-- kit:if speckit -->
Implements an approved plan (see "Specs and Workflows" in `docs/sdlc.md`). Only start once the repo owner has approved the change's spec, plan and tasks.

## Steps

1. Tell Spec Kit which change to build: write `{"feature_directory": "specs/<number>-<name>"}` to `.specify/feature.json`. The file isn't committed, so in a new session, checkout or branch it's missing or names another change.
2. Read `AGENTS.md` and the per-project `AGENTS.md` files for the projects the change touches.
3. Invoke the `speckit-implement` skill (Claude Code: the Skill tool; Codex: `$speckit-implement`) and follow it, with these differences:
   - The owner approved the plan, so don't stop for unticked items in `checklists/requirements.md`. Other checklists are the owner's: unticked items there still stop the build.
   - Leave `.gitignore` and other ignore files alone unless a task names them.
   - Work through the tasks in order. For each task:
     - make the change and the tests it names, the way `AGENTS.md` and the documents it links say, with the build and test commands in `AGENTS.md`;
     - build the changed projects and run the tests;
<!-- kit:if mutation -->
     - if it changed code the mutation check covers, run `scripts/mutation-check.sh <that task's files>` and fix survivors before the next task;
<!-- kit:end -->
     - tick it (`- [x]`) in `tasks.md` and commit the code, tests and `tasks.md` together.
4. If the work needs a file the plan doesn't name, or a different approach than `plan.md` says, update the plan first (`tasks.md`, and `plan.md` for the approach) and say so when you report back. If it changes behaviour the owner approved in `spec.md`, stop and ask instead.
5. When every task is ticked, the change isn't finished: go on with the rest of the flow in `docs/sdlc.md`: the reviews, any screenshots, the verifier and the PR.
<!-- kit:end -->
<!-- kit:if none -->
Implements an approved plan (see "Specs and Workflows" in `docs/sdlc.md`). Only start once the repo owner has approved `changes/<name>/plan.md`.

## Steps

1. Read `changes/<name>/plan.md`, `AGENTS.md` and the per-project `AGENTS.md` files for the projects it touches.
2. Work through "Tasks" in order. For each task:
   - make the change and the tests it names, the way `AGENTS.md` and the documents it links say, with the build and test commands in `AGENTS.md`;
   - build the changed projects and run the tests;
<!-- kit:if mutation -->
   - if it changed code the mutation check covers, run `scripts/mutation-check.sh <that task's files>` and fix survivors before the next task;
<!-- kit:end -->
   - tick it (`- [x]`) in `plan.md` and commit the code, tests and plan together.
3. If the work needs a file the plan doesn't name, or a different approach than "Design" says, update the plan first (Files, Design and the task) and say so when you report back. If it changes behaviour the owner approved, stop and ask instead.
4. When every task is ticked, go on with the rest of the flow in `docs/sdlc.md`: the reviews, any screenshots, the verifier and the PR.
<!-- kit:end -->

## Rules

<!-- kit:if speckit -->
- Keep to the plan's scope. No unrelated refactoring.
<!-- kit:end -->
<!-- kit:if none -->
- Keep to the plan's scope and "Out of scope". No unrelated refactoring.
<!-- kit:end -->
- Never leave a task ticked whose work or tests aren't in the diff: the verifier fails it.
- For a bug fix, the failing-test task comes first and its test files never change afterwards.
