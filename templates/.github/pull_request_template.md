## What changed
<!-- A short summary of the change. -->

Closes #

## Made with
- [ ] Codex
- [ ] Claude Code
- [ ] By hand

## Spec
<!-- kit:if openspec -->
<!-- Link the OpenSpec change: openspec/changes/archive/<date>-<name>/. `scripts/spec-check.sh` must pass, or the PR has the `no-spec` label. -->
<!-- kit:end -->
<!-- kit:if speckit -->
<!-- Link the change folder: specs/<number>-<name>/ (spec.md, plan.md, tasks.md, verification.md). `scripts/spec-check.sh` must pass, or the PR has the `no-spec` label. -->
<!-- kit:end -->
<!-- kit:if none -->
<!-- Link the change folder: changes/<name>/ (plan.md, verification.md). `scripts/spec-check.sh` must pass, or the PR has the `no-spec` label. -->
<!-- kit:end -->
- Change folder: 
- [ ] Verifier verdict (from `verification.md`), with no code change after it: 
- Manual checks the verifier listed for the owner: 
- Bug fix only: failing-test commit (from `failing-test.md`), or "none: <reason>": 
- [ ] `policy-review` skill run on the change and the diff; findings resolved or listed under "Notes for the reviewer"

## How it was verified
- [ ] Changed projects build (commands in `AGENTS.md`)
- [ ] Unit tests pass
- [ ] Tests added or updated for changed code
- [ ] Integration tests run, if affected

<!-- kit:if ui -->
## Screenshots
<!-- Required if UI files changed (ui.files in repo-profile.json): embed the images listed in the change's mockups.md and screenshots.md side by side, linked by commit SHA (`git rev-parse HEAD` once the images are committed), not by branch name: the branch is deleted after merge and branch links break. E.g. ![Orders, desktop](https://github.com/<owner>/<repo>/blob/<commit-sha>/<change folder>/screenshots/<file>.png?raw=true) -->
- [ ] Not applicable (no UI change)
- [ ] Mock-up drawn before the code / Mock-up: none, because: 

| Page | Mock-up | Built (signed in / guest) |
|------|---------|---------------------------|
|      |         |                           |

<!-- kit:end -->
<!-- kit:if mutation -->
## Mutation check
<!-- Required if mutation-tested folders changed: run scripts/mutation-check.sh and paste its last line -->
- [ ] Not applicable (no changes in mutation-tested folders)
- [ ] `scripts/mutation-check.sh` passed: 

<!-- kit:end -->
<!-- kit:if cost-report -->
## Cost
<!-- Paste the table from `scripts/cost-report.sh <change-name>` (also in the change's cost.md). Rerun and update after review fixes. -->

<!-- kit:end -->
## Protected paths
<!-- The list is under "Branches, pull requests and protected paths" in docs/sdlc.md. New or changed NuGet packages count too. -->
- [ ] None changed
- [ ] Changed at the owner's request (owner adds the `protected-ok` label): 

<!-- kit:if migrations -->
## Migration
- [ ] None: no model or `DbContext` change
- [ ] Included, made with `dotnet ef migrations add` (`scripts/migration-check.sh` passes). What it does, and whether it can lose data: 

<!-- kit:end -->
## Deploy
<!-- What to deploy after merge, in order: the migration first if one is needed, then the API before the apps that call it. Deployable apps: <list your deployable apps, e.g. API, Web>. Write "Nothing to deploy" for docs, harness or CI-only changes. -->
1. 

## Notes for the reviewer
<!-- Risks, decisions made, follow-ups. -->
