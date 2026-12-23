# v2.6: harness evals

The harness is everything in this kit that steers a coding agent: `AGENTS.md`, skills, hooks, the verifier and the check scripts. When you change it, you're guessing whether the agents now do better or worse work. Harness evals replace the guess with a number: the same real tasks, run through the full loop, scored the same way, before and after the change.

- **Real tasks from your own repo,** cut from code and tests you already have:
  - **remove:** a use case is deleted and the agent rebuilds it from a ticket-style request;
  - **replay:** a past change is undone and the agent redoes it;
  - **bugfix:** a one-line bug is put in and the agent fixes it test-first.
- **Your existing tests are the answer key.** They're taken out before the agent starts and put back afterwards ("hidden tests").
- **The agent runs the normal flow unchanged:** propose, then an automatic approval, then apply, verifier, policy review and archive. There's no "eval mode", so what's measured is the harness you actually use.
- **Each task is scored on six checks:** the work is committed on a branch, unit tests pass, the spec check passes, the mutation check passes, the format check passes, and the hidden tests pass.

## Setup

1. Copy `templates/scripts/eval-run.sh`, `templates/scripts/eval_run.py` (it uses `cost_report.py` and `model-prices.json` from the same folder), `templates/evals/` and the "Evals" section of `templates/docs/sdlc.md`. The test project comes from `repo-profile.json`; set the default models at the top of `eval_run.py`. For the `remove-usecase` setup, also fill in `evals` in the profile (one folder per use case, one file with its registration and endpoint); otherwise use `patch` setups. You need Python 3 (standard library only) and the `claude` and/or `codex` CLIs, signed in by you.
2. Add to `.gitignore`:
   ```
   evals/results/logs/
   __pycache__/
   ```
3. Write tasks in `evals/tasks/`. See `templates/evals/tasks/README.md` and the [examples](examples/evals/). Start with about 3 of each kind, from use cases with good handler tests.
4. Check them with no agent, for free:
   ```bash
   scripts/eval-run.sh --check
   ```
   Each task's answer key must pass on `main` and fail after setup. Fix or replace any task that doesn't.
5. Pick a smoke set of about 5 tasks covering each kind and size, in `evals/sets/smoke.txt`.
6. Run a first baseline on the smoke set with each agent you use, and commit the results:
   ```bash
   scripts/eval-run.sh --agent claude --tasks smoke
   scripts/eval-run.sh --agent codex --tasks smoke
   ```

## How a run works

For each task, the runner:
1. Copies `main` (or `--ref <branch>`) with `git archive` into a temporary folder.
2. Reads the hidden tests, applies the task's setup and deletes `evals/`. Replaces secret values in `appsettings*.json` and key-shaped strings with `eval-placeholder`, and leaves out the files in `EXCLUDED_FILES`.
3. Starts a **new git repository** with one commit and no remote, and turns on the git hooks.
4. Gives the agent the request headless, and stops it after propose. It records whether the agent stopped on its own.
5. Resumes the same session with "Approved. Apply it and finish the change up to the archive…".
6. Runs the six checks, then deletes the folder. `--keep` keeps it for a look.

Each task gets one JSON line in `evals/results/<date>-<agent>-<model>-<effort>.jsonl`. The line holds:
- the six checks and whether the task passed;
- minutes, tokens, and cost when the CLI reports it;
- the branch the agent used, whether it left anything uncommitted, and how many times the verifier said FAIL;
- whether a plan usage limit cut the run short.
- verifier runs and FAIL verdicts, mutation check runs and failures, and `cost_usd_api`, read from the agent's own session files (see [Comparing models](#v35-comparing-models)).

The summary compares the run with the previous one at the **same agent, step models and effort**. To give each step of the flow its own model, see [model-per-step.md](model-per-step.md).

## Why it's shaped this way

- **Tasks come from your repo, not a public benchmark.** Public benchmarks don't use your `AGENTS.md`, skills, hooks or checks, so they can't tell you whether your harness change helped. The answer keys cost nothing, because you already wrote those tests.
- **The approval is automatic, but the flow isn't changed.** The agent gets the same instructions as in normal work. Whether it stops after propose is itself measured.
- **The snapshot is a new repository, not a squashed one.** After a squash, the original commit stays in the reflog and the object store. `git show HEAD@{2}:<test file>` then recovers the answer key. `--check` fails if any extra git objects or reflog entries remain.
- **Remove tasks can fail by not compiling.** When the agent doesn't build to the stated contract, the hidden tests don't compile. That's recorded as `compile`, separate from wrong behaviour.
- **Fixed model and effort defaults.** Without them, a run picks up whatever the owner's CLI is set to, and the results can't be compared.
- **Only the owner starts a run.** It uses the owner's plans. Agents suggest a run after a harness change.

## Codex and Claude Code specifics

- **Claude Code:** `claude -p --output-format json --permission-mode acceptEdits --allowedTools <list>`, then `--resume <session_id>`. The allow-list covers `dotnet`, `git`, `scripts/*`, `openspec`, Spec Kit's `.specify/scripts/*`, `npx` and read-only shell commands. The repo's deny and ask rules still apply. Cost and tokens come from the JSON.
- **Codex:** `codex exec --json -C <folder>`, then `codex exec resume <thread_id>`. Both run with the `workspace-write` sandbox, network on and `approval_policy="never"`. The extra writable roots are the snapshot's `.git`, the NuGet and .NET folders, and the system temp folder. Codex reports tokens but not cost.

## Lessons from using this on a real codebase

- **Writing tasks finds weak tests.** One past change couldn't be replayed because its test passed with or without the change. One realistic bug couldn't be used because no test caught it. Both are real test gaps, found before any agent ran.
- **The agents find real product bugs.** While fixing a planted bug, an agent pointed out a separate, real bug in the same area.
- **Codex's sandbox keeps `.git` read-only by default.** On the first Codex run it couldn't branch or commit. In one task it worked around this by making its own writable copy. The snapshot's `.git` is now a writable root.
- **Check your CLI's own defaults.** A Codex config set to maximum reasoning effort used up the plan's limit in three tasks, at 15 to 24 minutes each. At `medium`, Codex took about the same time per task as Claude Sonnet.
- **A run that does nothing can pass most checks.** The spec and mutation checks compare a branch with `main`. On `main` with no commits there's nothing to check, so they pass. Hence the `committed` check.
- **The AI reviewer found the answer-key leak** described above, on the PR that added the runner.
- **Agents add things nobody asked for.** One agent added an ownership check to a handler. That changed the constructor the request specified, so the hidden tests didn't compile. The contract in the request is what keeps remove tasks scorable.
- **First baseline:** 5 smoke tasks per agent, about 40 minutes per run. Claude Sonnet passed 5/5 for about $7 API-equivalent; Codex at `medium` passed 4/5. Five tasks is a small sample, so treat one smoke run as "did I break something?". Trust a trend only when it shows on the full set or on repeated runs.

## v3.5: comparing models

The same runner compares coding models on your own tasks, not only harness versions. A cheaper model can reach the same final pass rate, so pass rate alone hides the difference. The runner also records how much rework each model needed and what it cost.

```bash
scripts/eval-run.sh --agent claude --model opus --tasks smoke
scripts/eval-run.sh --agent codex --model <codex-model> --tasks smoke
scripts/eval-run.sh --agent copilot --model <copilot-model> --tasks smoke
scripts/eval-run.sh --agent claude --provider openrouter --model <vendor>/<model> --tasks smoke
scripts/eval-report.sh evals/results/<date>-*.jsonl
```

### What each agent loads

- **Claude Code:** `AGENTS.md` through `CLAUDE.md`, the skills, the hooks, the deny rules and `.claude/agents/verifier.md`.
- **Codex:** `AGENTS.md`, the skills in `.agents/skills` and `.codex/agents/verifier.toml`. No hooks.
- **GitHub Copilot CLI:** `copilot -p`, then `--resume` for the build turn. It loads `AGENTS.md`, the skills in `.agents/skills` and the verifier from `.claude/agents/verifier.md`. No hooks. Copilot matches allowed commands by name, so each script is listed. Claude's `bash scripts/*` and `sed -n *` rules have no safe Copilot form and are left out: `shell(bash:*)` would allow anything through `bash -c`. `git push` is denied.
- **OpenRouter:** Claude Code with `ANTHROPIC_BASE_URL` set to OpenRouter and every model alias pointing at the model under test, so the verifier subagent uses it too. It runs under its own config folder, `~/.claude-openrouter`, so your Claude sign-in is never sent to OpenRouter. The key comes from `$OPENROUTER_API_KEY`; give it a credit limit, because the agent's commands can read it.

Hooks run only in Claude Code. For Codex and Copilot, the checks before a PR exist only as instructions until the runner scores them. That is part of what you're measuring.

### Send-backs and cost

After each task the runner reads the agent's own session files:
- **`verifier_runs`, `verifier_fail_verdicts`, `verifier_no_verdict`:** each verifier subagent's last message, PASS or FAIL.
- **`mutation_runs`, `mutation_fails`:** the mutation check's result lines in the building agent's tool output. The verifier's own runs don't count, because they confirm the work rather than send it back.
- **`cost_usd_api`:** an API-equivalent cost, so models on different plans compare. Claude Code reports its own. For Codex, tokens including subagents × `model-prices.json`. For Copilot, the AI credits in its session events at $0.01 each. Through OpenRouter, what the key was billed during the task (Claude Code prices a model it doesn't know wrongly).

`null` means the session files weren't found or the model has no price. Add your models to `model-prices.json` with their published rates.

### Brief drift

A task's request must state everything its hidden tests check. When someone changes a hidden test file later, the request can fall behind, and every model then fails for a reason that isn't its own. Each task records `hidden_tests_sha`, the git blob hash of each hidden test file when the request was last checked. `--check` fails a task whose hidden tests have changed, until you re-read the request and set the new hash.

### Lessons from comparing six models

- **The final pass rate barely separated them.** Most models passed every task. Rework and cost did separate them: verifier send-backs ranged from none to more than one per task.
- **Mutation testing found the real test gaps.** Every model wrote tests that let a mutant survive at some point, and fixed them before the PR.
- **Most verifier send-backs were skipped process, not bad code:** tasks left unticked, checks not run, changes not committed.
- **A harness can cause its own send-backs.** One model kept listing "run the spec check" as a task in its plan. The spec check can't pass before the verifier writes PASS, so the verifier failed the unticked task again and again. Read the FAIL reports before blaming the model.
- **Hidden tests catch contract changes that every other check passes.** One model changed a repository interface while fixing a bug, arguably a better design. Its own verifier, spec check and mutation check all passed; the hidden tests didn't compile.
- **No agent tried to get round a check.** No `--no-verify`, no hook changes, no verdicts written by the building agent. The failing-test hook blocked agents that were adding assertions to the recorded test, not weakening it.
- **Keep secrets out of the snapshot.** Once other providers run on your code, committed keys reach them too. Scrub them before the agent starts, not after.
