# Agent runs from issues

Label an issue `agent:plan` and Claude Code, running in GitHub Actions, takes it through the same flow you'd drive on your machine: it writes the OpenSpec plan as a PR for you to review, builds once you merge that plan (in a draft PR into `main`, so you see every commit), verifies, marks the PR ready, and fixes review comments. You review and merge; you never type a prompt.

Working on your machine doesn't change. Both ways use the same `AGENTS.md`, skills, hooks and checks; see the [SDLC map](sdlc-map.md).

## How a change goes through

```
Issue ──label agent:plan──▶ plan run ──▶ plan PR (agent/<n>-<slug>-plan → agent/<n>-<slug>)
                                              │  you comment ──▶ revise run ──┐
                                              │◀──────────────────────────────┘
                                              ▼  you merge the plan PR = approval
                                         build run: draft PR into main first, then apply, tests,
                                         verifier, policy review, screenshots, archive, cost report
                                              │  stopped? you comment on the draft ──▶ resume run ──┐
                                              │◀────────────────────────────────────────────────────┘
                                              ▼  gh pr ready (spec and mutation checks)
                                         ready PR ──▶ CI + Codex review (asked from your account)
                                              │  review comments or Codex findings ──▶ fix run ──┐
                                              │◀────────────────────────────────────────────────┘
                                              ▼
                                         you merge
```

1. **Label.** An agent user adds `agent:plan` to an issue an agent user opened. The workflow creates `agent/<issue>-<slug>` (the build branch) from `main`, and `agent/<issue>-<slug>-plan` from it. The slug is the first five words of the title and is also the OpenSpec change name.
2. **Plan PR.** The agent writes the proposal, design, tasks and spec deltas (and mock-ups for UI changes) and opens a PR from the plan branch into the build branch, with a summary, open questions, its confidence and the cost so far.
3. **Revise.** Each comment or review on the plan PR starts a revision run, which updates the plan, pushes and replies.
4. **Approve by merging.** Merging the plan PR starts the build run. It updates the build branch from `main`, opens the PR into `main` as a draft, then applies, verifies, runs the policy review, takes screenshots for UI changes, archives, records the cost, fills in the PR and marks it ready (`gh pr ready`, which runs the spec and mutation hooks). A workflow step then posts `@codex review` from your account. If the run ends with the PR still a draft, or with no PR, the workflow comments saying so.
5. **Resume.** A comment or review on the PR while it's a draft starts a resume run: it handles the comments, works out from the branch which build steps are done (ticked tasks, verdict, policy review, archive, cost), finishes the rest and marks the PR ready. The kind of run depends only on the PR's state when the run starts, never on the comment's wording.
6. **Fix.** Review comments on the ready PR start fix runs, and so does a Codex review with findings (capped per PR). A comment that a check failed is enough: fix runs can read CI logs. You merge.

## Files

| Path | What it is |
|------|------------|
| `templates/.github/workflows/agent-plan.yml` | Label → branches and plan PR; comments and reviews on the plan PR → revision runs |
| `templates/.github/workflows/agent-build.yml` | Plan PR merged → build run and PR into `main`; comments, reviews and Codex findings → fix runs; asks Codex to review with your token |
| `templates/.github/agent-prompts/` | What each run is told: `frame.md` (rules for every run), `plan.md`, `revise.md`, `build.md`, `resume.md`, `fix.md` |
| `templates/scripts/agent_gate.py`, `templates/scripts/tests/test_agent_gate.py` | Decides from the GitHub event whether a run starts, and what it works on |
| `templates/scripts/cost_report.py` | `--record-ci`: a run records its own token usage in the change's `ci-usage.jsonl`; the report shows those lines as "Claude Code (CI)" rows |
| `templates/scripts/protected-paths.sh` | Also flags new or changed NuGet packages, which need `protected-ok` |
| `templates/docs/threat-model.md` | What could go wrong with agents in your repo, and what stops it; the policy review checks harness changes against it |

## Setup

1. Copy the files above and the "Agent runs from issues" section of `templates/AGENTS.md`. In `frame.md`, replace `<ApiProject>`.
2. Run `claude setup-token` in a terminal and add the token as the repo secret `CLAUDE_CODE_OAUTH_TOKEN`. Runs use your Claude subscription.
3. Install the Claude GitHub App on the repo (github.com/apps/claude, only this repository). Don't use `/install-github-app`: it adds its own workflow.
4. Create the `agent:plan` label.
5. Create a fine-grained personal access token for this repo only, with pull requests read and write and an expiry, and add it as `CODEX_REVIEW_TOKEN`. Without it, runs still work but you ask Codex for reviews yourself.
6. Optional repo variables: `AGENT_USERS` (comma-separated logins allowed to label and approve; the repo owner when unset) and `AGENT_MAX_CODEX_ROUNDS` (default 3).
7. Fill in `docs/threat-model.md` for your repo, then try a small, clearly scoped issue first.

## Why it's shaped this way

- **A plan PR, merged as the approval.** Reviewing a plan is cheaper than reviewing code built on a wrong plan, and a PR gives line comments, a history and a clear "approve" action (the merge). Plan-first gates are the common pattern for agents that work from issues.
- **Gates on GitHub logins, never email.** Labels and plan merges by `AGENT_USERS`; comments and reviews by anyone with write access; Codex only with findings and within the round cap. The agent's own comments never start a run.
- **One run per issue.** GitHub keeps only one waiting run per concurrency group and drops the others, so each run handles every comment that has no reply yet, not just the one that started it.
- **Draft first, ready when the checks pass.** A PR that exists from the first commit shows the build as it goes and gives a stuck build somewhere to be continued from. The spec and mutation checks gate `gh pr ready` instead of `gh pr create`, so "ready" still means they pass.
- **The PR's state decides the run, not the comment.** Draft means the build isn't finished, so a comment resumes it; ready means a comment asks for a fix. To steer it, change the state: mark the PR ready for a fix only, or convert it back to draft to have the build finished.
- **Same rules as local.** The prompts point at `AGENTS.md` rather than repeating it, so one change to the rules covers both ways of working.

## Lessons learned

- **Codex acts only for accounts connected to Codex.** It doesn't review PRs opened by the Claude app on its own, and it answers `@codex review` from `claude[bot]` with "create a Codex account". The request has to come from your account, hence `CODEX_REVIEW_TOKEN`.
- **Auto mode treats PR text as data.** A comment asking the agent to post something for another bot was denied. Instructions that must be followed belong in the prompt files, not in comments.
- **The action revokes its app token when it ends,** so pushes made after it wouldn't start CI. The agent records its cost and pushes itself; the run's last few turns aren't counted.
- **PRs opened by `claude[bot]` count as untrusted** to the action, which then blocks build and test commands. The workflows set `restrict_untrusted_prs: "false"`; the gate script decides who can start a run.
- **Fix runs must run the checks themselves.** The spec-check hook fires on `gh pr create`, which only build runs call. A fix run that skipped it pushed a red PR, and a failed check starts no run, so the fix prompt runs the format and spec checks before pushing.
- **Give each token only what its step needs.** `CODEX_REVIEW_TOKEN` has pull requests access only, so reading the branch through the API with it returned 403 and Codex wasn't asked again. The tip is read in its own step with the job token.
- **A build can end "success" with nothing to show.** One build was blocked by the spec-check hook on `gh pr create` after an hour's work and ended without a PR or a comment, ignoring its own "open a draft if you can't finish" instruction. Hence the draft PR at the start, the resume run, and a workflow step that comments when a build ends without a ready PR.
- **The agent opens the draft, not the workflow.** The job's own token can't open PRs unless the repo allows Actions to create them, and a PR it opened wouldn't start CI anyway.
- **Check your `.gitignore` before agents make migrations.** A general `*.designer.cs` rule also ignores EF migration Designer files, which hold the attribute EF finds the migration by. A migration made in CI would arrive without one and `database update` would skip it. Un-ignore `<ApiProject>/Migrations/*.Designer.cs` and commit the existing ones.
- **`gh` in the Claude step uses the app's token,** so `actions: read` on the job alone doesn't let the agent read CI logs. `additional_permissions: actions: read` turns on the action's CI tools, which use the job's token.
- **Any workflow on a branch can read the repo's secrets.** Check whether the Claude GitHub App has the Workflows permission; see T2 in the threat model.
- **Ending the turn ends a headless run.** Claude Code moved a mutation check that passed the Bash tool's 10-minute limit to the background, and the agent ended its turn to wait for it; nothing woke it up. The workflow turns background tasks off (`CLAUDE_CODE_DISABLE_BACKGROUND_TASKS`), lets one command run up to 50 minutes, and the prompt says to wait in the foreground.
- **The action's GitHub token lasts about an hour and isn't refreshed.** A 77-minute stretch of tests ended in one commit the agent couldn't push (401), and the run's work was lost. The agent now pushes after every commit, and a step after it pushes any commits it couldn't, with the job token.
- **Keep the transcript.** The action hides the agent's output, so a run that stopped early left no record of why. The workflow keeps the execution file as a 7-day artifact, with secrets masked, and quotes the agent's last message in its comment.
- **Check mutants per task, not at the end.** One large change (55 files) reached the end of its build with 56 surviving mutants and spent most of an hour on them, past the token and near the job timeout, on a 2-core runner that ran out of memory once. Checking each task's files as it finishes takes a minute or two and keeps survivors small; mutants of default values and log calls, which no test can usefully catch, are no longer counted. Large changes still take several runs: split big issues.
- **Measured on the source project:** three small issues, from label to PR into `main`, cost $0.49, $0.66 and $1.05 in API-equivalent tokens on Sonnet. A plan run cost about $0.17 to $0.19, a revision $0.12 to $0.15, and a build run $0.30 to $0.71.
