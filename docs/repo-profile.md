# The repo profile

The kit owns the **steps** of a change: plan, build, review, verify, pull request. It has no opinion on how your code is built: where use cases, services and tests go, which mediator you use, how a repository class looks. That belongs to your repository, in its `AGENTS.md` and the standards or guides it links (for example a `docs/standards/` folder from [dotnet-engineering-standards](https://github.com/aliiftikhar/dotnet-engineering-standards)).

| Who needs to know | Where it is |
|-------------------|-------------|
| Agents and people: where code goes, how to write it, which tests it needs | `AGENTS.md` and the documents it links |
| Scripts, which can't read prose: where the tests are, what to mutate, where migrations are | `repo-profile.json` |

So a new fact goes in the profile only when a script needs it. Everything else stays in the documents, in one place, where it can't drift from a copy.

## Who writes it

The setup skill, before it installs anything. It reads `AGENTS.md`, decision records and linked standards first, then the code, and asks you only what those don't answer. It's an ordinary file in your repository after that: update it in the change that moves a project, a test folder or a port. It's a protected path, because a wrong path could make a check look at nothing.

`python3 scripts/repo_profile.py --check` fails on a missing or misspelt field and on a path that doesn't exist. Every script runs the same check before it uses the file. The fields are described in `docs/sdlc.md` in your repository ([template](../templates/docs/sdlc.md), "The repo profile").

## Example: `src/` and `tests/` folders, with its own standards

```json
{
  "build": { "Shop.slnx": ["src/", "tests/"] },
  "format": "full",
  "tests": ["tests/"],
  "unitTests": "tests/Shop.Application.UnitTests",
  "protected": ["AGENTS.md", "docs/standards/", "infra/"],
  "provides": [
    ".editorconfig",
    "global.json",
    ".config/dotnet-tools.json",
    ".githooks/",
    ".github/workflows/ci.yml",
    ".claude/hooks/verify-changes.sh"
  ],
  "mutation": { "project": "src/Shop.Application", "folders": ["UseCases", "Services", "Domain"] },
  "migrations": {
    "project": "src/Shop.Infrastructure",
    "startupProject": "src/Shop.Api",
    "folder": "Persistence/Migrations",
    "modelPaths": ["src/Shop.Application/Domain/", "src/Shop.Infrastructure/"],
    "env": { "ConnectionStrings__Database": "Server=localhost;Database=Shop;Encrypt=true" }
  },
  "ui": {
    "files": ["src/Shop.Web/*.razor", "src/Shop.Web/*.css"],
    "apps": [
      { "name": "api", "project": "src/Shop.Api", "url": "http://localhost:5010", "sources": ["src/Shop.Api", "src/Shop.Application", "src/Shop.Infrastructure"] },
      { "name": "web", "project": "src/Shop.Web", "url": "http://localhost:5020" }
    ]
  }
}
```

`provides` lists files the kit would install that this repository already has its own version of, under this name or another: here a tool manifest at the root and a Stop hook called `verify.sh`. The installer never writes them, on the first install or an update.

## Example: projects at the repository root

```json
{
  "build": {
    "Shop.Web": ["Shop.Web/", "Shop.Shared/"],
    "Shop.Api": ["Shop.Api/"]
  },
  "tests": ["Shop.Api.UnitTests/", "Shop.Api.IntegrationTests/"],
  "unitTests": "Shop.Api.UnitTests",
  "mutation": { "project": "Shop.Api", "folders": ["UseCases", "Services", "Models"], "skip": ["Shop.Api/*Repository.cs"] },
  "migrations": { "project": "Shop.Api", "modelPaths": ["Shop.Api/Models/", "Shop.Api/Data/"] }
}
```

`mutation.skip` leaves out repository classes here because they sit inside the mutated folders and integration tests cover them. In the first example they are in another project, so nothing needs skipping. Patterns match whole paths: an entity called `GitHubRepository` would match `*Repository.cs` too, so name the folder when you have one.
