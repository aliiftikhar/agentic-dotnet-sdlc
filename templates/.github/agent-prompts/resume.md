## Your task: finish the build of issue #{{ISSUE}} on draft PR #{{PR}}

You are on `{{BUILD_BRANCH}}`. PR #{{PR}} into `main` is still a draft: an earlier build run stopped before
marking it ready. A reviewer commented on it: {{TRIGGER}}. You don't remember the earlier run; the branch
and the PR are the record.

1. **Read the feedback first.** Read every comment and review on the PR that came after the agent's last
   reply and has no reply yet (`gh pr view {{PR}} --comments`; for a comment
   `gh api repos/{{REPO}}/issues/comments/<id>`; for a review `gh api repos/{{REPO}}/pulls/{{PR}}/reviews/<id>`
   and its `/comments`). It may answer a question the build stopped on, or say what to skip or change.
   Do what it asks unless it conflicts with the issue, the plan or AGENTS.md; then explain instead.
2. **Find where the build stopped**, from the branch, not from guesses:
   - `git log --oneline main..HEAD` and the PR's description (the earlier run may have said what's left);
<!-- kit:if openspec -->
   - the change folder, `openspec/changes/{{CHANGE}}/` or, once archived, `openspec/changes/archive/*-{{CHANGE}}/`:
     ticked tasks in `tasks.md`, `screenshots.md` or the screenshots for UI changes, `verification.md` and its
     `Verdict:` line, `policy-review.md`, and `cost.md`;
<!-- kit:end -->
<!-- kit:if speckit -->
   - the change folder, `specs/<number>-{{CHANGE}}/`: ticked tasks in `tasks.md`, `screenshots.md` or the
     screenshots for UI changes, `verification.md` and its `Verdict:` line, `policy-review.md`, and `cost.md`;
<!-- kit:end -->
<!-- kit:if none -->
   - the change folder, `changes/{{CHANGE}}/`: ticked tasks in `plan.md`, `screenshots.md` or the screenshots
     for UI changes, `verification.md` and its `Verdict:` line, `policy-review.md`, and `cost.md`;
<!-- kit:end -->
   - the PR's checks: read a failed check's log with the GitHub CI tools before changing code.
3. **Continue the build** from the first step in `.github/agent-prompts/build.md` that isn't done, through
   to the end, exactly as that file says: unticked tasks, screenshots, verifier, policy review, archive
   (with OpenSpec), cost, PR description. Don't redo finished steps unless the feedback asks for it or your changes make
   them out of date (new code after the verifier means running it again; UI changes after the screenshots
   mean retaking them).
4. **Mark the PR ready:** `gh pr ready {{PR}}`. The spec and mutation checks run first and block it if they
   fail; fix what they report, push and try again. If you still can't finish, leave it a draft and say why
   under "Notes for the reviewer".
5. Reply once on the PR, or on each review thread: what you did with the feedback, which steps you
   completed, and whether the PR is now ready. Don't comment `@codex review`: the workflow asks Codex once
   the PR is ready.
