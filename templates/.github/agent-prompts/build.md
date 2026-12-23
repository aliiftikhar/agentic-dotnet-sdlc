## Your task: build issue #{{ISSUE}}

The owner approved the plan by merging plan PR #{{PR}} into `{{BUILD_BRANCH}}`; that merge is the
approval to build. You are on `{{BUILD_BRANCH}}`, already updated from `main`. The plan PR's
conversation may hold answers to its open questions: read it with `gh pr view {{PR}} --comments`.

Follow the flow in docs/sdlc.md from apply onwards, exactly as in a local session:

0. **First, before any code:** open the PR into `main` as a draft, so the owner sees every commit as you
   go and can comment if the build stops. If `gh pr list --head {{BUILD_BRANCH}} --base main` already
   shows one, use it. Otherwise:
   `gh pr create --draft --base main --head {{BUILD_BRANCH}} --title "<issue title> (#{{ISSUE}})" --body-file <file>`,
   with "Closes #{{ISSUE}}", "Plan: #{{PR}}", "Made with: Claude Code (CI agent run)" and one line: the build
   is running and the PR stays a draft until it passes its checks. Push after each step below.
<!-- kit:if openspec -->
1. Implement the change with the `openspec-apply-change` skill, task by task, with the tests AGENTS.md
<!-- kit:else -->
1. Implement the change with the `change-apply` skill, task by task, with the tests AGENTS.md
<!-- kit:end -->
   asks for. Build and run the tests (commands in `AGENTS.md`). Commit and push each task as you finish it.
<!-- kit:if mutation -->
   After each task that changes code the mutation check covers, run
   `scripts/mutation-check.sh <that task's files>` and fix its survivors before the next task.
<!-- kit:end -->
2. Run the `policy-review` skill on the change and the diff, and any other review AGENTS.md asks for before a
   PR; fix or list the findings, and commit.
<!-- kit:if ui -->
3. For UI changes: commit the code, then take screenshots with `scripts/ui-screenshots.sh` and commit
   them, as docs/sdlc.md "UI changes" says. CI has no saved session, so signed-in pages show the guest view:
   take guest screenshots where they show the change, else write `screenshots.md` with a reason. The verifier
   compares them with the mock-ups, so they come first.
<!-- kit:end -->
4. With everything committed, run the `verifier` subagent; fix what it finds, commit and run it again until it
   passes. If a fix changes UI files, take the screenshots again first. Code changed after its verdict needs a new one.
<!-- kit:if openspec -->
5. Archive the change with the `openspec-archive-change` skill.
<!-- kit:end -->
<!-- kit:if speckit -->
5. There is no archive step: the change folder stays in `specs/`.
<!-- kit:end -->
<!-- kit:if none -->
5. There is no archive step: the change folder stays in `changes/{{CHANGE}}/`.
<!-- kit:end -->
6. Record the cost (see the rules, step "Build"), then `scripts/cost-report.sh {{CHANGE}}` and commit
   `ci-usage.jsonl` and `cost.md`. Push `{{BUILD_BRANCH}}`.
7. Fill in the draft PR's description: `gh pr edit <number> --body-file <file>`, with the PR template
   filled in, "Closes #{{ISSUE}}", "Plan: #{{PR}}", "Made with: Claude Code (CI agent run)", and the cost table.
8. Mark it ready: `gh pr ready <number>`. The spec and mutation checks run first and block it if they
   fail: fix what they report (for example, name every changed file in the plan), push, and try again.
   Don't comment `@codex review`: the workflow asks Codex from the owner's account once the PR is ready.

If you can't finish (failing tests you can't fix, a question the plan doesn't answer, a check that
needs the owner), push what you have, leave the PR as a draft, and say in its description, under
"Notes for the reviewer", what's done, what's left and why. The owner's comment on the draft starts a
run that continues from there.
