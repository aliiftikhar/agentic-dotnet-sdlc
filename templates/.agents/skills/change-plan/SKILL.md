---
name: change-plan
# kit:if speckit
description: Write or revise the plan for a change with Spec Kit (spec.md, plan.md, tasks.md and analysis.md in specs/<number>-<name>/) before any code. Use for every new feature, bug fix or refactor, and when the owner or a reviewer asks to change a plan. Never writes code.
# kit:end
# kit:if none
description: Write or revise the plan for a change, changes/<name>/plan.md, before any code. Use for every new feature, bug fix or refactor, and when the owner or a reviewer asks to change a plan. Never writes code.
# kit:end
---

# Plan a change

Every change starts with a plan the repo owner approves before any code is written (see "Specs and Workflows" in `docs/sdlc.md`). This skill writes it, or revises it when given feedback. It never edits code.

## Input

- What to change: the request, the issue (`gh issue view <n> --comments`), or feedback on an existing plan.
- The change name, if given; otherwise pick one: short, lowercase, hyphenated, starting with a verb (`add-order-notes`, `fix-discount-rounding`).

## Steps

1. Read `AGENTS.md`, the per-project `AGENTS.md` files for the projects the change touches, and the code it touches. Follow the standards or guides `AGENTS.md` links for the kind of code you'll change, and the patterns already there; don't invent new ones.
<!-- kit:if speckit -->
2. Switch to the change's branch, or create it (for a bug fix, a `fix/` branch).
3. Invoke these Spec Kit skills one at a time, in this order, each when the one before it is done (Claude Code: the Skill tool; Codex: `$<skill>`). Never do their work yourself from their files: their scripts create the change folder and use this repository's own templates and extensions, and each skill reads what the one before it wrote. Each ends with a report and a suggestion of what to run next: carry on with the next one here, without stopping. Where one says something other than "Rules" below, "Rules" wins. If the change already has a folder because an earlier run stopped, do step 1 of "Revising a plan", then carry on from the first skill whose file is missing or unfinished.
   1. `speckit-specify`, with the request and the change name as the short name, so the folder is `specs/<number>-<name>/`. Look in `AGENTS.md`, the documents it links and the code for the answer to anything unclear. If a question that changes what gets built is still open, ask the owner now, all questions in one message, and carry on when they answer. If nobody can answer (an agent run in CI), take the option you'd pick, write it under Assumptions as `Open question: ...`, and list it in the pull request.
   2. `speckit-plan`. `research.md`, `data-model.md`, `contracts/` and `quickstart.md` are optional: write one only when it says something `plan.md` doesn't, such as a real choice between options, new or changed entities, or new or changed endpoints.
   3. `speckit-tasks`.
   4. `speckit-analyze`. Fix what it finds in the plan's files, without asking, and run it again after fixing anything CRITICAL or HIGH. Save its last report as `analysis.md` in the change folder, with anything you left open and why.
<!-- kit:if ui -->
4. If the change will touch UI files, draw the mock-ups now, as "UI changes" in `docs/sdlc.md` says (`scripts/ui-mockups.sh`), and commit them with the plan.
<!-- kit:end -->
5. Commit the change folder on the change's branch. Then stop: show the owner what will be built, the main design decisions, any open question and the analysis result (and any mock-ups), with the path of the change folder, and wait for approval before applying. One approval covers the spec, the plan and the tasks.

## Revising a plan

1. Tell Spec Kit which change it's about: write `{"feature_directory": "specs/<number>-<name>"}` to `.specify/feature.json`. The file isn't committed, so in a new session, checkout or branch it's missing or names another change.
2. Edit every file the feedback affects, `spec.md` first, so they agree again. Don't run `speckit-specify` again: it starts a new change folder.
3. Run `speckit-analyze` again and replace `analysis.md`. Commit, and stop for approval as above.
<!-- kit:end -->
<!-- kit:if none -->
2. If anything that changes the design is unclear (scope, behaviour, data) and those don't answer it, list it under "Open questions" with the option you'd pick, rather than guessing silently.
3. Write `changes/<name>/plan.md` in the format below. When revising, update every section the feedback affects so the plan stays consistent: scenarios, design, files and tasks must agree.
<!-- kit:if ui -->
4. If the change will touch UI files, draw the mock-ups now, as "UI changes" in `docs/sdlc.md` says (`scripts/ui-mockups.sh`), and commit them with the plan.
<!-- kit:end -->
5. Commit the change folder on the change's branch (for a bug fix, a `fix/` branch). Then stop: show the owner the plan (and any mock-ups) and wait for approval before applying.
<!-- kit:end -->

## Rules

- Every requirement in the request has at least one scenario; every scenario has a task that tests it, or says why it can only be checked by hand.
<!-- kit:if speckit -->
- Success criteria are results a test or a person can check before merge, not usage or business figures.
- Name every file you expect to change by its path from the repository root, in the task in `tasks.md` that changes it: `scripts/spec-check.sh` fails if the diff changes a file that neither `plan.md` nor `tasks.md` names.
<!-- kit:end -->
<!-- kit:if none -->
- Name every file you expect to change by its path in "Files" and in the task that changes it: `scripts/spec-check.sh` fails if the diff changes a file the plan doesn't name.
<!-- kit:end -->
- Choose the simplest change that meets the scenarios, reusing the structure `AGENTS.md` describes. No speculative abstractions, settings or persistence.
<!-- kit:if speckit -->
- State under "Constitution Check" in `plan.md` whether the change touches personal data, authentication or authorisation, payments or third-party AI providers, and if so what is stored, shown or sent where.
- Tests aren't optional: the tasks include the tests added or changed, at the levels `AGENTS.md` and the documents it links ask for.
- The tasks end with the last work before the verifier. The verifier, the cost report and the pull request are steps of `docs/sdlc.md`, not tasks.
<!-- kit:end -->
<!-- kit:if none -->
- State whether the change touches personal data, authentication or authorisation, payments or third-party AI providers, and if so what is stored, shown or sent where.
- List the tests added or changed, at the levels `AGENTS.md` and the documents it links ask for.
<!-- kit:end -->
<!-- kit:if mutation -->
- Changes to code under `mutation` in `repo-profile.json` must pass `scripts/mutation-check.sh`; say so in the tasks.
<!-- kit:end -->
<!-- kit:if migrations -->
- A model or `DbContext` change comes with one migration made by `dotnet ef migrations add` (never written by hand). The design lists the model changes, the migration, and whether it can lose data.
<!-- kit:end -->
<!-- kit:if ui -->
- A UI change has a task, after the code tasks and before the verifier, that runs `scripts/ui-screenshots.sh` with the routes showing the change (signed in or guest), including the routes of any mock-up pages, or writes `screenshots.md` with `Screenshots: none` and a `Reason:`.
<!-- kit:end -->
- A bug fix (branch `fix/`): the first tasks write the reproducing test, confirm it fails because of the bug, commit it on its own before any fix, and record it in `failing-test.md` (see "Bug fixes" in `docs/sdlc.md`).
<!-- kit:if none -->

## Format

```markdown
# <Title>

## Why
<The problem or need, in a few lines. Link the issue.>

## What changes
- <Behaviour that's new or different, from the user's point of view>

## Out of scope
- <What this change deliberately doesn't do>

## Acceptance scenarios

### Requirement: <name>
<One sentence: the system SHALL ...>

#### Scenario: <name>
- **WHEN** <action or state>
- **THEN** <observable result>

## Design
- <Decision>: <why, and the alternative you didn't take>
- Personal data, auth, payments, AI providers: <none, or what and where>

## Files
- `<path>`: <what changes>

## Tasks
- [ ] 1.1 <Task, naming the files it changes and the tests it adds>
- [ ] 1.2 ...

## Open questions
- <Question, and the option you'd pick if nobody answers>, or None
```

Keep scenario headings exactly `#### Scenario:`: the verifier lists every one.
<!-- kit:end -->
