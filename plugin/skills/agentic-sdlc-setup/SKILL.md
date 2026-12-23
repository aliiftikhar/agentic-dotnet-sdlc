---
name: agentic-sdlc-setup
description: Set up or update the agentic .NET SDLC kit (agentic-dotnet-sdlc) in the current repository - spec-driven changes (OpenSpec, GitHub Spec Kit or a plan file), Claude Code and Codex instructions, hooks, checks, a verifier agent, CI and optional modules. Use when the user wants to add the agentic SDLC, this kit or its harness to a new or existing .NET project, change its options, or update it to a newer kit version.
---

# Set up the agentic .NET SDLC kit

You install the kit from https://github.com/aliiftikhar/agentic-dotnet-sdlc into the repository you're in, tailor it to the code, prove its checks work, and open the setup as a pull request. A deterministic installer copies the files; your job is to look at the repo, ask the owner, run the installer, fill in what it can't know, and check the result. Never weaken a check to get the setup through.

Work in the repository root. Say what you're doing as you go, in a line or two per step.

## 0. Before you start

- The folder is the root of a git repository with at least one commit, and `git status` is clean (otherwise ask the owner to commit or stash first). You need `git` and `python3` (3.9+).
- **Update or first install?** If `.agentic-sdlc.json` exists, the kit is installed: follow "Updating" at the end instead.
- **New project with no code yet?** The kit needs a .NET solution with at least an API (or app) project and a unit test project. Offer to create them (`dotnet new sln`, `dotnet new webapi`, `dotnet new xunit`, project reference, one first commit on `main`), or ask the owner to. Don't invent an architecture beyond that; for a full solution with its own standards, suggest https://github.com/aliiftikhar/dotnet-engineering-standards first, then this kit.

## 1. Get the kit

Use a local copy if the owner gave one (or `$AGENTIC_SDLC_KIT` is set); otherwise clone it into a temporary folder outside the repo, with full history (updates use it):

```bash
kit=$(mktemp -d)/agentic-dotnet-sdlc
git clone --quiet --filter=blob:none https://github.com/aliiftikhar/agentic-dotnet-sdlc.git "$kit"
python3 "$kit/tools/install.py" --list
```

To install a specific release, check out its tag in `$kit` first. `--list` shows the options, modules and placeholders of this kit version; use it as the source of truth for the names below.

## 2. Read the repository (change nothing)

The kit owns the steps of a change, not how the code is built. Find out how *this* repository works, in this order, and stop at the first source that answers:

1. **Its own rules:** `README.md`, `AGENTS.md`, per-project `AGENTS.md` files, `CLAUDE.md`, decision records.
2. **The standards or guides they link**, such as `docs/standards/` (and `.dotnet-standards.json`, which records the choices made when the solution was created).
3. **The code:** the solution, `.csproj` files, folders, `Properties/launchSettings.json`, workflows.

You need, for the profile in step 3:

- what to build (the solution, or the projects when it can't be built whole), and whether formatting is checked with the full `dotnet format` or whitespace only;
- the folders that hold only test projects, and the unit test project;
- the code worth mutation testing (use cases, services, domain; not repositories that integration tests cover);
- EF Core: the project with the `DbContext`, the startup project, the migrations folder, and what the app needs at design time (often a connection string that is never used);
- a Blazor or Razor UI: the folders with `.razor` and `.css` files, the apps to start, their local http ports and launch profile, and any setting they need to start (often a connection string);
- which paths its rules protect;
- which of the kit's files it already has its own version of, **under any name**: a Stop hook, CI, git hooks, `.editorconfig`, `global.json`, a tool manifest.

Also look at the GitHub remote (`git remote -v`, `gh repo view` if `gh` is signed in), which agents are installed (`claude --version`, `codex --version`), whether Node.js 22.12+ (OpenSpec needs it) and `uv` (Spec Kit needs it) are available, and whether the repository already uses one of the two (an `openspec/` or `.specify/` folder).

## 3. Write the profile, and ask only what's left

Write `repo-profile.json` at the root from what you found (`$kit/docs/repo-profile.md` has the rules and two examples; the fields are in `$kit/templates/docs/sdlc.md`, "The repo profile"). It holds facts for scripts only: no rules about how to write code, no copies of what the standards say. Leave out sections that don't apply. Then check it:

```bash
python3 "$kit/templates/scripts/repo_profile.py" --check
```

**`provides`** lists each kit file this repository already has its own version of, by the *kit's* path: a Stop hook called `verify.sh` that builds, tests and checks formatting means `.claude/hooks/verify-changes.sh`; a root `dotnet-tools.json` means `.config/dotnet-tools.json`; its own CI means `.github/workflows/ci.yml`. Don't list files that need the kit's content merged in: `AGENTS.md`, `CLAUDE.md`, `.claude/settings.json`, the PR template.

Then ask the owner, in one go (with your question tool if you have one; else a short numbered list), and wait. Recommend an answer for each and say why in a few words:

1. **Spec tool** (the steps, the approval and the checks are the same for all three; recommend the one the repository already uses, if any):
   - `openspec` (recommended otherwise): a proposal, design and tasks per change, and specs that build up in `openspec/specs/`; needs Node.js.
   - `speckit`: GitHub Spec Kit, a spec, plan, task list and analysis per change in `specs/`; needs `uv` to set up.
   - `none`: one `plan.md` per change, no extra tool.
2. **Agents:** Claude Code, Codex, or both (recommend the ones installed, or the ones the repository is already set up for).
3. **Optional extras** (multi-select, one option each):
   - `cost-report`: cost of each change from local agent logs.
   - `evals`: harness evals on real tasks (you write the tasks later).
   - `agent-runs`: agents working from labelled GitHub issues; needs Claude Code, a GitHub remote and secrets the owner adds.
4. **Only if the rules and the code don't answer it, or disagree:** the missing fact, saying what you found.

Don't ask about modules the repository has already decided; choose them and say so with the questions: `migrations` when it uses EF Core; `ui` when it has a Blazor or Razor web UI; `mutation` when its rules or tool manifest already use Stryker. If nothing there says whether to use mutation testing, ask it as another option in question 3 (Stryker.NET 4.x needs the .NET 8 runtime).

## 4. Install

```bash
git switch -c chore/agentic-sdlc-setup
python3 "$kit/tools/install.py" --target . --spec <spec> --agents <a,b> --modules <m1,m2,...> \
  [--projects <folders without an AGENTS.md that should get one>] [--set <Name>=<value> ...]
```

`--list` shows the placeholders `--set` accepts; the paths come from the profile. Use `--modules ''` for none. Read the whole report; it says what to do next.

## 5. Tailor what the installer couldn't

1. **Existing files** (reported as `.kit-new`): merge the kit's version into the owner's file, keeping everything the owner wrote. On **code** (structure, style, tests, packages) the repository's rule wins; on the **steps of a change** `docs/sdlc.md` wins, so change a sentence of the owner's that contradicts it (e.g. "small fixes need no plan") and list it in the PR. Then delete the `.kit-new` file.
   - `AGENTS.md`: add only the "How changes are made" section, and "Review guidelines" if Codex reviews the repo. Leave out "Code Style" and "Build, Test, Verify" when the file covers them already. Where it names a review to run before a pull request, keep it: `docs/sdlc.md` runs it before the verifier. Where it gives a command the kit has a script for (mutation testing), point to the script. Where it lists protected paths, keep the list and add "and the others listed in `docs/sdlc.md`".
   - `.claude/settings.json`: the union of both `deny` and `ask` lists, the kit's `PreToolUse` hooks, and the owner's Stop hook if `provides` lists the kit's. If its Stop hook doesn't run `scripts/migration-check.sh`, leave it: CI does.
   - `CLAUDE.md`: add the kit's notes, naming the hooks that are really installed.
   - The PR template: one template with the owner's sections and the kit's, no section twice.
   - `.specify/memory/constitution.md` (`speckit`): the owner's principles stay; add the kit's three. List in the PR any of the owner's that repeats or contradicts `AGENTS.md`, so they can keep each rule in one place.
2. **Placeholders left:** the report lists `<Name>` placeholders per file. Fill each from the repo. Where a rule doesn't apply (no admin app, no shared UI project), remove that rule or line rather than leaving a placeholder. Then search every installed file for remaining `<...>` placeholders written in words (e.g. `<Say what NOT to build ...>`, `<how handlers get the current user ID>`, the personal-data list in `policy-review`) and fill them from the code. If you can't tell, write your best guess and list it in the PR for the owner to confirm. Format examples inside code blocks (`<change-name>`, `<sha>`) stay as they are.
3. **Scripts need no editing:** they read `repo-profile.json`. If a check looks at the wrong files, fix the profile. The exceptions: the icon sprite in `scripts/ui-mockups.sh`, the stylesheets and layout in `scripts/ui-mockup-template.html`, and the default models in `scripts/eval_run.py`.
4. **Spec tool:**
   - `openspec`: if `openspec --version` fails, ask the owner before installing it globally (`npm install -g @fission-ai/openspec@1.16.0`). Then run `openspec init --tools <claude,codex as chosen> --no-animation`. It keeps the kit's `openspec/config.yaml`; check that file still has the kit's `context` and `rules` afterwards.
   - `speckit`: if `specify --version` fails, ask the owner before installing it (`uv tool install specify-cli==1.5.1`; if `uv` is missing too, https://docs.astral.sh/uv/). Then run, in the repository root:

     ```bash
     specify init --here --force --non-interactive --script sh --ignore-agent-tools --integration claude   # codex if it's the only agent
     specify integration install codex --script sh                                                         # only if both agents were chosen
     ```

     This adds `.specify/` and the `speckit-*` skills; `--force` only allows a folder that isn't empty. Check with `git status` that no file you already had changed, and that `.specify/memory/constitution.md` is still the kit's. Commit all of it: agents run the scripts in `.specify/`, so nobody else needs the `specify` command, CI included.
   - `none`: nothing to install.
5. **Tools:** `git config core.hooksPath .githooks`; `dotnet tool restore` when there's a tool manifest. There must be only one: with a root `dotnet-tools.json`, no `.config/dotnet-tools.json` (`dotnet tool list` shows which one is used).

## 6. Prove it works

Run each check and fix the setup (never the check) until it passes:

- `python3 scripts/repo_profile.py --check`;
- build and run the unit tests, and the architecture tests if the repository has them;
- `scripts/format-check.sh --all`; if it fails, `--fix --all`, and commit any reformatting on its own, so later diffs stay clean;
- `bash -n` on every installed script; `python3 -m unittest discover scripts/tests` if `scripts/tests/` exists;
- `scripts/spec-check.sh`: on this branch it must fail with "no change folder" (the setup changes code without a plan): that's the check working. The setup PR goes in with the `no-spec` label;
- **no contradictions:** read `AGENTS.md`, `CLAUDE.md` and `docs/sdlc.md` once as a new agent would. No two of them may give different rules for the same thing, and every file, script, hook and command they name must exist;
- **screenshots** (ui module, if Chromium for Playwright is installed): take one of the home page in a scratch change folder and **look at the image**: the script can't tell a page from an error page. Delete the folder afterwards;
- `scripts/migration-check.sh` (migrations module), `scripts/eval-run.sh --check` (evals module; no tasks yet is fine);
- for a Claude Code install, check `.claude/settings.json` parses: `python3 -m json.tool .claude/settings.json`.

## 7. Commit and open the PR

Commit in a few readable commits (kit files; tailoring; formatting). Ask the owner before pushing and opening the PR. Then `gh pr create` with:

- what was installed: kit version, spec tool, agents, modules (from `.agentic-sdlc.json`);
- the profile, what you tailored, any owner's rule you changed because it contradicted `docs/sdlc.md`, and every guess the owner should confirm;
- the checks you ran and their results;
- **Owner setup** checklist, only the items for the chosen options:
  - labels `no-spec` and `protected-ok` (and `agent:plan` for agent runs); offer to create them with `gh label create`;
  - add `no-spec` and `protected-ok` to this PR: it changes code without a plan and touches protected paths;
  - turn on Codex review for the repo (`docs/codex-review.md` in the kit);
  - protect `main` so changes go through PRs;
  - `ui`: install Chromium for Playwright, style `scripts/ui-mockup-template.html` like the app, and run `scripts/ui-screenshots.sh --login` once if the app has sign-in;
  - `evals`: write the first tasks in `evals/tasks/` (see `docs/evals.md` in the kit);
  - `cost-report`/`evals`: check the prices in `scripts/model-prices.json`;
  - `agent-runs`: the `CLAUDE_CODE_OAUTH_TOKEN` secret, the Claude GitHub App, `CODEX_REVIEW_TOKEN`, and `docs/agent-threat-model.md` filled in (`docs/agent-runs.md` in the kit).

End by telling the owner the PR link and the first thing to try: ask an agent for a small change and watch it go plan → approval → build → checks → PR.

## Updating

When `.agentic-sdlc.json` exists:

1. Get the kit as in step 1 (the latest `main`, or the tag the owner names). Run `python3 "$kit/tools/install.py" --list` and compare with `.agentic-sdlc.json`: tell the owner the installed and new versions, and any new modules or options. Ask whether to change options.
2. `git switch -c chore/agentic-sdlc-update`. If there is no `repo-profile.json` (kits before 5.0), write it first, as in steps 2 and 3, from the configure blocks at the top of the installed scripts and the code. Then `python3 "$kit/tools/install.py" --target . --update` (add `--spec`, `--agents`, `--modules`, `--set` only for what the owner wants to change).
3. Resolve every file the report lists:
   - merged files: check the result reads well;
   - conflicts: resolve each `<<<<<<< yours` / `>>>>>>> new kit` block, keeping the owner's intent and the kit's new rule; no markers may remain;
   - `.kit-new` files (the kit's version changed since you last merged it): merge what's new by hand as in step 5, then delete them;
   - files left in place because their module is no longer part of the kit: they're the repository's own now; keep them unless its standards cover the same ground, and then ask the owner;
   - files no longer part of the choices that the owner edited: ask whether to delete them.
4. **Spec tool changed** (`--spec`): ask the owner to finish, or archive, the changes in progress first. Set up the new tool as in step 5.4. The old tool's change folders stay as the record; ask before deleting the rest of it (OpenSpec: `.claude/commands/opsx/` and the `openspec-*` skills; Spec Kit: `.specify/` and the `speckit-*` skills).
   **Spec Kit kept, and step 5.4 names a newer version** than `speckit_version` in `.specify/init-options.json`: `uv tool install specify-cli==<version> --force`, then `specify integration upgrade <claude, codex>` for each agent, without the `--force` it suggests: that overwrites files the owner edited.
5. Fill any new placeholders, run step 6 again, and open the PR as in step 7, listing what the new kit version changes.
