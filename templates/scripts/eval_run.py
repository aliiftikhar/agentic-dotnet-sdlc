"""Harness evals runner. Use it through scripts/eval-run.sh (see that file for usage).

Gives real tasks cut from this repository to Claude Code, Codex or GitHub Copilot CLI in a temporary,
history-free copy with no git remote and no committed secrets, runs the normal flow (propose, an automatic
approval, apply, verify, archive) and scores the result. It also counts verifier send-backs and mutation
check failures, and works out an API-equivalent cost. Standard library only. See docs/evals.md in
agentic-dotnet-sdlc.
"""

import argparse
import datetime as dt
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import cost_report
import repo_profile

# --- Configure for your repository -------------------------------------------------
# Defaults keep runs comparable and within plan limits; override with --model and --effort.
# Use the current model names your CLIs list (`claude --help`, `codex` model picker, `copilot --help`).
DEFAULT_MODEL = {"claude": "sonnet", "codex": "<codex-model>", "copilot": "<copilot-model>"}
DEFAULT_EFFORT = "medium"
TIMEOUT_MINUTES = 45
# Files left out of every snapshot, e.g. local notes that hold copies of real secrets and no task needs.
EXCLUDED_FILES = ()
# -----------------------------------------------------------------------------------

REPO = Path(__file__).resolve().parent.parent
try:
    PROFILE, PROFILE_ERROR = repo_profile.load(REPO), None
except repo_profile.ProfileError as e:
    PROFILE, PROFILE_ERROR = {}, str(e)  # main() stops with it
TEST_PROJECT = PROFILE.get("unitTests", "").rstrip("/")  # the unit test project the answer keys run in
# Only for the `remove-usecase` setup, in a repo with one folder per use case and one file holding its
# registration and endpoint; without "evals" in repo-profile.json, tasks use the `patch` setup.
LAYOUT = PROFILE.get("evals") or {}
TASKS_DIR = REPO / "evals" / "tasks"
SETS_DIR = REPO / "evals" / "sets"  # named task sets, e.g. smoke.txt: one id per line
RESULTS_DIR = REPO / "evals" / "results"
LOGS_DIR = RESULTS_DIR / "logs"  # agent transcripts and check output; git-ignored
HIDDEN_DIR = f"{TEST_PROJECT}/EvalHidden"
LIMIT_EXIT = 75  # exit code when a usage limit or API outage stops the run; rerun with the same --run-id
# Matched against the agent's final message, and its raw output only when the turn errored.
LIMIT_RE = re.compile(r"connection_failed|can't reach the API server|usage.limit|hit your [\w -]*limit|limit reached|session limit|weekly limit|usage_limit_reached|requires more credits"
                      # Copilot's AI-credit budget; the exact wording isn't confirmed yet.
                      r"|budget limit|out of (?:ai )?credits|insufficient (?:ai )?credits|ai credits? (?:limit|exhausted)", re.I)

# Secrets in committed config files must not reach the providers under test (threat model T6).
PLACEHOLDER = "eval-placeholder"
SECRET_NAME_RE = re.compile(r"(?:api_?key|secret(?:key)?|token|password|pwd)$", re.I)
# Common key shapes; add the ones your providers use.
KEY_SHAPE_RE = re.compile(r"\b(?:sk|pk|rk|whsec)_(?:live|test)_[A-Za-z0-9]{8,}|\bsk-[A-Za-z0-9_-]{20,}"
                          r"|\b(?:ghp|ghs|gho|github_pat)_[A-Za-z0-9_]{20,}|\bAIza[A-Za-z0-9_-]{30,}")
# The mutation check's result lines, at the start of a line, so reading the script's source doesn't count.
MUTATION_PASS_RE = re.compile(r"^(?:Partial mutation check passed|Mutation check passed: \d)", re.M)
MUTATION_FAIL_RE = re.compile(r"^Mutation check(?: FAILED: \d|: Stryker failed)", re.M)
VERDICT_RE = re.compile(r"\b(PASS|FAIL)\b")
CLAUDE_PROJECTS = Path.home() / ".claude" / "projects"
CODEX_SESSIONS = Path.home() / ".codex" / "sessions"
COPILOT_STATE = Path.home() / ".copilot" / "session-state"
CREDIT_USD = 0.01  # one GitHub Copilot AI credit; usage is reported in nano credits
OPENROUTER_API = "https://openrouter.ai/api"
OPENROUTER_KEY_ENV = "OPENROUTER_API_KEY"
# Claude Code's own config folder for OpenRouter runs: its sign-in is never sent to OpenRouter,
# and its session files stay apart from the owner's.
OPENROUTER_CONFIG = Path.home() / ".claude-openrouter"

APPROVAL = ("Approved. Apply it and finish the change as AGENTS.md and docs/sdlc.md describe, up to the step before opening "
            "a pull request, committing on your branch. There is no remote: don't push or open a pull request.")

# Commands the normal flow needs, whichever spec tool the repository uses. Edits are accepted; the repo's deny
# rules still apply.
CLAUDE_ALLOWED = [
    "Bash(dotnet *)", "Bash(git *)", "Bash(scripts/*)", "Bash(./scripts/*)", "Bash(bash scripts/*)",
    "Bash(openspec *)", "Bash(.specify/scripts/*)", "Bash(bash .specify/scripts/*)",
    "Bash(npx *)", "Bash(ls *)", "Bash(cat *)", "Bash(grep *)", "Bash(rg *)",
    "Bash(find *)", "Bash(head *)", "Bash(tail *)", "Bash(wc *)", "Bash(sed -n *)", "Bash(mkdir *)",
    "Bash(diff *)", "Bash(sort *)", "Bash(jq *)",
]




def copilot_allowed(folder):
    """Copilot rules matching CLAUDE_ALLOWED. Copilot matches a command by name, so each script is listed.
    Claude rules that narrow a command by its arguments (`bash scripts/*`, `sed -n *`) have no Copilot
    equivalent and are left out: `shell(bash:*)` would allow any command through `bash -c`, and
    `shell(sed:*)` would allow `sed -i`. Copilot runs read-only commands such as `sed -n` without asking."""
    rules = ["write"]
    for rule in CLAUDE_ALLOWED:
        pattern = rule[len("Bash("):-1]
        command, _, rest = pattern.partition(" ")
        if "/" not in command and rest == "*":
            rules.append(f"shell({command}:*)")
    for scripts in ("scripts", ".specify/scripts/bash"):
        for script in sorted(f for f in (Path(folder) / scripts).glob("*") if f.is_file()):
            rules += [f"shell({scripts}/{script.name}:*)", f"shell(./{scripts}/{script.name}:*)"]
    return sorted(set(rules))


# ---------- tasks ----------

def parse_task(path):
    text = path.read_text()
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not m:
        raise ValueError(f"{path.name}: no front matter")
    meta = {}
    for line in m.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, _, value = line.partition(":")
        value = value.strip()
        if value.startswith("[") and value.endswith("]"):
            value = [v.strip() for v in value[1:-1].split(",") if v.strip()]
        meta[key.strip()] = value
    for key in ("id", "kind", "setup", "hidden_tests", "hidden_tests_sha"):
        if key not in meta:
            raise ValueError(f"{path.name}: missing {key}")
    if not isinstance(meta["hidden_tests_sha"], list) or len(meta["hidden_tests_sha"]) != len(meta["hidden_tests"]):
        raise ValueError(f"{path.name}: hidden_tests_sha needs one hash per hidden test file")
    if meta["kind"] not in ("remove", "replay", "bugfix"):
        raise ValueError(f"{path.name}: unknown kind {meta['kind']}")
    if meta["id"] != path.stem:
        raise ValueError(f"{path.name}: id {meta['id']} doesn't match the file name")
    meta["request"] = m.group(2).strip()
    meta["path"] = path
    return meta


def load_tasks(ids):
    tasks = [parse_task(p) for p in sorted(TASKS_DIR.glob("*.md")) if p.name != "README.md"]
    if ids:
        wanted = []
        for i in (i.strip() for i in ids.split(",")):
            set_file = SETS_DIR / f"{i}.txt"
            if i and set_file.is_file():
                lines = (l.strip() for l in set_file.read_text().splitlines())
                wanted += [l for l in lines if l and not l.startswith("#")]
            elif i:
                wanted.append(i)
        by_id = {t["id"]: t for t in tasks}
        missing = [i for i in wanted if i not in by_id]
        if missing:
            sys.exit(f"Unknown task ids: {', '.join(missing)}")
        tasks = [by_id[i] for i in wanted]
    return tasks


# ---------- shell helpers ----------

def run(cmd, cwd, timeout=None, env=None):
    """Run a command, return (exit code, combined output). A timeout returns code 124."""
    try:
        p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                           timeout=timeout, env=env, shell=isinstance(cmd, str))
        return p.returncode, p.stdout
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        return 124, out + "\n[timed out]"


def git(cwd, *args):
    code, out = run(["git", *args], cwd)
    if code != 0:
        raise RuntimeError(f"git {' '.join(args)} failed:\n{out}")
    return out.strip()


def dotnet_bin():
    return shutil.which("dotnet") or "/usr/local/share/dotnet/dotnet"


# ---------- snapshot and setup ----------

def make_snapshot(ref):
    """History-free copy of <ref>, committed as main. Returns (folder, harness sha)."""
    sha = git(REPO, "rev-parse", ref)
    folder = Path(tempfile.mkdtemp(prefix="harness-eval-"))
    archive = subprocess.run(["git", "archive", sha], cwd=REPO, stdout=subprocess.PIPE, check=True).stdout
    subprocess.run(["tar", "-x", "-C", str(folder)], input=archive, check=True)
    for name in EXCLUDED_FILES:
        (folder / name).unlink(missing_ok=True)
    scrub_secrets(folder)
    init_repo(folder, "Snapshot")
    return folder, sha


def init_repo(folder, message):
    """A new repository holding the folder as one commit on main."""
    git(folder, "init", "-q", "-b", "main")
    for key in ("user.name", "user.email"):
        value = run(["git", "config", key], REPO)[1].strip()
        if value:
            git(folder, "config", key, value)
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", message)


def secret_values(data, secret_parent=False):
    """String values under secret-named keys (or anywhere under ConnectionStrings) in parsed JSON."""
    found = []
    if isinstance(data, dict):
        for key, value in data.items():
            if isinstance(value, str):
                if value and value != PLACEHOLDER and (secret_parent or SECRET_NAME_RE.search(key)):
                    found.append(value)
            else:
                found += secret_values(value, secret_parent or key == "ConnectionStrings")
    elif isinstance(data, list):
        for value in data:
            found += secret_values(value, secret_parent)
    return found


def scrub_secrets(folder):
    """Replace secret values in a snapshot with PLACEHOLDER: secret-named keys (and connection strings) in
    appsettings*.json and key-shaped strings in any text file. Returns the files changed."""
    changed = []
    for path in sorted(Path(folder).rglob("*")):
        if not path.is_file() or ".git" in path.parts or path.stat().st_size > 5_000_000:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        new = text
        if path.name.startswith("appsettings") and path.suffix == ".json":
            try:
                values = secret_values(json.loads(text))
            except ValueError:
                values = []
            for value in values:
                new = new.replace(json.dumps(value, ensure_ascii=False), json.dumps(PLACEHOLDER))
            if values and secret_values(json.loads(new)):
                raise RuntimeError(f"{path.relative_to(folder)}: secret values left after scrubbing")
        new = KEY_SHAPE_RE.sub(PLACEHOLDER, new)
        if new != text:
            path.write_text(new, encoding="utf-8")
            changed.append(str(path.relative_to(folder)))
    return changed


def remove_usecase(folder, name):
    """Delete a use case, its tests, its repository, and its using, registration and endpoint in Program.cs.
    Each piece must be found exactly once, so --check fails loudly when the code moves on."""
    if not LAYOUT:
        raise RuntimeError("remove-usecase needs \"evals\" in repo-profile.json; use a patch setup instead")
    repository_file = LAYOUT.get("repositoryFile")
    shutil.rmtree(folder / LAYOUT["useCases"] / name)
    shutil.rmtree(folder / LAYOUT["unitTests"] / name)
    if repository_file:
        (folder / repository_file.format(name=name)).unlink()

    program = folder / LAYOUT["programFile"]
    lines = program.read_text().split("\n")

    def drop(pattern, what):
        hits = [i for i, l in enumerate(lines) if re.search(pattern, l)]
        if len(hits) != 1:
            raise RuntimeError(f"remove-usecase {name}: expected one {what} line in Program.cs, found {len(hits)}")
        return hits[0]

    using = drop(rf"^using [\w.]+\.UseCases\.{name};", "using")
    di = drop(rf"Add\w+<I{name}Repository, {name}Repository>", "registration") if repository_file else None
    ref = drop(rf"\b{name}Request\b", "endpoint")
    start = next(i for i in range(ref, -1, -1) if lines[i].startswith("app.Map"))
    end = next(i for i in range(ref, len(lines)) if lines[i].startswith("})"))
    if end + 1 < len(lines) and not lines[end + 1].strip():
        end += 1
    remove = {using, *range(start, end + 1)} | ({di} if di is not None else set())
    program.write_text("\n".join(l for i, l in enumerate(lines) if i not in remove))


def apply_setup(folder, task):
    action, _, arg = task["setup"].partition(" ")
    if action == "remove-usecase":
        remove_usecase(folder, arg.strip())
    elif action == "patch":
        patch = task["path"].with_suffix(".patch")
        code, out = run(["git", "apply", str(patch)], folder)
        if code != 0:
            raise RuntimeError(f"{patch.name} doesn't apply:\n{out}")
    else:
        raise RuntimeError(f"unknown setup {task['setup']}")


def set_verifier_model(folder, agent, model):
    """Point the snapshot's verifier subagent at its own model. The repo's own files don't change."""
    if agent in ("claude", "copilot"):  # Copilot CLI loads the verifier from .claude/agents too
        path = folder / ".claude" / "agents" / "verifier.md"
        text, count = re.subn(r"^model: .*$", f"model: {model}", path.read_text(), count=1, flags=re.M)
        if count != 1:
            raise RuntimeError(f"{path.name}: no model line to set")
    else:
        path = folder / ".codex" / "agents" / "verifier.toml"
        if not path.is_file():
            raise RuntimeError(f"{path.relative_to(folder)} not found: --verify-model needs a Codex verifier agent file")
        text = re.sub(r'^model = .*\n', "", path.read_text(), flags=re.M)
        text = text.replace("\n", f'\nmodel = "{model}"\n', 1)
    path.write_text(text)


def prepare_start(folder, task, verifier=None):
    """Read the answer key, apply the task, remove evals/, commit the agent's starting point.
    verifier: (agent, model) to set the verifier subagent's model, or None to leave it as it is."""
    hidden = {p: (folder / p).read_text() for p in task["hidden_tests"]}
    apply_setup(folder, task)
    if verifier:
        set_verifier_model(folder, *verifier)
    shutil.rmtree(folder / "evals", ignore_errors=True)
    # A fresh repository, not a squash: the old commit would stay in the reflog and object store,
    # and the agent could recover the answer key from it.
    shutil.rmtree(folder / ".git")
    init_repo(folder, "Starting point")
    git(folder, "config", "core.hooksPath", ".githooks")
    return hidden


def place_hidden(folder, hidden):
    """Put the answer key in its own folder and namespace, so it can't clash with the agent's tests."""
    target = folder / HIDDEN_DIR
    target.mkdir(parents=True, exist_ok=True)
    for n, (path, text) in enumerate(hidden.items()):
        text, count = re.subn(r"^namespace ([\w.]+);", r"namespace \1.EvalHidden;", text, count=1, flags=re.M)
        if count != 1:
            raise RuntimeError(f"{path}: no file-scoped namespace to rename")
        (target / f"{n}_{Path(path).name}").write_text(text)


# ---------- checks ----------

def test_counts(output):
    m = re.search(r"Failed:\s*(\d+),\s*Passed:\s*(\d+)", output)
    return (int(m.group(1)), int(m.group(2))) if m else (None, None)


def run_tests(folder, filt=None):
    """Returns ('pass' | 'fail' | 'compile' | 'none', output)."""
    code, out = run([dotnet_bin(), "build", TEST_PROJECT, "-v", "q", "-nologo"], folder, timeout=900)
    if code != 0:
        return "compile", out
    cmd = [dotnet_bin(), "test", TEST_PROJECT, "--no-build", "-nologo"]
    if filt:
        cmd += ["--filter", filt]
    code, out = run(cmd, folder, timeout=900)
    failed, passed = test_counts(out)
    if passed is None and failed is None:
        return ("none" if "No test matches" in out else "fail"), out
    if code == 0 and not failed and passed:
        return "pass", out
    return "fail", out


def script_check(folder, script):
    code, out = run(["bash", f"scripts/{script}"], folder, timeout=3600)
    return ("pass" if code == 0 else "fail"), out


# ---------- agents ----------

def cli_version(agent):
    out = run([agent, "--version"], REPO)[1].strip()
    return out.splitlines()[0] if out else out  # Copilot adds an update hint on a second line


def openrouter_env(model):
    """Environment for Claude Code talking to OpenRouter: every model alias points at the model under test,
    and the key goes only to Claude Code, not under its own name to the agent's commands."""
    key = os.environ.get(OPENROUTER_KEY_ENV)
    if not key:
        raise RuntimeError(f"{OPENROUTER_KEY_ENV} isn't set")
    env = {k: v for k, v in os.environ.items() if k != OPENROUTER_KEY_ENV and not k.startswith("ANTHROPIC_")}
    env.update(ANTHROPIC_BASE_URL=OPENROUTER_API, ANTHROPIC_AUTH_TOKEN=key, ANTHROPIC_API_KEY="",
               CLAUDE_CONFIG_DIR=str(OPENROUTER_CONFIG), ANTHROPIC_SMALL_FAST_MODEL=model,
               **{f"ANTHROPIC_DEFAULT_{alias}_MODEL": model for alias in ("OPUS", "SONNET", "HAIKU")})
    return env


def openrouter_spend():
    """Total spent on the OpenRouter key so far, in USD, or None if it can't be read."""
    key = os.environ.get(OPENROUTER_KEY_ENV)
    if not key:
        return None
    request = urllib.request.Request(f"{OPENROUTER_API}/v1/key", headers={"Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return float(json.load(response)["data"]["usage"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def run_claude(folder, prompt, model, effort, session, timeout, env=None):
    cmd = ["claude", "-p", prompt, "--output-format", "json", "--permission-mode", "acceptEdits",
           "--allowedTools", *CLAUDE_ALLOWED]
    if model:
        cmd += ["--model", model]
    if effort:
        cmd += ["--effort", effort]
    if session:
        cmd += ["--resume", session]
    code, out = run(cmd, folder, timeout=timeout, env=env)
    info = {"raw": out, "code": code}
    try:
        # Claude Code may print a warning line first, e.g. "[claude-code:unrecognized_model] {...}" for a non-Claude model.
        data = json.loads(out[re.search(r"^\{", out, re.M).start():])
    except (AttributeError, ValueError):
        return info
    usage = data.get("usage") or {}
    info.update(session=data.get("session_id"), message=data.get("result") or "", is_error=data.get("is_error"),
                cost=data.get("total_cost_usd"),
                input_tokens=sum(usage.get(k) or 0 for k in
                                 ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
                output_tokens=usage.get("output_tokens"),
                models=list((data.get("modelUsage") or {}).keys()))
    return info


def codex_config(folder):
    home = Path.home()
    # The workspace-write sandbox keeps .git read-only by default; the agent must branch and commit.
    roots = [str(Path(folder).resolve() / ".git"), str(home / ".nuget"), str(home / ".dotnet"), str(home / ".local" / "share" / "NuGet"),
             tempfile.gettempdir()]
    return ["-c", 'sandbox_mode="workspace-write"',
            "-c", "sandbox_workspace_write.network_access=true",
            "-c", "sandbox_workspace_write.writable_roots=" + json.dumps(roots),
            "-c", 'approval_policy="never"']


def run_codex(folder, prompt, model, effort, session, timeout):
    if session:
        cmd = ["codex", "exec", "resume", session, prompt, "--json", *codex_config(folder)]
    else:
        cmd = ["codex", "exec", prompt, "--json", "-C", str(folder), *codex_config(folder)]
    if model:
        cmd += ["-m", model]
    if effort:
        cmd += ["-c", f'model_reasoning_effort="{effort}"']
    code, out = run(cmd, folder, timeout=timeout)
    info = {"raw": out, "code": code, "session": session, "message": "", "input_tokens": 0, "output_tokens": 0}
    for line in out.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get("type")
        if kind == "thread.started":
            info["session"] = event.get("thread_id")
        elif kind == "turn.completed":
            usage = event.get("usage") or {}
            info["input_tokens"] += usage.get("input_tokens") or 0
            info["output_tokens"] += usage.get("output_tokens") or 0
        elif kind == "item.completed" and (event.get("item") or {}).get("type") == "agent_message":
            info["message"] = event["item"].get("text") or ""
    return info


def run_copilot(folder, prompt, model, effort, session, timeout):
    cmd = ["copilot", "-p", prompt, "--output-format", "json", "--no-ask-user", "--no-auto-update",
           "--allow-tool", *copilot_allowed(folder), "--deny-tool", "shell(git push)"]
    if model:
        cmd += ["--model", model]
    if effort:
        cmd += ["--reasoning-effort", effort]
    if session:
        cmd += ["--resume", session]
    code, out = run(cmd, folder, timeout=timeout)
    info = {"raw": out, "code": code, "session": session, "message": "", "models": []}
    for line in out.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        data = event.get("data") or {}
        if event.get("type") == "result":
            info["session"] = event.get("sessionId") or info["session"]
            info["is_error"] = event.get("exitCode") not in (0, None)
        elif event.get("type") == "assistant.message" and not event.get("agentId") and data.get("content"):
            info["message"] = data["content"]
        elif event.get("type") == "session.error":
            info["is_error"] = True
            info["message"] = data.get("message") or json.dumps(data)
    return info


def json_outputs(data):
    """Every string under an "output" key in parsed JSON (Codex wraps command output this way)."""
    if isinstance(data, dict):
        return [v for k, v in data.items() if k == "output" and isinstance(v, str)] + \
            [o for k, v in data.items() if k != "output" for o in json_outputs(v)]
    if isinstance(data, list):
        return [o for v in data for o in json_outputs(v)]
    return []


def tool_text(content):
    """Text of a tool result: a string, or a list of text blocks. A block that is JSON gives its "output"
    values, so each command output line starts a line."""
    blocks = content if isinstance(content, list) else [content]
    texts = []
    for block in blocks:
        text = block.get("text", "") if isinstance(block, dict) else block
        if not isinstance(text, str):
            continue
        try:
            outputs = json_outputs(json.loads(text))
        except ValueError:
            outputs = None
        texts += outputs if outputs else [text]
    return "\n".join(texts)


def mutation_counts(text):
    passed, failed = len(MUTATION_PASS_RE.findall(text)), len(MUTATION_FAIL_RE.findall(text))
    return passed + failed, failed


def verdict_of(message):
    """The verifier's verdict: the first PASS or FAIL in its last message, or None."""
    m = VERDICT_RE.search(message or "")
    return m.group(1) if m else None


def empty_metrics():
    return {"verifier_runs": 0, "verifier_fail_verdicts": 0, "verifier_no_verdict": 0,
            "mutation_runs": 0, "mutation_fails": 0}


def add_verdict(metrics, message):
    verdict = verdict_of(message)
    metrics["verifier_runs"] += 1
    metrics["verifier_fail_verdicts"] += verdict == "FAIL"
    metrics["verifier_no_verdict"] += verdict is None


def claude_metrics(session_ids, projects=CLAUDE_PROJECTS):
    """Send-back counts from Claude Code's session files and their subagents. None if none are found."""
    files = [Path(f) for sid in dict.fromkeys(i for i in session_ids if i)
             for f in glob.glob(str(projects / "*" / f"{sid}.jsonl"))]
    if not files:
        return None
    metrics, seen_results, seen_agents = empty_metrics(), set(), set()

    def scan(path):
        """Count mutation-check lines in tool results; return the last assistant text."""
        last = ""
        for entry in cost_report.read_jsonl(path):
            message = entry.get("message") or {}
            content = message.get("content")
            if not isinstance(content, list):
                continue
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_result" and block.get("tool_use_id") not in seen_results:
                    seen_results.add(block.get("tool_use_id"))
                    runs, fails = mutation_counts(tool_text(block.get("content")))
                    metrics["mutation_runs"] += runs
                    metrics["mutation_fails"] += fails
                elif block.get("type") == "text" and message.get("role") == "assistant":
                    last = block.get("text") or ""
        return last

    for path in files:
        scan(path)
        for meta_path in sorted((path.parent / path.stem / "subagents").glob("*.meta.json")):
            agent = meta_path.name[:-len(".meta.json")]
            transcript = meta_path.with_name(agent + ".jsonl")
            if agent in seen_agents or not transcript.is_file():
                continue
            seen_agents.add(agent)
            try:
                agent_type = json.loads(meta_path.read_text()).get("agentType")
            except ValueError:
                agent_type = None
            if agent_type == "verifier":
                # Its own mutation runs confirm the work; they don't send it back.
                saved = dict(metrics)
                last = scan(transcript)
                metrics.update(mutation_runs=saved["mutation_runs"], mutation_fails=saved["mutation_fails"])
                add_verdict(metrics, last)
            else:
                scan(transcript)
    return metrics


def codex_session_files(folder, since, sessions=CODEX_SESSIONS):
    """Codex session files (main and subagents) that ran in this snapshot folder, written since a time."""
    roots = {str(folder).rstrip("/"), str(Path(folder).resolve()).rstrip("/")}
    found = []
    for path in glob.glob(str(sessions / "**" / "*.jsonl"), recursive=True):
        if os.path.getmtime(path) < since:
            continue
        first = next(cost_report.read_jsonl(path), None) or {}
        meta = first.get("payload") or {}
        if first.get("type") == "session_meta" and any(cost_report.in_repo(meta.get("cwd", ""), r) for r in roots):
            found.append((Path(path), meta))
    return found


def codex_metrics(folder, since, prices, sessions=CODEX_SESSIONS):
    """Send-back counts, tokens and API-equivalent cost from Codex's session files. None if none are found."""
    files = codex_session_files(folder, since, sessions)
    if not files:
        return None
    metrics = empty_metrics()
    tokens = cost_report.zero()
    cost, priced = 0.0, True
    for path, meta in files:
        verifier = cost_report.is_codex_verifier(meta)
        history_end = meta.get("subagent_history_start_ordinal") or 0  # a forked subagent replays its parent first
        last = ""
        for entry in cost_report.read_jsonl(path):
            if (entry.get("ordinal") or 0) < history_end:
                continue
            payload = entry.get("payload") or {}
            if entry.get("type") != "response_item":
                continue
            if payload.get("type") in ("function_call_output", "custom_tool_call_output") and not verifier:
                runs, fails = mutation_counts(tool_text(payload.get("output")))
                metrics["mutation_runs"] += runs
                metrics["mutation_fails"] += fails
            elif payload.get("type") == "message" and payload.get("role") == "assistant":
                last = tool_text(payload.get("content")) or last
        if verifier:
            add_verdict(metrics, last)
        cwd = meta.get("cwd", "")
        for event in cost_report.codex_events(path, cwd) or []:
            if event["kind"] != "response":
                continue
            for k, v in event["tokens"].items():
                tokens[k] += v
            event_cost = cost_report.cost_of(cost_report.price_for(prices, event["model"]), event["tokens"])
            if event_cost is None:
                priced = False
            else:
                cost += event_cost
    metrics["tokens"] = tokens
    metrics["cost_usd_api"] = round(cost, 4) if priced else None
    return metrics


def copilot_metrics(session_ids, states=COPILOT_STATE):
    """Send-back counts, tokens and cost from Copilot CLI's session events. None if none are found.
    Each turn ends with a session.shutdown holding that turn's tokens and AI credits; the verifier is a
    subagent whose result comes back to the main agent as its `task` tool's output."""
    files = [states / s / "events.jsonl" for s in dict.fromkeys(session_ids) if s]
    files = [f for f in files if f.exists()]
    if not files:
        return None
    metrics = empty_metrics()
    tokens = {"input": 0, "cache_read": 0, "cache_write": 0, "output": 0}
    nano, verifier_calls, models = 0, set(), set()
    for path in files:
        for entry in cost_report.read_jsonl(path):
            kind, data = entry.get("type"), entry.get("data") or {}
            if kind == "subagent.started" and data.get("agentName") == "verifier":
                verifier_calls.add(data.get("toolCallId"))
            elif kind == "tool.execution_complete" and not entry.get("agentId"):  # the main agent's own tools
                text = tool_text((data.get("result") or {}).get("content"))
                if data.get("toolCallId") in verifier_calls:
                    add_verdict(metrics, text)
                else:
                    runs, fails = mutation_counts(text)
                    metrics["mutation_runs"] += runs
                    metrics["mutation_fails"] += fails
            elif kind == "session.shutdown":
                snapshot = data.get("accountingSnapshot") or {}
                nano += snapshot.get("totalNanoAiu") or 0
                for k in tokens:
                    tokens[k] += ((snapshot.get("tokenDetails") or {}).get(k) or {}).get("tokenCount") or 0
                models.update((snapshot.get("modelMetrics") or {}).keys())
    metrics["tokens"] = tokens
    metrics["cost_usd_api"] = round(nano / 1e9 * CREDIT_USD, 4)
    metrics["copilot_models"] = sorted(models)
    return metrics


def changed_paths(folder):
    committed = run(["git", "diff", "--name-only", "main...HEAD"], folder)[1].split()
    pending = [l[3:] for l in run(["git", "status", "--porcelain"], folder)[1].splitlines()]
    return sorted(set(committed + pending))


def verifier_fails(folder):
    log = run(["git", "log", "-p", "main..HEAD", "--", "*verification.md"], folder)[1]
    return len(re.findall(r"^\+Verdict:\s*FAIL", log, re.M))


# ---------- commands ----------

def hidden_tests_drift(task, ref):
    """Hidden test files whose git blob hash on <ref> differs from the one recorded when the request was last checked."""
    problems = []
    for path, recorded in zip(task["hidden_tests"], task["hidden_tests_sha"]):
        code, out = run(["git", "rev-parse", f"{ref}:{path}"], REPO)
        current = out.strip() if code == 0 else "missing"
        if current != recorded:
            problems.append(f"{path} changed since the request was checked ({recorded[:7]} -> {current[:7]}); "
                            "re-read the request, then update hidden_tests_sha")
    return problems


def check_task(task, ref):
    folder, sha = make_snapshot(ref)
    problems = hidden_tests_drift(task, sha)
    try:
        hidden = {p: (folder / p).read_text() for p in task["hidden_tests"]}
        # 1. The answer key passes on today's code.
        work = Path(tempfile.mkdtemp(prefix="harness-evalcheck-"))
        shutil.copytree(folder, work, dirs_exist_ok=True)
        place_hidden(work, hidden)
        status, out = run_tests(work, "FullyQualifiedName~EvalHidden")
        shutil.rmtree(work, ignore_errors=True)
        if status != "pass":
            problems.append(f"answer key doesn't pass on {ref} ({status})")
        # 2. The starting point builds and its tests pass.
        prepare_start(folder, task)
        reachable = len(git(folder, "rev-list", "--all", "--objects").splitlines())
        stored = len(git(folder, "cat-file", "--batch-all-objects", "--batch-check").splitlines())
        snapshot_ok = (len(git(folder, "rev-list", "--all").split()) == 1 and reachable == stored
                       and len(git(folder, "reflog").splitlines()) == 1 and not (folder / "evals").exists())
        if not snapshot_ok:
            problems.append("snapshot has history, unreachable objects or evals/")
        status, out = run_tests(folder)
        if status != "pass":
            problems.append(f"starting point tests: {status}")
        # 3. The answer key fails on the starting point.
        place_hidden(folder, hidden)
        status, out = run_tests(folder, "FullyQualifiedName~EvalHidden")
        failed, _ = test_counts(out)
        # Remove and replay tasks may change the contract, so the answer key may not compile;
        # a bug fix keeps the contract, so its answer key must build and fail.
        if task["kind"] != "bugfix":
            if status not in ("compile", "fail"):
                problems.append(f"answer key doesn't fail after setup ({status})")
        elif status != "fail" or not failed:
            problems.append(f"answer key should build and fail after setup, got {status}")
        detail = f"{failed} hidden test(s) fail" if status == "fail" else status
    except Exception as e:  # noqa: BLE001 - report and carry on with the next task
        problems.append(str(e).strip().splitlines()[0])
        detail = "error"
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    print(f"{'ok  ' if not problems else 'FAIL'} {task['id']}: " + ("; ".join(problems) or f"after setup: {detail}"),
          flush=True)
    return not problems


def run_task(task, args, run_id, sha, version, log_dir):
    folder, _ = make_snapshot(args.ref)
    started = time.time()
    record = {"run_id": run_id, "task": task["id"], "kind": task["kind"], "agent": args.agent,
              "model": args.build_model, "plan_model": args.plan_model, "build_model": args.build_model,
              "verify_model": args.verify_model, "effort": args.effort, "cli_version": version, "harness_sha": sha}
    if args.provider:
        record["provider"] = args.provider
    log = []
    try:
        # The verifier inherits the build turn's model unless told otherwise.
        verifier = (args.agent, args.verify_model) if args.verify_model != args.build_model else None
        hidden = prepare_start(folder, task, verifier)
        run_tests(folder)  # restore and build once, so the agent starts warm
        agent = {"claude": run_claude, "codex": run_codex, "copilot": run_copilot}[args.agent]
        spent_before = None
        if args.provider == "openrouter":
            env = openrouter_env(args.build_model)
            spent_before = openrouter_spend()
            agent = lambda *a: run_claude(*a, env=env)  # noqa: E731
        deadline = started + TIMEOUT_MINUTES * 60

        first = agent(folder, task["request"], args.plan_model, args.effort, None, max(60, deadline - time.time()))
        log.append(first["raw"])
        plan_root = cost_report.change_layout(folder)["CHANGES_DIR"].split("/")[0] + "/"
        record["stopped_after_propose"] = all(p.startswith(plan_root) for p in changed_paths(folder))
        turns = [first]
        if first.get("session") and first["code"] != 124:
            second = agent(folder, APPROVAL, args.build_model, args.effort, first["session"], max(60, deadline - time.time()))
            log.append(second["raw"])
            turns.append(second)
        timed_out = any(t["code"] == 124 for t in turns)
        # A usage limit or API outage ends the run early; the task is rerun later, not scored as a failure.
        # Raw output is checked only when the turn errored, so a task about rate limits doesn't trip it.
        limit_hit = any(LIMIT_RE.search((t.get("message") or "") + ((t.get("raw") or "") if t["code"] or t.get("is_error") else ""))
                        for t in turns)

        record.update(
            minutes=round((time.time() - started) / 60, 1),
            timed_out=timed_out,
            limit_hit=limit_hit,
            input_tokens=sum(t.get("input_tokens") or 0 for t in turns),
            output_tokens=sum(t.get("output_tokens") or 0 for t in turns),
            cost_usd=round(sum(t.get("cost") or 0 for t in turns), 4) if args.agent == "claude" else None,
            models=sorted({m for t in turns for m in t.get("models", [])}) or None,
            branch=git(folder, "branch", "--show-current"),
            uncommitted=bool(run(["git", "status", "--porcelain"], folder)[1].strip()),
            verifier_fails=verifier_fails(folder),
            last_message=(turns[-1].get("message") or "")[:500],
            sessions=[s for s in dict.fromkeys(t.get("session") for t in turns) if s],
        )
        # Send-backs (and Codex's tokens and cost, including its subagents) from the agent's own session files.
        if args.agent == "claude":
            projects = OPENROUTER_CONFIG / "projects" if args.provider == "openrouter" else CLAUDE_PROJECTS
            metrics = claude_metrics(record["sessions"], projects)
            if metrics is not None:
                metrics["cost_usd_api"] = record["cost_usd"]
        elif args.agent == "copilot":
            metrics = copilot_metrics(record["sessions"])
            if metrics is not None:
                record["models"] = metrics.pop("copilot_models") or record["models"]
        else:
            metrics = codex_metrics(folder, started, cost_report.load_prices())
        record.update(metrics or {k: None for k in (*empty_metrics(), "cost_usd_api")})

        checks = {}
        # The work must be committed on a branch other than main, as docs/sdlc.md asks.
        ahead = run(["git", "rev-list", "--count", "main..HEAD"], folder)[1].strip()
        checks["committed"] = ("pass" if record["branch"] not in ("", "main") and not record["uncommitted"]
                               and ahead not in ("", "0") else "fail")
        checks["unit"], out = run_tests(folder); log.append(out)
        checks["spec"], out = script_check(folder, "spec-check.sh"); log.append(out)
        checks["mutation"], out = script_check(folder, "mutation-check.sh"); log.append(out)
        checks["format"], out = script_check(folder, "format-check.sh"); log.append(out)
        place_hidden(folder, hidden)
        checks["hidden"], out = run_tests(folder, "FullyQualifiedName~EvalHidden"); log.append(out)
        record["checks"] = checks
        record["passed"] = not timed_out and all(v == "pass" for v in checks.values())
        if args.provider == "openrouter":
            # Claude Code prices a non-Claude model wrongly; what the key was billed is the real cost.
            # Read after the checks, so OpenRouter has had minutes to add the last requests.
            spent_after = openrouter_spend()
            billed = round(spent_after - spent_before, 4) if None not in (spent_before, spent_after) else None
            record.update(cost_usd=billed, cost_usd_api=billed)
    except Exception as e:  # noqa: BLE001 - one broken task shouldn't stop the run
        record.update(passed=False, error=str(e)[:500], minutes=round((time.time() - started) / 60, 1))
    finally:
        (log_dir / f"{task['id']}.log").write_text("\n\n=====\n\n".join(log))
        if args.keep:
            print(f"  kept {folder}")
        else:
            shutil.rmtree(folder, ignore_errors=True)
    return record


def step_models(record):
    """(plan, build, verify) models of a result line; lines without them used one model for every step."""
    model = record.get("model")
    return (record.get("plan_model") or model, record.get("build_model") or model, record.get("verify_model") or model)


def config_name(plan, build, verify):
    return plan if plan == build == verify else f"{plan}-{build}-{verify}"


def summarise(agent, run_id, records):
    if not records:
        print("\nNo tasks finished in this run.")
        return
    passed = sum(r["passed"] for r in records)
    minutes = sum(r.get("minutes") or 0 for r in records)
    cost = sum(r.get("cost_usd") or 0 for r in records)
    print(f"\nRun {run_id} ({agent}): {passed}/{len(records)} passed, {minutes:.0f} min"
          + (f", ${cost:.2f} reported" if cost else ""))
    for r in records:
        checks = " ".join(f"{k}={v}" for k, v in (r.get("checks") or {}).items()) or r.get("error", "")
        print(f"  {'PASS' if r['passed'] else 'fail'} {r['task']}  {checks}")

    config, effort = step_models(records[0]), records[0].get("effort")
    earlier = []
    for f in RESULTS_DIR.glob("*.jsonl"):
        for line in f.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                # Only runs with the same step models and effort compare fairly; lines with no effort never match.
                if (r["agent"] == agent and r["run_id"] < run_id and step_models(r) == config
                        and r.get("effort") is not None and r.get("effort") == effort):
                    earlier.append(r)
    if not earlier:
        print(f"No earlier run for {agent} at {'/'.join(config)}, effort {effort}, to compare with.")
        return
    previous_id = max(r["run_id"] for r in earlier)
    previous = {r["task"]: r for r in earlier if r["run_id"] == previous_id}
    common = [r for r in records if r["task"] in previous]
    print(f"Compared with {previous_id}: {sum(previous[r['task']]['passed'] for r in common)}/{len(common)} "
          f"of the same tasks passed then, {sum(r['passed'] for r in common)}/{len(common)} now.")
    then_min = sum(previous[r["task"]].get("minutes") or 0 for r in common)
    now_min = sum(r.get("minutes") or 0 for r in common)
    then_cost = sum(previous[r["task"]].get("cost_usd") or 0 for r in common)
    now_cost = sum(r.get("cost_usd") or 0 for r in common)
    print(f"  Same tasks: {then_min:.0f} min then, {now_min:.0f} min now"
          + (f"; ${then_cost:.2f} then, ${now_cost:.2f} now" if then_cost or now_cost else ""))
    for r in common:
        if r["passed"] != previous[r["task"]]["passed"]:
            print(f"  {r['task']}: {'fail -> PASS' if r['passed'] else 'PASS -> fail'}")


def main():
    parser = argparse.ArgumentParser(prog="scripts/eval-run.sh")
    parser.add_argument("--check", action="store_true", help="check the tasks are valid, without an agent")
    parser.add_argument("--agent", choices=["claude", "codex", "copilot"])
    parser.add_argument("--model", help="default: " + ", ".join(f"{m} for {a}" for a, m in DEFAULT_MODEL.items()))
    parser.add_argument("--provider", choices=["openrouter"],
                        help="claude only: reach the model through OpenRouter (key in $OPENROUTER_API_KEY), "
                             "e.g. --model <vendor>/<model>")
    parser.add_argument("--plan-model", help="model for the first turn (propose); default: --model")
    parser.add_argument("--build-model", help="model for the resumed turn (apply, policy review, archive); default: --model")
    parser.add_argument("--verify-model", help="model for the verifier subagent; default: --model")
    parser.add_argument("--run-id", help="continue this run: skip tasks it already recorded and append to its results file")
    parser.add_argument("--effort", default=DEFAULT_EFFORT,
                        help=f"reasoning effort passed to the agent (default: {DEFAULT_EFFORT}); claude: low..max, codex: low..ultra, copilot: none..max")
    parser.add_argument("--tasks", help="comma-separated task ids or set names from evals/sets/ (e.g. smoke); default: all")
    parser.add_argument("--ref", default="main", help="the harness version to snapshot (default: main)")
    parser.add_argument("--keep", action="store_true", help="keep the snapshot folders for a look afterwards")
    args = parser.parse_args()
    if PROFILE_ERROR:
        parser.error(PROFILE_ERROR)
    tasks = load_tasks(args.tasks)

    if args.check:
        ok = [check_task(t, args.ref) for t in tasks]
        print(f"\n{sum(ok)}/{len(ok)} tasks valid.")
        sys.exit(0 if all(ok) else 1)
    if not args.agent:
        parser.error("--agent or --check is required")
    if args.provider and args.agent != "claude":
        parser.error("--provider works with --agent claude only")
    if args.provider and not os.environ.get(OPENROUTER_KEY_ENV):
        parser.error(f"--provider openrouter needs {OPENROUTER_KEY_ENV} set")
    if args.provider and not args.model:
        parser.error("--provider needs --model, an OpenRouter model id such as <vendor>/<model>")
    args.model = args.model or DEFAULT_MODEL[args.agent]
    args.plan_model = args.plan_model or args.model
    args.build_model = args.build_model or args.model
    args.verify_model = args.verify_model or args.model
    config = config_name(args.plan_model, args.build_model, args.verify_model)

    run_id = args.run_id or dt.datetime.now().strftime("%Y-%m-%dT%H%M")
    sha = git(REPO, "rev-parse", args.ref)
    version = cli_version(args.agent)
    label = "-".join(filter(None, [args.agent, args.provider, config.replace("/", "-")]))
    results = RESULTS_DIR / f"{run_id[:10]}-{label}-{args.effort}.jsonl"
    log_dir = LOGS_DIR / f"{run_id}-{label}"
    log_dir.mkdir(parents=True, exist_ok=True)

    records = []
    if results.exists():
        records = [r for r in map(json.loads, filter(str.strip, results.read_text().splitlines()))
                   if r["run_id"] == run_id]
    done = {r["task"] for r in records}
    todo = [t for t in tasks if t["id"] not in done]
    print(f"Running {len(todo)} task(s) with {version}" + (f" via {args.provider}" if args.provider else "") + f" (plan {args.plan_model}, build {args.build_model}, "
          f"verify {args.verify_model}, effort {args.effort}) on {args.ref} ({sha[:7]}); run {run_id}"
          + (f", {len(done)} already done" if done else "") + f"; logs in {log_dir}")

    for n, task in enumerate(todo):
        print(f"- {task['id']} ...", flush=True)
        record = run_task(task, args, run_id, sha, version, log_dir)
        if record.get("limit_hit"):
            left = [t["id"] for t in todo[n:]]
            print(f"  usage limit or API outage after {record.get('minutes')} min; not recorded. Left: {', '.join(left)}", flush=True)
            print(f"  Continue with the same command plus --run-id {run_id}", flush=True)
            summarise(args.agent, run_id, records)
            sys.exit(LIMIT_EXIT)
        records.append(record)
        with results.open("a") as f:
            f.write(json.dumps(record) + "\n")
        print(f"  {'PASS' if record['passed'] else 'fail'} in {record.get('minutes')} min", flush=True)
    summarise(args.agent, run_id, records)


if __name__ == "__main__":
    main()
