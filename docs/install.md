# Installing the kit

The kit goes into your repository through a setup skill that an agent runs for you. The skill reads your repository's rules and code, writes `repo-profile.json`, asks what it couldn't find and which options you want, runs a deterministic installer, runs every check and opens the setup as a pull request. It works the same for a brand-new solution and an existing one.

## Quick start

**Claude Code** (2.1.275 or later):

```
/plugin install agentic-sdlc --marketplace aliiftikhar/agentic-dotnet-sdlc
```

On older versions, add the marketplace first: `/plugin marketplace add aliiftikhar/agentic-dotnet-sdlc`, then `/plugin install agentic-sdlc@agentic-dotnet-sdlc`.

**Codex, or any agent that reads Agent Skills:**

```bash
npx skills add aliiftikhar/agentic-dotnet-sdlc --skill agentic-sdlc-setup
```

Then, in your repository, ask the agent: *"Set up the agentic SDLC kit in this repo."* The skill takes it from there and stops for your answers and before it pushes anything.

**Without an agent:** clone this repository and run the installer yourself (see "The installer" below); then do the tailoring the skill would do, from [`plugin/skills/agentic-sdlc-setup/SKILL.md`](../plugin/skills/agentic-sdlc-setup/SKILL.md).

## What you choose

| Option | Choices | Default |
|--------|---------|---------|
| Spec tool | `openspec`: [OpenSpec](https://github.com/Fission-AI/OpenSpec) proposals, specs that build up in `openspec/specs/`, needs Node.js · `speckit`: [GitHub Spec Kit](https://github.com/github/spec-kit), one folder per change in `specs/<number>-<name>/`, needs [uv](https://docs.astral.sh/uv/) to set up · `none`: one `plan.md` per change in `changes/<name>/`, no extra tool | `openspec` |
| Agents | `claude` (Claude Code), `codex` (Codex) | both |
| Modules | `mutation`, `ui`, `migrations`, `cost-report`, `evals`, `agent-runs` | all |

How the code is built isn't an option: the kit reads that from your repository ([repo-profile.md](repo-profile.md)).

The core is always installed: `docs/sdlc.md` (the steps of a change), `AGENTS.md` and `CLAUDE.md`, git hooks, CI, the format check, the spec check, the verifier agent, the policy review, protected paths and the threat model. Modules add the rest; the skill chooses `ui`, `migrations` and `mutation` from what it finds (no Razor files, no `ui`; no EF Core, no `migrations`).

`python3 tools/install.py --list` shows every option, module and placeholder for the version you have.

### With GitHub Spec Kit

With `--spec speckit`, the flow is the same as with OpenSpec, and Spec Kit's own skills do the work inside it:

| Step | You run (Claude Code; Codex uses `$`) | Spec Kit skills it runs | What it leaves in `specs/<number>-<name>/` |
|------|------|------|------|
| Plan | `/change-plan` | `speckit-specify`, `speckit-plan`, `speckit-tasks`, `speckit-analyze` | `spec.md`, `plan.md`, `tasks.md`, `analysis.md` |
| You approve, once | | | |
| Apply | `/change-apply` | `speckit-implement` | ticked tasks, and the code |
| Verify | `verifier` subagent | | `verification.md` |

- **Why the two wrapper skills:** Spec Kit's skills are made to be run one at a time, treat tests as optional and always write every design document. `change-plan` and `change-apply` run them in order with this kit's rules (one stop, tests in the plan, every file named), so you upgrade Spec Kit without patching it.
- **One set of rules:** every Spec Kit skill reads `.specify/memory/constitution.md`. The kit's version only points to `AGENTS.md`, `docs/sdlc.md` and `change-plan`. If you already have a constitution, the setup keeps it and adds those three pointers.
- **Optional steps** you can run yourself: `/speckit-clarify` (questions about the spec), `/speckit-checklist` (a checklist for you to tick before the build), `/speckit-converge` (look for planned work that isn't built).
- **No archive step and no living specs:** the folder stays where it is as the record of the change.
- **Setup:** the skill installs Spec Kit's `specify` command if you agree, and runs `specify init`, which adds `.specify/` and the `speckit-*` skills to your repository. They're committed, so other developers and CI don't need the command. `.specify/` is a protected path.
- **Upgrading Spec Kit:** `uv tool install specify-cli==<version> --force`, then `specify integration upgrade claude` (and `codex`), as a pull request with the `protected-ok` label. It leaves your specs, the constitution and files you edited alone.

### Without a spec tool

With `--spec none`, the flow is the same as with OpenSpec, minus the tool:

| Step | Claude Code | Codex |
|------|-------------|-------|
| Plan | `/change-plan` | `$change-plan` |
| Apply | `/change-apply` | `$change-apply` |
| Verify | `verifier` subagent | `verifier` custom agent |

`changes/<name>/plan.md` holds the why, acceptance scenarios (`#### Scenario:`), the design, the files and the tasks. The spec check reads it the way it reads OpenSpec's `design.md` and `tasks.md`; the verifier checks the diff against its scenarios and tasks. There's no archive step and no living spec: the folder stays where it is as the record of the change. Pick it for a small repo, or to try the loop before adding a tool.

### Switching later

Finish (or archive) the changes in progress, then ask the agent to update the kit with the other spec tool, or run `--update --spec <openspec|speckit|none>` and set the tool up as the skill does. Folders of past changes stay where they are as the record; the checks look only in the new tool's folder.

## The installer

`tools/install.py` (Python 3.9+, standard library, and git) copies the kit's `templates/` into your repository for the options you choose:

```bash
git clone https://github.com/aliiftikhar/agentic-dotnet-sdlc.git /tmp/kit
cd your-repo
git switch -c chore/agentic-sdlc-setup
# write repo-profile.json first: docs/repo-profile.md
python3 /tmp/kit/tools/install.py --target . --spec none --agents claude,codex \
  --modules mutation,migrations,cost-report --projects Shop.Api --set EfCoreVersion=11.0.1
```

- It stops if `repo-profile.json` is missing or names a path that doesn't exist, and never writes a file listed in its `provides`.
- Files that belong only to modules you didn't choose aren't copied, and lines inside them that do (a hook, a CI step, a section of `AGENTS.md`) are left out.
- `--set Name=value` replaces `<Name>` everywhere. Placeholders it couldn't fill are listed at the end.
- `--projects` gives those project folders their own `AGENTS.md` (and a `CLAUDE.md` that imports it).
- A file you already have is never overwritten: the kit's version is written next to it as `<file>.kit-new` for you (or the skill) to merge.
- It adds what the modules need to `.gitignore`.
- It writes `.agentic-sdlc.json`: the kit version and commit, your choices and values, and a hash of every file as the kit wrote it. Commit it.
- `--dry-run` shows what would change; `--json` prints the report for tools.

## Updating

Ask the agent to *"update the agentic SDLC kit"*, or run the installer from a newer clone with `--update`:

```bash
python3 /tmp/kit/tools/install.py --target . --update
```

For each file:

- **you never edited it:** replaced with the new version;
- **you edited it:** merged three ways (the version the old kit wrote, yours, the new kit's) with `git merge-file`; a clash is left in the file between `<<<<<<< yours` and `>>>>>>> new kit` for you to resolve;
- **you deleted it:** stays deleted;
- **it was yours before the kit** and you merged the kit's version in: left alone, unless the kit's version changed since, and then a new `.kit-new` is written next to it;
- **new in this version:** added;
- **no longer part of your choices:** removed if you never edited it, otherwise listed for you to decide;
- **from a module the kit dropped:** left in place as your own file.

The three-way merge needs the old kit's commit, so clone with history (`--filter=blob:none` keeps it small), not `--depth 1`. Add `--spec`, `--agents`, `--modules` or `--set` to `--update` to change your choices: a module you drop takes its files with it, a module you add brings them.

## Writing kit templates

Files in `templates/` are copied as they are, except:

- `kit.json` says which files belong to which option (`files`, first matching rule wins), which modules need others (`requires`), the placeholders `--set` accepts, the ones filled from the profile (`from_profile`), and modules that were dropped (`retired_modules`).
- Lines between `kit:if <condition>` and `kit:end` (with an optional `kit:else`) are kept only when the condition holds. The markers are comment lines in the file's own syntax: `# kit:if mutation`, `<!-- kit:if openspec -->`, `// kit:if claude` (JSON too; commas left before `}` or `]` are removed). A condition is option names joined with `&` (and), `|` (or) and `!` (not). A marker must be on a line of its own.
- Scripts that need to know the spec tool read `scripts/change-layout.sh` instead of using markers, so the same script works for every choice and its tests run from `templates/`.

Run the tests after changing a template: `python3 -m unittest discover tools/tests` (every combination of options must render) and `cd templates && python3 -m unittest discover scripts/tests`.
