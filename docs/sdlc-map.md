# The agentic SDLC map

How a change moves through this kit, one column per stage.

For a one-picture overview, see [sdlc-at-a-glance.svg](sdlc-at-a-glance.svg). It's drawn by hand, so update it when a stage, a human gate or a headline check changes here.

**Two ways to run it** (the two lanes at the top):

- **On your machine** (blue): you pick an issue and drive Claude Code or Codex in your own session, step by step: propose, approve, apply, verify, archive, PR. This is how the kit has always worked.
- **From a label** (orange): you add `agent:plan` to an issue and Claude Code runs the same steps in GitHub Actions. It opens a plan PR you review and merge to approve, then builds, with the PR into `main` open as a draft from the start; your comments on the draft resume the build if it stops, and once it's ready your review comments and Codex's findings start fix runs. You only review and merge. See [agent-runs.md](agent-runs.md).

Both lanes go through the same six stages below, with the same rules, checks and gates. Orange points in the grid apply to agent runs only. Every stage has the same six rows:

- **Who** does the work.
- **Produces:** the files or artifacts that come out.
- **Rules:** the instructions the agent follows at this stage.
- **Fed by:** the context those rules draw on.
- **Checks:** what is actually verified at this stage, by tools or agents: tests, mutation testing, the verifier, policy review, AI code review.
- **Gates:** what stops a change from moving on: approvals, hooks, deny rules, scripts that must pass.

![Agentic SDLC map: two ways to run the flow (on your machine, or from an agent:plan label in GitHub Actions) above six stages (Request, Plan, Build, Check, PR and review, Merge and release) with who, produces, rules, fed by, checks and gates for each](sdlc-map.svg)

Everything on the map is in the kit as of v3. The green box under the grid is the harness loop: when the harness itself changes, the owner runs the harness evals ([docs/evals.md](evals.md)) and the results shape the rules every stage follows. When the source project gets ahead of the kit again, amber lines mark what comes in the next release and grey dashed lines what is planned but not built yet.

## Escape hatches

- **`no-spec`:** the owner exempts a small harness or config change from Plan and Check. Every other check still runs.
- **`protected-ok`:** the owner approves a change to CI, hooks, agent settings, scripts or migrations.
- Agents never add either label.

## Keeping it up to date

The map is drawn from [`sdlc-map.json`](sdlc-map.json). To change it, edit the JSON, then regenerate the SVG:

```bash
python3 tools/render-sdlc-map.py
```

- `loops` are drawn as arrows above the stage headers (e.g. review comments back to Build), `skips` as dashed arrows below the grid (e.g. `no-spec`). Each has `from`, `to` (stage numbers) and a short `label`. `harness_loop` is drawn as a box under the grid, with an arrow in from its `from` stage (`label_in`) and one back up into the Rules row (`label_out`); its `title` and `steps` are the box's text.
- `paths` is drawn above the stages: one lane per way of working (`style` `local` or `agent`), one box per stage in `steps`, with arrows along the lane. A step's optional `loop` is drawn as a dashed box inside it (e.g. comments starting revision runs). `note` is the line under the lanes.
- Each entry in a cell is one point, drawn as a bullet; long points wrap under their bullet, so don't split a point across entries.
- Start a point with `+` to mark it as arriving in the next release (drawn in amber).
- Start a point with `~` to mark it as planned (grey, dashed). Change it to `+` once it works on the source project.
- Start a point with `@` to mark it as applying to agent runs only (orange, like the agent lane).
- When a release ships, remove the `+` from its points and add a row to the changelog below.
- Commit the JSON and the SVG together.

## Changelog

| Release | What the map gained |
|---------|---------------------|
| v0 | Request, build on a branch, PR, AI review, owner merges |
| v1 | Git hooks, Stop hook, architecture tests, mutation check, CI |
| v2 | Plan stage (OpenSpec), skills, policy review, spec check, Deploy section in the PR |
| v2.5 | Verifier and the Check stage's verdict, failing-test-first bug fixes, deny rules, protected paths, format check, UI mock-ups and screenshots |
| v2.8 | PR and review: the cost report (`cost.md`, tokens and estimated cost per step and model), fed by the local agent logs |
| v3 | Two ways to run the flow: on your machine, or from an `agent:plan` label (plan PR, build run, fix runs in GitHub Actions); agent-only points in orange; the threat model in Check's rules; new packages gated by `protected-ok` |
| v3.1 | A simple overview, `sdlc-at-a-glance.svg`, in the README above the full map |
| v3.4 | Mutation check per task while building, file form (`mutation-check.sh <file>...`), repository classes skipped, default values and log calls not counted; agent runs keep long commands in the foreground, push after every commit, and the workflow pushes commits the agent couldn't push before its one-hour token expired; transcripts kept as 7-day artifacts, and the stop comment quotes the agent's last message |
| v3.3 | Build runs open a draft PR into `main` first and mark it ready at the end (checks on `gh pr ready`); comments on a draft start resume runs; the workflow comments when a build doesn't finish. Agents create EF migrations with the tool only, regenerated by the migration check in Build and CI; agents can't apply them |
| v3.5 | Harness evals: also run on GitHub Copilot CLI and on models through OpenRouter, count verifier send-backs and mutation failures, and compare models in a report |
| v4 | Plan stage: the spec tool is chosen at install, OpenSpec or a plain `plan.md` per change (`/change-plan`, `/change-apply`), checked the same way |
| v5 | Build: the repository's own rules decide how code is written, `repo-profile.json` gives the scripts their paths. Check: reviews first, the verifier last, and its verdict lapses when code changes |
| v5.1 | Plan stage: GitHub Spec Kit is a third spec tool, with the same single approval; its analyze step checks every plan before you see it |
