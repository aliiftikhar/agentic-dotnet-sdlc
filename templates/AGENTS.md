# Project Instructions

Always read `README.md` first to understand the solution structure and project types before making changes.

Projects with their own conventions have an `AGENTS.md` in their folder. Read it before changing files in that project:

- `<project folder>/AGENTS.md`: <what it covers>

## How changes are made

Every change follows `docs/sdlc.md`. Read it before starting any change, and follow it from plan to pull request:

<!-- kit:if openspec -->
- **Plan first**, with OpenSpec (`/opsx:propose` in Claude Code, `$openspec-propose` in Codex). Stop after the plan and wait for the repo owner to approve it before writing code.
<!-- kit:end -->
<!-- kit:if speckit -->
- **Plan first**, with the `change-plan` skill, which runs Spec Kit's specify, plan, tasks and analyze steps in one go. Stop after the plan and wait for the repo owner to approve it before writing code.
<!-- kit:end -->
<!-- kit:if none -->
- **Plan first**, with the `change-plan` skill. Stop after the plan and wait for the repo owner to approve it before writing code.
<!-- kit:end -->
- **Bug fixes** go on a `fix/` branch and start with a failing test, committed on its own.
- **After the code:** the reviews, then the `verifier` agent last. `scripts/spec-check.sh` must pass before the pull request.
- **Never** merge, start workflows, skip git hooks, add the `no-spec` or `protected-ok` label unasked, or change a protected path (listed in `docs/sdlc.md`) unless the owner asked for it.
- Ask the owner only what this file, the documents it links and the code don't answer.

## Code Style

- Write self-explanatory code. Use names (classes, variables, methods) that make sense without comments, and only add a comment when it is really needed.
- Prefer the simplest logic that satisfies the current requirement. Do not add defensive branches, abstractions, metadata, persistence, or service calls unless the current behavior needs them.
- Do not make code more complex because a future rule or event might need it. Add that complexity when the second real use case appears.
- Keep code explicit and readable. If a shorter version is just as clear and efficient, prefer it.

## Build, Test, Verify

<Say what NOT to build, if anything, e.g. "Do not build the .sln: the mobile project needs workloads that aren't installed.">

```bash
<build command>
<test command>
scripts/format-check.sh --fix     # before committing C# changes; rules in .editorconfig
```

The .NET SDK is pinned in `global.json` so local and CI formatting agree; install it if `dotnet` says no compatible SDK was found.

When you add or change behaviour, you **must** add or update its tests. Never skip error and edge-case tests; happy-path-only coverage is not enough.

<Integration tests, if you have them: what they need (e.g. Docker), when to run them, and the command. If Docker is not running, say so instead of silently skipping them.>

## Review guidelines

- Don't flag missing plan artifacts or a failing `scripts/spec-check.sh`. The `spec-check` CI job enforces that, and the repo owner can exempt a PR with the `no-spec` label.
- Don't flag a failing `scripts/protected-paths.sh`. The `protected-paths` CI job reports it, and the repo owner approves with the `protected-ok` label. Do flag a change to a protected path that loosens a check without the PR saying why.
