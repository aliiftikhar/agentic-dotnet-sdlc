# <ProjectName> — Architecture Guide

> Reference for developers and AI agents. Copy this file into the project folder as `AGENTS.md` and add a `CLAUDE.md` next to it containing `@AGENTS.md`. General code style and build/test commands live in the root `AGENTS.md`.

## Project Structure

```
<ProjectName>/
├── <Folder>/      # <what goes here>
└── <Folder>/      # <what goes here>
```

## Conventions

<The rules an agent must follow in this project: where new classes go, naming, patterns to copy, patterns not to copy. Keep it to what is true in the code today, and point to existing files as examples.>

## Adding a New <Feature/Use Case> — Checklist

1. <step>
2. <step>
3. Add or update unit tests
4. Run the build and tests (see the root `AGENTS.md`)
5. In a UI project: draw a mock-up with `scripts/ui-mockups.sh` before the code, and take screenshots with `scripts/ui-screenshots.sh` after it (see "UI changes" in the root `AGENTS.md`)

## Architecture Tests

`<UnitTestProject>/Architecture/ArchitectureTests.cs` checks these rules on every test run (locally and in CI):

- No use case imports types from another use case's folder.
- Every handler has a `<Handler>Tests` class.
- Every endpoint in `Program.cs` calls `.RequireAuthorization()`.

If one fails, fix the code. Don't add entries to the allow-lists without the repo owner's approval.

## Code Review Rules

<!-- The AI reviewer (e.g. Codex) follows this section. It only posts serious (P0/P1) findings,
     so keep to a few rules that matter. Leave formatting and lint to CI. Examples: -->

- **Endpoint auth:** Every endpoint must require authorization unless it is explicitly listed as public.
- **Tests:** A changed <handler/use case> must come with matching changes to its tests.
- **Data access:** Repository methods must stay literal database operations. Flag business decisions hidden inside them (existence checks that decide an outcome, silent no-ops, swallowed exceptions).
- **Mutation check:** A PR that changes mutation-tested folders must include the `scripts/mutation-check.sh` result ("0 survived, 0 uncovered") in its description. Repository classes (`*Repository.cs`) are outside the check, wherever they live; their integration tests cover them. Mutants of property default values and log calls aren't counted. The PR's result must come from the full run (no file arguments).
- **Migrations:** Flag a migration that drops or renames a column or table, changes a column's type, or makes a column non-nullable without a default: it can lose data or break the deployed app. Flag a model or `DbContext` change with no migration. Don't flag the generated code itself; `scripts/migration-check.sh` checks it came from the tool.
