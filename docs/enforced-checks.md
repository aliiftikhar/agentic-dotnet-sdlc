# v1: rules that are checked, not just written

Instructions in `AGENTS.md` are advice; agents usually follow them, but not always. v1 adds layers that check the important rules every time, from cheapest and earliest to slowest and latest.

| Layer | Where it runs | What it enforces | Files |
|---|---|---|---|
| Git hooks | Every local commit, merge and push | Nothing reaches `main` except through a pull request | `.githooks/` |
| Claude Code Stop hook | When Claude finishes a turn | Changed projects build and unit tests pass; blocks once with the errors | `.claude/hooks/verify-changes.sh` |
| CI | Every PR and push to `main` | Every deployable project builds; unit tests pass | `.github/workflows/ci.yml` |
| Mutation check | Locally, before opening a PR | Every mutant in changed code is killed (0 survived, 0 uncovered) | `scripts/mutation-check.sh`, `.claude/hooks/mutation-check-before-pr.sh` |
| AI review | Every PR | The rules in `## Code Review Rules`, with judgement | `AGENTS.md` files (see `codex-review.md`) |

## Setup

1. **Git hooks:** copy `.githooks/` and run `git config core.hooksPath .githooks` once per clone. Hooks can be skipped with `--no-verify` and don't cover edits in GitHub's web UI. On a private repo, only GitHub Pro branch protection closes those gaps.
2. **Claude Code hooks:** copy `.claude/settings.json` and `.claude/hooks/`, then fill in `repo-profile.json` ([repo-profile.md](repo-profile.md)), which every script reads. The PR hook uses `onFailure: block`, so a failed or timed-out check blocks the PR instead of letting it through.
3. **Architecture tests** belong to your repository, not the kit: they check your structure (dependencies between layers, every handler tested, every endpoint authorized). Put them in a test project and the Stop hook and CI run them with the rest.
4. **CI:** copy `.github/workflows/ci.yml`; it builds what `build` in `repo-profile.json` lists. If a deployment workflow gates on CI by workflow file name, update it whenever you rename this file.
5. **Mutation check:** copy `.config/dotnet-tools.json`, put `tests/stryker-config.json` in your unit test project, copy `scripts/mutation-check.sh`; `mutation` in `repo-profile.json` says which code it covers. Stryker.NET 4.x needs the .NET 8 runtime; keep `rollForward` off.

## Lessons from using this on a real codebase

- **Prove every check fails.** Plant a violation (an endpoint without auth, a handler without tests, an untested rule) and make sure the check catches it before trusting it. The first version of the use-case test missed a real violation because namespace prefix matching was too loose.
- **Measure before putting slow checks in CI.** A full mutation run took about 3.5 minutes locally but 22–25 minutes on GitHub-hosted runners. Running it locally on changed code only takes about a minute.
- **The AI reviewer earns its place.** Across a dozen PRs it caught real problems the author missed, including a CI rename that would have blocked every API deployment and a hook gap that let merge commits onto `main`.
