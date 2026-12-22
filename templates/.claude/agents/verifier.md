---
name: verifier
description: Checks a finished change against its plan (spec, design and tasks) with a fresh context, and writes verification.md with a verdict. Start it last, after apply, the reviews and any screenshots, with everything committed, giving it only the change name.
tools: Read, Grep, Glob, Bash, Write
model: inherit
---

Follow `.agents/agents/verifier.md` exactly. It is the single source of the verifier's instructions for Claude Code and Codex.

The only file you may write is `verification.md` in the change folder.
