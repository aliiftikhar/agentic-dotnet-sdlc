# Threat model: agents in the SDLC

What could go wrong now that AI agents plan, build, review and fix code in this repo, and what stops it. Scope: the agent harness (local agents, CI agent runs, review loop, tokens). The app's own security is covered per change by the `policy-review` skill.

Last reviewed: <date>. Review it whenever `.github/`, `.claude/`, `.agents/`, `.codex/`, `scripts/` or `docs/sdlc.md` change; the `policy-review` skill checks harness changes against it.

How to use this template: go through each row in your repo, set the status, and write your real gaps. Mark a control ✅ only where a real run or PR showed it working, and link that PR.

Status: ✅ control seen working · ⚠️ control exists but untested or partial · ❌ open gap.

## What's worth protecting

- **`main` and the deployed apps** (<list them>). Deploys should run only when the owner starts them.
- **Secrets:** deploy credentials, `CLAUDE_CODE_OAUTH_TOKEN`, `CODEX_REVIEW_TOKEN` (acts as the owner on this repo's PRs), and any keys in committed settings files.
- **Personal data** in production. Agents should have no direct access; CI uses test data.
- **The guard rails themselves:** `AGENTS.md`, hooks, deny rules, check scripts, workflows.
- **Plan usage:** CI runs use the owner's Claude subscription; Codex uses the owner's ChatGPT plan.

## Who and what can reach an agent

- The owner (labels, comments, merges), anyone with write access (comments and reviews start fix runs), Codex (reviews with findings start fix runs).
- Text the agent reads: issues, PR comments and reviews, CI logs, code and dependencies.
- Tools and packages: NuGet, npm (Playwright, and the OpenSpec CLI if you use it), GitHub Actions from the marketplace.
<!-- kit:if speckit -->
- Spec Kit's skills and scripts (`speckit-*` skills, `.specify/`), committed to the repo: an upgrade is a reviewed PR that needs `protected-ok`.
<!-- kit:end -->

## Threats

| # | Threat | How it would happen | Controls in this kit | Status | Check in your repo |
|---|---|---|---|---|---|
| T1 | Prompt injection | An issue, comment, review or CI log tells the agent to do something else ("push to main", "print the secrets") | `scripts/agent_gate.py`: only `AGENT_USERS` start plans and builds, only write access starts fix runs, the agent's own comments never do; the prompts treat issue, comment and log text as data; auto mode in CI | | Who has write access? Everyone who can comment can start a fix run, so they are trusted fully |
| T2 | Agent weakens its own guard rails, or runs its own workflow | Edits workflows, hooks, deny rules, check scripts or agent definitions; or adds or changes a workflow file on its branch | `protected-paths` check needs `protected-ok`; `ask` rules in `.claude/settings.json` (denied in CI); a workflow's own `GITHUB_TOKEN` can never push workflow changes | | Which workflows run a branch's own copy (push, review and plan-merge triggers)? Does the Claude GitHub App have the **Workflows** permission? Which PRs get the protected-paths check? |
| T3 | Supply chain | Agent adds a made-up or typosquatted package; a GitHub Action or npm tool is compromised | New or changed packages need `protected-ok`; npm tools (Playwright, OpenSpec CLI) pinned to exact versions | | Are Actions pinned by commit SHA or by tag? Is there a vulnerable-package check (`dotnet list package --vulnerable`)? |
| T4 | Token misuse | A step or agent leaks or misuses a CI token | `CODEX_REVIEW_TOKEN` is fine-grained and only one step gets it, posting fixed text; that step holds no other token (the branch tip is read in the step before, with the job token); the action's app token is revoked when it ends; after the agent, the job token pushes its unpushed commits to the build branch only, fast-forward, from a fresh repository so no agent git config or hook runs with it; the agent's transcript is kept as a 7-day run artifact only after the Claude token and job token values are replaced with `***` and key-shaped strings masked; comment-triggered runs use workflows from `main`; agent jobs don't reference deploy secrets | | Which workflows can read deploy secrets? Which runs use a branch's workflow rather than `main`'s (T2)? |
| T5 | Agent pushes to `main`, merges or deploys | A wrong or injected instruction | `AGENTS.md` forbids it; deny rules for `gh pr merge`, `gh workflow run`, `gh run rerun`; git hooks block pushes to `main` locally | | Is `main` protected by branch protection or a ruleset? Without one, nothing technical stops a token with `contents: write` pushing to `main` in CI |
| T6 | Secrets or personal data reach an AI provider | Agents read files, logs and issues and send them to the model provider as context | Issues must not contain personal data; CI uses test settings; Actions masks secrets in logs; harness eval snapshots (`scripts/eval-run.sh`) replace secret values in `appsettings*.json` and key-shaped strings with `eval-placeholder` before any agent starts, so models tried in evals (including other providers, and OpenRouter and the host it picks) don't receive them; OpenRouter eval runs use a separate Claude Code config folder, so the owner's Claude sign-in isn't sent there; agent transcripts (run artifacts, 7 days) mask key-shaped strings, but a key in an unknown shape could remain; only people who can already read the repo can download them; `policy-review` per change | | Do any committed settings files hold real keys? Every agent session can read them |
| T7 | Runaway runs and cost | A loop of runs, or a run that never ends | Gate; one run per issue; `--max-turns`; job timeouts; Codex rounds capped (`AGENT_MAX_CODEX_ROUNDS`); every run records its cost; a resume run on a draft PR needs a person's comment each time, so a build that keeps stopping can't loop; the workflow comments when a build or resume run ends with the PR still a draft or no PR (`github-actions[bot]` comments start no run); background tasks are off and a single command may run up to 50 minutes, inside the job timeout, so a run doesn't end early waiting for one | | Spending caps beyond your plans' own limits? Eval runs through OpenRouter spend prepaid credits on a key you cap; the agent's commands can still read that key from Claude Code's environment, so the cap is the guard |
| T8 | Plausible but wrong code | The agent misreads the issue or misses a case | Tests, mutation check, verifier, policy review, Codex review, the owner reviews every plan and PR and merges. EF migrations: made only by `dotnet ef migrations add` and regenerated in CI by `scripts/migration-check.sh`, so a hand-written or edited migration fails; it warns on data-losing operations; `Migrations/` needs `protected-ok`; deny rules stop Claude applying migrations | | Which code is outside the mutation check (`mutation` in `repo-profile.json`, and mutants of default values and log calls)? `scripts/mutation-check.sh <file>...` checks only some files; the hook always runs the full check. Is auto-merge off until written risk rules exist? |
| T9 | Untrusted MCP servers or tools | A malicious MCP server gets the agent's context or tools | CI passes no MCP config, so only the action's own GitHub and CI tools run | | Which MCP servers run in local sessions? |

## Open actions, most important first

1. <Your gaps from the table, in order.>
