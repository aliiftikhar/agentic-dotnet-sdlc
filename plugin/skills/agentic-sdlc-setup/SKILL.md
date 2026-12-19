---
name: agentic-sdlc-setup
description: Set up or update the agentic .NET SDLC kit (agentic-dotnet-sdlc) in the current repository - spec-driven changes (OpenSpec or a plan file), Claude Code and Codex instructions, hooks, checks, a verifier agent, CI and optional modules. Use when the user wants to add the agentic SDLC, this kit or its harness to a new or existing .NET project, change its options, or update it to a newer kit version.
---

# Set up the agentic .NET SDLC kit

You install the kit from https://github.com/aliiftikhar/agentic-dotnet-sdlc into the repository you're in, tailor it to the code, prove its checks work, and open the setup as a pull request. A deterministic installer copies the files; your job is to look at the repo, ask the owner, run the installer, fill in what it can't know, and check the result. Never weaken a check to get the setup through.

Work in the repository root. Say what you're doing as you go, in a line or two per step.

## 0. Before you start

- The folder is the root of a git repository with at least one commit, and `git status` is clean (otherwise ask the owner to commit or stash first). You need `git` and `python3` (3.9+).
- **Update or first install?** If `.agentic-sdlc.json` exists, the kit is installed: follow "Updating" at the end instead.
- **New project with no code yet?** The kit needs a .NET solution with at least an API (or app) project and a unit test project. Offer to create them (`dotnet new sln`, `dotnet new webapi`, `dotnet new xunit`, project reference, one first commit on `main`), or ask the owner to. Don't invent an architecture beyond that.

## 1. Get the kit

Use a local copy if the owner gave one (or `$AGENTIC_SDLC_KIT` is set); otherwise clone it into a temporary folder outside the repo, with full history (updates use it):

```bash
kit=$(mktemp -d)/agentic-dotnet-sdlc
git clone --quiet --filter=blob:none https://github.com/aliiftikhar/agentic-dotnet-sdlc.git "$kit"
python3 "$kit/tools/install.py" --list
```

To install a specific release, check out its tag in `$kit` first. `--list` shows the options, modules and placeholders of this kit version; use it as the source of truth for the names below.

## 2. Look at the repository (read only)

Find, without changing anything:

- the solution file, and each project: the API, a web host, a shared Razor UI project, an admin app, the unit test project (and integration tests, if any);
- root namespaces (`RootNamespace` in the `.csproj`, else the project name);
- EF Core: a `Microsoft.EntityFrameworkCore` package reference and the `DbContext` class (name and project); the EF Core version;
- a Blazor or Razor UI: `.razor` files, and the folders that hold them and their CSS;
- the code's structure: a use-case (vertical slice) layout such as `UseCases/<Feature>/` with handlers, and where repositories live;
- what's already there that the kit also provides: `AGENTS.md`, `CLAUDE.md`, `.claude/`, `.codex/`, `.editorconfig`, `global.json`, `.github/workflows/`, a PR template;
- the GitHub remote (`git remote -v`, `gh repo view` if `gh` is signed in);
- which agents are installed (`claude --version`, `codex --version`) and whether Node.js 22.12+ is available (OpenSpec needs it).

## 3. Ask the owner

Ask in one go (with your question tool if you have one; else a short numbered list) and wait for the answers. Recommend from what you found, and say why in a few words:

1. **Spec tool:** `openspec` (recommended: proposals, specs that build up in `openspec/specs/`, needs Node.js) or `none` (one `plan.md` per change, no extra tool; same checks).
2. **Agents:** Claude Code, Codex, or both (recommend the ones installed).
3. **Modules** (multi-select; recommend by what you found):
   - `usecase-pattern`: architecture tests and use-case skills; only if the API uses (or will use) use cases.
   - `mutation`: Stryker.NET on changed code before each PR (needs the .NET 8 runtime).
   - `ui`: mock-ups with the plan and screenshots after the build; only with a Blazor/Razor web UI.
   - `migrations`: EF Core migrations only from the EF tool; only with EF Core.
   - `cost-report`: cost of each change from local agent logs.
   - `evals`: harness evals on real tasks (you write the tasks later).
   - `agent-runs`: agents working from labelled GitHub issues; needs Claude Code, a GitHub remote and secrets the owner adds.
4. **Project names**, when you weren't sure: confirm what you found for the API, web, shared UI, admin and test projects.

## 4. Install

```bash
git switch -c chore/agentic-sdlc-setup
python3 "$kit/tools/install.py" --target . --spec <spec> --agents <a,b> --modules <m1,m2,...> \
  --projects <folders that get their own AGENTS.md, e.g. the API and UI projects> \
  --test-project <unit test project folder> \
  --set ApiProject=<...> --set UnitTestProject=<...> --set TestProject=<...> [--set <Name>=<value> ...]
```

Pass `--set` for every placeholder you know (`--list` shows them). Use `--modules ''` for none. Read the whole report; it says what to do next.

## 5. Tailor what the installer couldn't

1. **Existing files** (reported as `.kit-new`): merge the kit's version into the owner's file, keeping everything the owner wrote; where they conflict, keep the owner's rule and note it for the PR. Then delete the `.kit-new` file. For an existing `AGENTS.md`, add the kit's sections; for an existing workflow, add the kit's steps or keep both files.
2. **Placeholders left:** the report lists `<Name>` placeholders per file. Fill each from the repo. Where a rule doesn't apply (no admin app, no shared UI project), remove that rule or line rather than leaving a placeholder. Then search every installed file for remaining `<...>` placeholders written in words (e.g. `<Say what NOT to build ...>`, `<how handlers get the current user ID>`, the personal-data list in `policy-review`) and fill them from the code. If you can't tell, write your best guess and list it in the PR for the owner to confirm. Format examples inside code blocks (`<change-name>`, `<sha>`) stay as they are.
3. **Configure blocks** at the top of scripts (`--- Configure for your repository ---`): build rules in `.claude/hooks/verify-changes.sh`, projects in `scripts/format-check.sh`, CI build steps in `.github/workflows/ci.yml`, and the module scripts (`mutation-check.sh`, `ui-*.sh`, `migration-check.sh`, `eval_run.py`).
4. **Spec tool** (`openspec` only): if `openspec --version` fails, ask the owner before installing it globally (`npm install -g @fission-ai/openspec@1.16.0`). Then run `openspec init --tools <claude,codex as chosen> --no-animation`. It keeps the kit's `openspec/config.yaml`; check that file still has the kit's `context` and `rules` afterwards.
5. **Tools:** `git config core.hooksPath .githooks`; `dotnet tool restore` when `.config/dotnet-tools.json` was installed. The architecture tests need the `NetArchTest.Rules` and `Microsoft.CodeAnalysis.CSharp` packages in the test project: ask the owner before adding packages.

## 6. Prove it works

Run each check and fix the setup (never the check) until it passes:

- build the projects and run the unit tests (the architecture tests too, if installed: fix what they find, or list it for the owner);
- `scripts/format-check.sh --fix --all`, and commit any reformatting on its own, so later diffs stay clean;
- `bash -n` on every installed script; `python3 -m unittest discover scripts/tests` if `scripts/tests/` exists;
- `scripts/spec-check.sh`: on this branch it must fail with "no change folder" (the setup changes code without a plan): that's the check working. The setup PR goes in with the `no-spec` label;
- `scripts/migration-check.sh` (migrations module), `scripts/eval-run.sh --check` (evals module; no tasks yet is fine);
- for a Claude Code install, check `.claude/settings.json` parses: `python3 -m json.tool .claude/settings.json`.

## 7. Commit and open the PR

Commit in a few readable commits (kit files; tailoring; formatting). Ask the owner before pushing and opening the PR. Then `gh pr create` with:

- what was installed: kit version, spec tool, agents, modules (from `.agentic-sdlc.json`);
- what you tailored, and every guess the owner should confirm;
- the checks you ran and their results;
- **Owner setup** checklist, only the items for the chosen options:
  - labels `no-spec` and `protected-ok` (and `agent:plan` for agent runs); offer to create them with `gh label create`;
  - add `no-spec` and `protected-ok` to this PR: it changes code without a plan and touches protected paths;
  - turn on Codex review for the repo (`docs/codex-review.md` in the kit);
  - protect `main` so changes go through PRs;
  - `ui`: install Chromium for Playwright, style `scripts/ui-mockup-template.html` like the app, and run `scripts/ui-screenshots.sh --login` once if the app has sign-in;
  - `evals`: write the first tasks in `evals/tasks/` (see `docs/evals.md` in the kit);
  - `cost-report`/`evals`: check the prices in `scripts/model-prices.json`;
  - `agent-runs`: the `CLAUDE_CODE_OAUTH_TOKEN` secret, the Claude GitHub App, `CODEX_REVIEW_TOKEN`, and `docs/threat-model.md` filled in (`docs/agent-runs.md` in the kit).

End by telling the owner the PR link and the first thing to try: ask an agent for a small change and watch it go plan → approval → build → checks → PR.

## Updating

When `.agentic-sdlc.json` exists:

1. Get the kit as in step 1 (the latest `main`, or the tag the owner names). Run `python3 "$kit/tools/install.py" --list` and compare with `.agentic-sdlc.json`: tell the owner the installed and new versions, and any new modules or options. Ask whether to change options.
2. `git switch -c chore/agentic-sdlc-update`, then `python3 "$kit/tools/install.py" --target . --update` (add `--spec`, `--agents`, `--modules`, `--set` only for what the owner wants to change).
3. Resolve every file the report lists:
   - merged files: check the result reads well;
   - conflicts: resolve each `<<<<<<< yours` / `>>>>>>> new kit` block, keeping the owner's intent and the kit's new rule; no markers may remain;
   - `.kit-new` files: merge by hand as in step 5, then delete them;
   - files no longer part of the choices that the owner edited: ask whether to delete them.
4. Fill any new placeholders, run step 6 again, and open the PR as in step 7, listing what the new kit version changes.
