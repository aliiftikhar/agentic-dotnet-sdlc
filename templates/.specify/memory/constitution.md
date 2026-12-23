# Constitution

Every Spec Kit command reads this file. It holds no rules of its own: it points to the files that do, so that specs, plans and code follow the same rules whichever tool or agent writes them. Add or change a rule in the file it belongs to, not here.

## Core Principles

### I. The code follows AGENTS.md

`AGENTS.md`, the `AGENTS.md` of each project a change touches, and the standards or guides they link say how code is structured, written and tested here. Specs, plans, tasks and code MUST follow them. Read the ones for the kind of code a change touches before planning it.

### II. The steps follow docs/sdlc.md

`docs/sdlc.md` says how a change goes from request to pull request: who approves what, the reviews, the checks and the verifier. Where a Spec Kit command says something else, `docs/sdlc.md` wins.

### III. The plan follows the planning rules

The "Rules" in `.agents/skills/change-plan/SKILL.md` say what a spec, a plan and a task list MUST contain. A plan that breaks one is a CRITICAL finding in an analysis.

## Governance

The repo owner changes the rules, in the files named above.
