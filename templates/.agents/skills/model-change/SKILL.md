---
name: model-change
description: Change an EF Core entity or DbContext in <ApiProject> (add, rename or remove a property or entity). Use when a spec or task changes stored data. Creates the migration with the EF tool, never by hand.
---

# Change the data model

You change the model and `DbContext`, then create the migration with the EF tool (see "Database Migrations" in `AGENTS.md`). The owner applies it.

1. **Find every use.** Search for the entity and property across every project before changing it. Responses, repositories and UI models that copy the field need updating too.
2. **Change the entity** in `<ApiProject>/Models/<Entity>.cs`, following the conventions in `<ApiProject>/AGENTS.md` (keys, JSON columns, defaults).
3. **Change the `DbContext`** only if configuration is needed (keys, JSON columns, indexes, defaults).
4. **Keep it backward-compatible** where you can: a new column is nullable or has a default, so existing rows and the currently deployed app keep working. If the change can't be backward-compatible (rename, drop, type change), say so in the design as a risk for the owner.
5. **Personal data:** if the new field holds personal data, note it in the spec so the `policy-review` skill picks it up.
6. **Create the migration with the tool**, after the model changes build: `dotnet tool restore`, then `dotnet ef migrations add <name-of-the-change> --project <ApiProject>`. One migration per change: to redo it, `dotnet ef migrations remove --project <ApiProject>` and add again. Never write, edit or delete files under `<ApiProject>/Migrations/` yourself, and never run `dotnet ef database update`. Commit the migration, its `.Designer.cs` and the snapshot, then run `scripts/migration-check.sh`. Name the three files in `tasks.md`.
7. **Update** the repositories, handlers and their tests that use the changed field (`handler-tests` skill), and integration tests for changed repositories.
8. **Flag it:** tick "Migration included" in the PR template, put "Apply the migration" first under Deploy, and say in the PR what the migration does and whether it can lose data.
