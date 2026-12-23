# agentic-dotnet-sdlc

A starter kit for running an **agentic software development lifecycle** in a .NET repository: coding agents (Codex, Claude Code) work on branches and open pull requests, checks run at every step, an AI reviewer comments, and a human merges.

Everything here has been used on a real production .NET SaaS before being added, except where it says otherwise. The kit grows one tested step at a time.

## Get started

**You need:** git, the .NET SDK, Python 3.9+, the GitHub CLI (`gh`, signed in), and Claude Code or Codex (signed in). For the spec tool: Node.js 22.12+ for OpenSpec, or [uv](https://docs.astral.sh/uv/) for GitHub Spec Kit.

**1. Install the setup skill (once per machine).**
In Claude Code (2.1.275 or later):

```
/plugin install agentic-sdlc --marketplace aliiftikhar/agentic-dotnet-sdlc
```

On older versions: `/plugin marketplace add aliiftikhar/agentic-dotnet-sdlc`, then `/plugin install agentic-sdlc@agentic-dotnet-sdlc`. For Codex or another agent that reads Agent Skills:

```bash
npx skills add aliiftikhar/agentic-dotnet-sdlc --skill agentic-sdlc-setup
```

**2. Get the repository ready.**
- *New project:* create the GitHub repository, then a solution with an API (or app) project and a unit test project, commit on `main` and push. Or ask the agent to create them in step 3: it offers to.
- *Existing project:* be on `main`, with your work committed (`git status` clean).

**3. Run the setup.** Open the agent in the repository root and say:

> Set up the agentic SDLC kit in this repo.

It looks at your solution, then asks you:
- **Spec tool:** OpenSpec (recommended), GitHub Spec Kit, or none (a plain `plan.md` per change). The steps, your approval and the checks are the same for all three;
- **Agents:** Claude Code, Codex, or both;
- **Modules:** mutation testing, UI mock-ups and screenshots, EF Core migrations, cost report, harness evals, agent runs from issues. It picks the ones your code calls for and asks about the rest;
- **Anything it couldn't find** in your `AGENTS.md`, your standards or the code.

**It has no opinion on how your code is built.** Where use cases, services and tests go comes from your own `AGENTS.md` and standards; the few paths its scripts need go into `repo-profile.json` ([docs/repo-profile.md](docs/repo-profile.md)). For a new solution with standards to build on, set up [dotnet-engineering-standards](https://github.com/aliiftikhar/dotnet-engineering-standards) first, then this kit.

Then it works on a `chore/agentic-sdlc-setup` branch: installs the kit, fills in your project names and commands, runs every build, test and check, and commits.

**4. Review and merge the setup PR.** The agent asks before it pushes and opens the PR. Create the `no-spec` and `protected-ok` labels (the agent can do it with `gh`), add both to this PR (the setup changes protected files without a plan), read it, and merge.

**5. Do the owner-only steps the PR lists.** Only the ones for your options. For example: turn on Codex review, protect `main`, add the secrets for agent runs, sign in once for UI screenshots.

**6. Make your first change.** Ask the agent for something small, e.g. *"Add a health endpoint that returns the app version."* It writes the plan and stops. You approve, it builds with tests, a fresh verifier checks it against the plan, it opens the PR, CI and the AI reviewer check it, and you merge. With agent runs, open an issue and add the `agent:plan` label instead.

**Other developers on the team** don't need the skill. After cloning, they run `git config core.hooksPath .githooks` (and `dotnet tool restore`, and install the OpenSpec CLI if you use it; Spec Kit needs nothing more), then work through the agent as in step 6.

**Later:** say *"Update the agentic SDLC kit"* to get a newer version as a PR. Your own edits are kept, and clashes are marked for you to resolve.

More in **[docs/install.md](docs/install.md)**: every option, running the installer without an agent, and how updates work.

## The loop

```
Request → agent proposes a spec (and a UI mock-up) → you approve → agent builds on a branch → checks (hooks, tests, mutation, format, screenshots) → a second agent verifies against the spec → PR → CI → AI review → you merge

Two ways to run it: drive the agent on your machine, step by step; or label the issue agent:plan → the agent opens a plan PR → you merge it to approve → it builds and opens the PR → review comments start fix runs → you merge

When the harness itself changes: you run the harness evals → the same real tasks go through the loop above → compare with the last run → keep or revert
```

The short version:

![Agentic SDLC at a glance: two ways in (on your machine, or from an agent:plan label) feed six stages, each with what it commits and what enforces it; humans approve the plan and merge; failed checks and review findings loop back to Build; harness changes are replayed and scored](docs/sdlc-at-a-glance.svg)

See the **[SDLC map](docs/sdlc-map.md)** for every stage in detail: who does the work, what it produces, which rules and files drive it, and what enforces it.

[![Agentic SDLC map](docs/sdlc-map.svg)](docs/sdlc-map.md)

## What's in it

### v0: the loop

| Path | What it is |
|------|------------|
| `templates/docs/sdlc.md` | The steps every change goes through, for every coding agent: plan, build, reviews, verifier, pull request, protected paths |
| `templates/AGENTS.md` | Root instructions: a short section that points to `docs/sdlc.md`, code style, build and test commands. An existing `AGENTS.md` keeps its own rules and gets only that section |
| `templates/project-AGENTS.md` | Per-project conventions and **Code Review Rules** for the AI reviewer |
| `templates/CLAUDE.md` | `@AGENTS.md`, so Claude Code reads the same instructions as Codex, plus Claude hook notes |
| `templates/.github/ISSUE_TEMPLATE/change-request.md` | Issue template for requirements with acceptance criteria |
| `templates/.github/pull_request_template.md` | PR template: what changed, which agent made it, verification, mutation check, migration |
| `docs/codex-review.md` | Setting up automatic Codex review on GitHub, and what to do when it doesn't respond |

### v1: rules that are checked, not just written

| Path | What it is |
|------|------------|
| `templates/.githooks/` | Block commits, merge commits and pushes to `main` |
| `templates/.github/workflows/ci.yml` | Build what `repo-profile.json` lists and run the unit tests on every PR |
| `templates/.claude/` | Claude Code hooks: build and test before finishing; mutation check before `gh pr create` |
| `templates/scripts/mutation-check.sh`, `templates/tests/stryker-config.json`, `templates/.config/dotnet-tools.json` | Stryker.NET on changed code only; 0 surviving mutants required before a PR. `mutation-check.sh <file>...` checks single files while fixing; repository classes, property default values and log calls aren't counted |
| `docs/enforced-checks.md` | How the layers fit together, setup steps, and lessons learned |

### v2: spec-driven changes and skills

| Path | What it is |
|------|------------|
| `templates/docs/sdlc.md` ("Specs and Workflows") | Every change goes through [OpenSpec](https://github.com/Fission-AI/OpenSpec): propose, owner approval, apply, policy review, archive; `no-spec` for changes the owner exempts (since v4 you can choose a plain `plan.md` instead, and since v5.1 GitHub Spec Kit) |
| `templates/openspec/config.yaml` | Project context and rules OpenSpec adds to every proposal, design and task list |
| `templates/.agents/skills/` | Skills for Codex and Claude Code: `policy-review` (security and personal data) |
| `templates/.claude/skills/` | Symlinks to the same skills, so Claude Code reads them too |
| `templates/scripts/spec-check.sh`, `templates/.claude/hooks/spec-check-before-pr.sh`, `templates/.github/workflows/spec-check.yml` | Spec check: code changes need an OpenSpec change, and every changed file must be named in its plan |
| `docs/spec-driven.md` | Setup, how a change goes through, how the spec check works, and lessons learned |
| `docs/examples/add-order-note/` | A complete worked change: proposal, spec, design, tasks and policy review |

### v2.5: stronger verification and guards

| Path | What it is |
|------|------------|
| `templates/.agents/agents/verifier.md`, `templates/.claude/agents/`, `templates/.codex/agents/` | A **verifier agent** with a fresh context checks the change against its spec, tasks and design and writes `verification.md`; the spec check needs a passing verdict |
| `templates/docs/sdlc.md` ("Bug fixes"), `templates/.claude/hooks/protect-failing-test.sh` | **Failing-test-first bug fixes:** the reproducing test is committed first and locked while the fix is made |
| `templates/scripts/ui-mockups.sh`, `templates/scripts/ui-mockup-template.html` | **UI mock-ups** drawn with the proposal, styled with the app's own CSS, desktop and phone |
| `templates/scripts/ui-screenshots.sh` | **UI screenshots** of the changed routes after the build, signed in through a session the owner saved once; agents never type credentials |
| `templates/scripts/spec-check.sh` | Now also checks the verifier verdict (and that no code changed after it), the failing-test order and the UI mock-up and screenshot records |
| `templates/.editorconfig`, `templates/global.json`, `templates/scripts/format-check.sh` | **Format check** in the Stop hook and CI, with the SDK pinned |
| `templates/.claude/settings.json`, `templates/scripts/protected-paths.sh`, `templates/.github/workflows/protected-paths.yml` | **Guards:** deny rules for merging, workflows and hook bypasses; protected paths that need the owner's `protected-ok` label |
| `docs/verification.md` | Setup, how a change goes through now, why each piece is shaped this way, and lessons learned |

### v2.6: harness evals

| Path | What it is |
|------|------------|
| `templates/scripts/eval-run.sh`, `templates/scripts/eval_run.py` | **Eval runner:** gives real tasks from your repo to Claude Code or Codex in a history-free snapshot with no remote, through the normal flow, and scores six checks (committed on a branch, unit, spec, mutation, format, hidden answer-key tests); `--check` keeps tasks valid for free |
| `templates/evals/` | Task format (`tasks/README.md`) and the smoke set (`sets/smoke.txt`) run after every harness change |
| `templates/docs/sdlc.md` ("Evals") | When to run, who runs it (the owner), defaults for model and effort, and that agents never edit tasks or results |
| `docs/examples/evals/` | Three example tasks, one of each kind (remove, replay, bugfix) |
| `docs/evals.md` | Setup, how a run works, why it's shaped this way, Codex and Claude Code specifics, and lessons learned |

### v2.7: a model per step

| Path | What it is |
|------|------------|
| `templates/scripts/eval_run.py` | `--plan-model`, `--build-model`, `--verify-model`: run each step of the flow on its own model; a usage limit or API outage stops the run without scoring it, and `--run-id` continues it |
| `templates/scripts/eval-configs.sh` | Runs several plan/build/verify configurations in turn and waits out usage limits |
| `docs/model-per-step.md` | How to set a model per step, how to measure your own, and the measured results: Sonnet for every step won |

### v2.8: what each change cost

| Path | What it is |
|------|------------|
| `templates/scripts/cost-report.sh`, `templates/scripts/cost_report.py`, `templates/scripts/model-prices.json` | **Cost report:** tokens and estimated cost per step (plan, build, verify, policy review, archive, PR and review) and model for one change, from the local Claude Code and Codex logs; writes `cost.md` and the PR's Cost table |
| `templates/scripts/tests/test_cost_report.py` | Tests for it, with made-up logs |
| `templates/docs/sdlc.md` ("Cost report"), `templates/.github/pull_request_template.md` | Run it after archive and paste the table into the new Cost section; PR screenshots are now linked by commit SHA, so they keep working after the branch is deleted |
| `docs/cost-report.md` | How it works, what it can't see, setup, and lessons from building it |

### v3: agent runs from issues

| Path | What it is |
|------|------------|
| `templates/.github/workflows/agent-plan.yml`, `templates/.github/workflows/agent-build.yml` | **Label an issue `agent:plan`** and Claude Code runs the flow in GitHub Actions: a plan PR you review and merge, then the build, which opens a draft PR into `main` first and marks it ready at the end; comments on a draft resume the build, comments on a ready PR and Codex findings start fix runs. Working on your machine is unchanged |
| `templates/.github/agent-prompts/` | What each run is told: shared rules, plan, revise, build, resume (finish a build that stopped), fix (with triage rules for Codex findings) |
| `templates/scripts/agent_gate.py`, `templates/scripts/tests/test_agent_gate.py` | Who can start what, by GitHub login: agent users label and approve, write access starts resume runs on a draft and fixes on a ready PR, Codex only with findings, on a ready PR and within a round cap |
| `templates/scripts/cost_report.py` | CI runs record their own usage (`ci-usage.jsonl`), shown as "Claude Code (CI)" rows |
| `templates/scripts/protected-paths.sh` | New or changed NuGet packages need the owner's `protected-ok` |
| `templates/scripts/migration-check.sh` | Agents create EF migrations only with `dotnet ef migrations add`: the check regenerates the new migration and fails on any difference, an edited old migration, a second migration or a model change with no migration; warns on data-losing operations. Runs in its own CI workflow and the Stop hook |
| `templates/docs/agent-threat-model.md`, `templates/.agents/skills/policy-review/` | A threat model for agents in your repo; the policy review checks harness changes against it |
| `docs/agent-runs.md` | How a change goes through, setup (secrets, Claude app, label, Codex token), why it's shaped this way, measured costs and lessons learned |

### v3.5: comparing models in the evals

| Path | What it is |
|------|------------|
| `templates/scripts/eval_run.py` | **More agents:** `--agent copilot` (GitHub Copilot CLI) and `--provider openrouter` (Claude Code with a model sold elsewhere, under its own config folder). **No secrets in snapshots:** secret values in `appsettings*.json` and key-shaped strings become `eval-placeholder` before any agent starts. **Send-backs and cost per task:** verifier runs and FAIL verdicts, mutation check runs and failures, and an API-equivalent cost, read from each agent's own session files. **Brief drift:** `hidden_tests_sha` per task, and `--check` fails when a hidden test file changes |
| `templates/scripts/eval-report.sh`, `templates/scripts/eval_report.py` | **Model comparison report:** a table and SVG charts (passes, cost and minutes per task, send-backs, cost against passes) from any results files, one row per file |
| `templates/scripts/tests/test_eval_run.py` | Tests for the scrubbing, the send-back counts, the Copilot and OpenRouter adapters, brief drift and the report |
| `templates/scripts/model-prices.json`, `templates/scripts/cost_report.py` | Prices for GPT, MAI, Gemini and an OpenRouter model; Codex verifier subagents found by name in Codex 0.173 and later |
| `templates/scripts/migration-check.sh` | Handles EF Core 11, which also writes the migration id in the class name and the snapshot |
| `docs/evals.md` | Comparing models: setup, what each agent loads, how cost is worked out, and lessons |

### v4: install with a skill, choose your options

| Path | What it is |
|------|------------|
| `.claude-plugin/marketplace.json`, `plugin/` | The repo is a Claude Code plugin marketplace with one plugin, `agentic-sdlc`, holding the **setup skill** (`plugin/skills/agentic-sdlc-setup/`); the same skill installs into Codex and other agents with `npx skills add` |
| `tools/install.py`, `kit.json`, `tools/tests/` | **Installer:** copies `templates/` for the options you choose (spec tool, agents, modules), replaces placeholders, never overwrites your files, and records everything in `.agentic-sdlc.json` so `--update` can merge a newer kit with your edits three ways |
| `templates/scripts/change-layout.sh` | Where change folders live for the chosen spec tool; the spec check, UI scripts, failing-test hook, cost report and eval runner all read it |
| `templates/.agents/skills/change-plan/`, `change-apply/` | **No spec tool:** plan a change in `changes/<name>/plan.md` and apply it, checked by the same spec check and verifier |
| `docs/install.md` | Quick start, the options, the installer, updates, and how templates mark lines per option |

### v5: your code's rules stay yours

| Path | What it is |
|------|------------|
| `templates/scripts/repo_profile.py`, `docs/repo-profile.md` | **`repo-profile.json`:** one file in your repository with the paths every script needs, checked before each use. Any layout works: `src/` and `tests/` folders, or projects at the root |
| `templates/docs/sdlc.md` | The steps of a change, in one file the kit owns, instead of inside your `AGENTS.md` |
| `plugin/skills/agentic-sdlc-setup/` | Reads your rules, linked standards and code first, and asks only what they don't answer |
| `tools/install.py` | Never writes files your repository provides, brings back files you deleted or offers the same merge twice |
| `templates/scripts/spec-check.sh` | The verifier runs last, and its verdict no longer counts once code changes after it. Dependabot's pull requests skip this check |

The use-case module (MediatR skills and architecture tests) is gone: how use cases are written belongs to the repository. An update leaves its files in place as yours.

### v5.1: GitHub Spec Kit as a spec tool

| Path | What it is |
|------|------------|
| `templates/.agents/skills/change-plan/`, `change-apply/` | **`--spec speckit`:** the same loop with [GitHub Spec Kit](https://github.com/github/spec-kit). `change-plan` runs its specify, plan, tasks and analyze steps in one go and stops once, for your approval; `change-apply` runs its implement step. How it fits together: [docs/install.md](docs/install.md#with-github-spec-kit) |
| `templates/.specify/memory/constitution.md` | Spec Kit's constitution, which only points to `AGENTS.md` and `docs/sdlc.md`, so each rule stays in one place |
| `templates/scripts/change-layout.sh` | Finds a change in `specs/<number>-<name>/` with or without its number, for the spec check, UI scripts, failing-test hook, cost report and eval runner |
| `templates/.claude/hooks/protect-failing-test.sh` | Once a bug fix is merged, its test can change again (without an archive step, it stayed locked) |
| `templates/scripts/cost_report.py`, `templates/scripts/model-prices.json` | Planning asked for in plain words on `main` counts as Plan, whichever spec tool you use; prices for the current Claude models |

Tested on a trial solution, not yet on a production codebase.

## Using it

Install with the setup skill (see [Get started](#get-started)), or run `tools/install.py` yourself ([docs/install.md](docs/install.md)). Either way:

1. **Run every build, test and check** on the setup branch before trusting it.
2. Do the owner-only setup for your options: the AI reviewer (`docs/codex-review.md`), labels and guards (`docs/enforced-checks.md`, `docs/verification.md`), OpenSpec (`docs/spec-driven.md`) or Spec Kit (`docs/install.md`), harness evals (`docs/evals.md`), models per step (`docs/model-per-step.md`), the cost report (`docs/cost-report.md`) and agent runs (`docs/agent-runs.md`). The setup PR lists the ones you need.
3. Put the setup itself through the loop as your first PR, with the `no-spec` and `protected-ok` labels.

## Roadmap

- Auto-merge for low-risk PRs, once written risk rules and a track record exist
- A reusable CI workflow

## License

MIT
