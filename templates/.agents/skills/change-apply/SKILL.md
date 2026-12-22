---
name: change-apply
description: Build an approved change from its plan, changes/<name>/plan.md, task by task, ticking tasks off. Use only after the repo owner approved the plan.
---

# Apply a change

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

## Rules

- Keep to the plan's scope and "Out of scope". No unrelated refactoring.
- Never leave a task ticked whose work or tests aren't in the diff: the verifier fails it.
- For a bug fix, the failing-test task comes first and its test files never change afterwards.
