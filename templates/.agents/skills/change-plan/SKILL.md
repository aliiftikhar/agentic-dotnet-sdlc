---
name: change-plan
description: Write or revise the plan for a change, changes/<name>/plan.md, before any code. Use for every new feature, bug fix or refactor, and when the owner or a reviewer asks to change a plan. Never writes code.
---

# Plan a change

Every change starts with a plan the repo owner approves before any code is written (see "Specs and Workflows" in `docs/sdlc.md`). This skill writes it, or revises it when given feedback. It never edits code.

## Input

- What to change: the request, the issue (`gh issue view <n> --comments`), or feedback on an existing plan.
- The change name, if given; otherwise pick one: short, lowercase, hyphenated, starting with a verb (`add-order-notes`, `fix-discount-rounding`).

## Steps

1. Read `AGENTS.md`, the per-project `AGENTS.md` files for the projects the change touches, and the code it touches. Follow the standards or guides `AGENTS.md` links for the kind of code you'll change, and the patterns already there; don't invent new ones.
2. If anything that changes the design is unclear (scope, behaviour, data) and those don't answer it, list it under "Open questions" with the option you'd pick, rather than guessing silently.
3. Write `changes/<name>/plan.md` in the format below. When revising, update every section the feedback affects so the plan stays consistent: scenarios, design, files and tasks must agree.
<!-- kit:if ui -->
4. If the change will touch UI files, draw the mock-ups now, as "UI changes" in `docs/sdlc.md` says (`scripts/ui-mockups.sh`), and commit them with the plan.
<!-- kit:end -->
5. Commit the change folder on the change's branch (for a bug fix, a `fix/` branch). Then stop: show the owner the plan (and any mock-ups) and wait for approval before applying.

## Rules

- Every requirement in the request has at least one scenario; every scenario has a task that tests it, or says why it can only be checked by hand.
- Name every file you expect to change by its path in "Files" and in the task that changes it: `scripts/spec-check.sh` fails if the diff changes a file the plan doesn't name.
- Choose the simplest change that meets the scenarios, reusing the structure `AGENTS.md` describes. No speculative abstractions, settings or persistence.
- State whether the change touches personal data, authentication or authorisation, payments or third-party AI providers, and if so what is stored, shown or sent where.
- List the tests added or changed, at the levels `AGENTS.md` and the documents it links ask for.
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
