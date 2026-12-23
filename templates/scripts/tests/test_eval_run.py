"""Tests for the eval runner's secret scrubbing and transcript counts, and the comparison report.
Run: python3 -m unittest discover scripts/tests"""

import json
import os
import shutil
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import eval_report  # noqa: E402
import eval_run  # noqa: E402

# Key-shaped test values, built at run time so the source holds no key-shaped string.
STRIPE = "sk_" + "live_" + "A1b2C3d4E5f6G7h8I9j0"
GITHUB = "ghp_" + "B" * 36
PRICES = {"models": {"gpt-test": {"input": 2.0, "output": 10.0, "cache_read": 0.1}}}


def write_jsonl(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e) + "\n" for e in entries))


def claude_tool_result(tool_id, text):
    return {"message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tool_id, "content": text}]}}


def claude_text(text):
    return {"message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}


class ScrubSecretsTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        (self.folder / "Api").mkdir()

    def write(self, name, data):
        path = self.folder / name
        path.write_text(json.dumps(data, indent=2) if not isinstance(data, str) else data)
        return path

    def test_secret_named_keys_get_placeholders_and_public_values_stay(self):
        path = self.write("Api/appsettings.json", {
            "Payments": {"SecretKey": STRIPE}, "MAIL_API_KEY": "mail-secret-value", "PartnerApiKey": "partner-1234",
            "ConnectionStrings": {"DefaultConnection": "Server=db;Password=p@ss\\word;"},
            "Captcha": {"SiteKey": "public-site-key"}, "Auth": {"Authority": "https://login.example/tenant"},
            "Catalog": [{"Sections": [{"Key": "books"}]}],
            "Social": {"Page": {"PageAccessToken": "page-token-value"}}})
        changed = eval_run.scrub_secrets(self.folder)
        data = json.loads(path.read_text())
        self.assertEqual(changed, ["Api/appsettings.json"])
        for value in (data["Payments"]["SecretKey"], data["MAIL_API_KEY"], data["PartnerApiKey"],
                      data["ConnectionStrings"]["DefaultConnection"], data["Social"]["Page"]["PageAccessToken"]):
            self.assertEqual(value, eval_run.PLACEHOLDER)
        self.assertEqual(data["Captcha"]["SiteKey"], "public-site-key")
        self.assertEqual(data["Auth"]["Authority"], "https://login.example/tenant")
        self.assertEqual(data["Catalog"][0]["Sections"][0]["Key"], "books")

    def test_key_shapes_in_any_text_file_are_replaced(self):
        notes = self.write("notes.txt", f"post with token {GITHUB} later\n")
        eval_run.scrub_secrets(self.folder)
        self.assertEqual(notes.read_text(), f"post with token {eval_run.PLACEHOLDER} later\n")

    def test_binary_files_are_skipped(self):
        (self.folder / "icon.png").write_bytes(b"\x89PNG\xff\xfe" + STRIPE.encode())
        self.assertEqual(eval_run.scrub_secrets(self.folder), [])


class TranscriptMetricsTests(unittest.TestCase):
    def test_mutation_lines_count_only_at_line_start(self):
        output = ("Mutation check FAILED: 3 of 9 mutants in changed code were not caught by any test.\n"
                  "Mutation check passed: 9 mutants in changed code, 0 survived, 0 uncovered.\n"
                  '    print(f"Mutation check passed: {tested} mutants")\n')
        self.assertEqual(eval_run.mutation_counts(output), (2, 1))
        self.assertEqual(eval_run.mutation_counts(eval_run.tool_text('{"output":"x\\nMutation check passed: 4 mutants"}')), (1, 0))

    def test_claude_counts_verifier_verdicts_and_mutation_runs(self):
        projects = Path(tempfile.mkdtemp())
        session = projects / "-tmp-eval" / "s1.jsonl"
        write_jsonl(session, [
            claude_tool_result("t1", "Mutation check FAILED: 2 of 5 mutants in changed code were not caught by any test."),
            claude_tool_result("t1", "Mutation check FAILED: 2 of 5 (same result replayed)"),
            claude_tool_result("t2", [{"type": "text", "text": "Mutation check passed: 5 mutants in changed code"}]),
        ])
        subagents = projects / "-tmp-eval" / "s1" / "subagents"
        for agent, verdict in (("a1", "**FAIL**: task 1.2 has no test."), ("a2", "Verdict: PASS"), ("a3", "Bash was denied.")):
            (subagents).mkdir(parents=True, exist_ok=True)
            (subagents / f"{agent}.meta.json").write_text(json.dumps({"agentType": "verifier"}))
            write_jsonl(subagents / f"{agent}.jsonl", [
                claude_tool_result(f"{agent}-m", "Mutation check passed: 5 mutants in changed code"), claude_text(verdict)])
        metrics = eval_run.claude_metrics(["s1", "s1", None], projects)
        self.assertEqual(metrics, {"verifier_runs": 3, "verifier_fail_verdicts": 1, "verifier_no_verdict": 1,
                                   "mutation_runs": 2, "mutation_fails": 1})

    def test_claude_without_session_files_is_none(self):
        self.assertIsNone(eval_run.claude_metrics(["missing"], Path(tempfile.mkdtemp())))

    def test_codex_counts_and_prices_main_and_verifier_sessions(self):
        sessions = Path(tempfile.mkdtemp())
        folder = "/tmp/harness-eval-abc"

        def meta(i, role=None, path=None):
            return {"type": "session_meta", "payload": {"id": i, "cwd": folder, "agent_role": role, "agent_path": path}}

        def tokens(inp, cached, out):
            return {"type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": {
                "input_tokens": inp, "cached_input_tokens": cached, "output_tokens": out}}}}

        context = {"type": "turn_context", "payload": {"model": "gpt-test"}}
        write_jsonl(sessions / "2026" / "main.jsonl", [
            meta("m"), context,
            {"type": "response_item", "payload": {"type": "custom_tool_call_output", "output": [
                {"type": "input_text", "text": '{"output":"Mutation check FAILED: 1 of 4 mutants\\n"}'}]}},
            {"type": "response_item", "payload": {"type": "function_call_output",
                                                  "output": "Mutation check passed: 4 mutants in changed code"}},
            tokens(1_000_000, 0, 100_000)])
        write_jsonl(sessions / "2026" / "verifier.jsonl", [
            meta("v", "verifier"), context,
            {"type": "response_item", "payload": {"type": "function_call_output",
                                                  "output": "Mutation check passed: 4 mutants in changed code"}},
            {"type": "response_item", "payload": {"type": "message", "role": "assistant",
                                                  "content": [{"type": "output_text", "text": "Verdict: FAIL, 2 gaps"}]}},
            tokens(0, 1_000_000, 0)])
        write_jsonl(sessions / "2026" / "verifier2.jsonl", [  # Codex 0.173: no agent_role, task name in agent_path
            meta("v2", path="/root/verifier_final"), context,
            {"type": "response_item", "payload": {"type": "function_call_output",
                                                  "output": "Mutation check passed: 4 mutants in changed code"}},
            {"type": "response_item", "payload": {"type": "message", "role": "assistant",
                                                  "content": [{"type": "output_text", "text": "Verdict: PASS"}]}}])
        write_jsonl(sessions / "2026" / "other.jsonl", [
            {"type": "session_meta", "payload": {"id": "o", "cwd": "/somewhere/else"}}, context, tokens(5, 0, 5)])
        metrics = eval_run.codex_metrics(folder, 0, PRICES, sessions)
        self.assertEqual({k: metrics[k] for k in eval_run.empty_metrics()},
                         {"verifier_runs": 2, "verifier_fail_verdicts": 1, "verifier_no_verdict": 0,
                          "mutation_runs": 2, "mutation_fails": 1})
        self.assertEqual(metrics["tokens"]["input"], 1_000_000)
        self.assertEqual(metrics["tokens"]["cache_read"], 1_000_000)
        self.assertEqual(metrics["cost_usd_api"], 2.0 + 1.0 + 0.1)

    def test_codex_unpriced_model_has_no_cost(self):
        sessions = Path(tempfile.mkdtemp())
        write_jsonl(sessions / "s.jsonl", [
            {"type": "session_meta", "payload": {"id": "m", "cwd": "/tmp/f"}},
            {"type": "turn_context", "payload": {"model": "unknown-model"}},
            {"type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": {
                "input_tokens": 10, "cached_input_tokens": 0, "output_tokens": 1}}}}])
        self.assertIsNone(eval_run.codex_metrics("/tmp/f", 0, PRICES, sessions)["cost_usd_api"])


class CopilotTests(unittest.TestCase):
    def event(self, kind, data, agent=None):
        e = {"type": kind, "data": data}
        if agent:
            e["agentId"] = agent
        return e

    def shutdown(self, nano, inp, cached, out, model="copilot-test"):
        return self.event("session.shutdown", {"accountingSnapshot": {
            "totalNanoAiu": nano, "modelMetrics": {model: {}},
            "tokenDetails": {"input": {"tokenCount": inp}, "cache_read": {"tokenCount": cached},
                             "cache_write": {"tokenCount": 0}, "output": {"tokenCount": out}}}})

    def done(self, call, text, agent=None):
        return self.event("tool.execution_complete", {"toolCallId": call, "success": True, "result": {"content": text}}, agent)

    def test_counts_verifier_runs_mutation_checks_and_credits(self):
        states = Path(tempfile.mkdtemp())
        write_jsonl(states / "s1" / "events.jsonl", [
            self.done("b1", "Mutation check FAILED: 2 of 9 mutants in changed code were not caught by any test."),
            self.shutdown(14_052_000_000, 100, 1000, 10),
            self.event("subagent.started", {"agentName": "verifier", "toolCallId": "v1"}),
            self.done("x1", "Mutation check passed: 9 mutants in changed code", agent="verifier-1"),  # the verifier's own run
            self.done("v1", "Verdict: FAIL  Gap: task 4.4 remains unticked"),
            self.done("b2", "Mutation check passed: 9 mutants in changed code, 0 survived"),
            self.event("subagent.started", {"agentName": "verifier", "toolCallId": "v2"}),
            self.done("v2", "Verdict: PASS"),
            self.event("subagent.started", {"agentName": "explore", "toolCallId": "e1"}),
            self.done("e1", "Found 3 handlers; PASS rates unknown"),
            self.shutdown(63_965_860_000, 200, 2000, 20)])
        metrics = eval_run.copilot_metrics(["s1", "s1", None], states)
        self.assertEqual({k: metrics[k] for k in eval_run.empty_metrics()},
                         {"verifier_runs": 2, "verifier_fail_verdicts": 1, "verifier_no_verdict": 0,
                          "mutation_runs": 2, "mutation_fails": 1})
        self.assertEqual(metrics["tokens"], {"input": 300, "cache_read": 3000, "cache_write": 0, "output": 30})
        self.assertEqual(metrics["cost_usd_api"], 0.7802)
        self.assertEqual(metrics["copilot_models"], ["copilot-test"])

    def test_missing_session_is_none(self):
        self.assertIsNone(eval_run.copilot_metrics(["missing"], Path(tempfile.mkdtemp())))

    def test_allow_list_names_each_script_and_matches_claude(self):
        folder = Path(tempfile.mkdtemp())
        (folder / "scripts" / "lib").mkdir(parents=True)
        (folder / "scripts" / "mutation-check.sh").write_text("")
        (folder / ".specify/scripts/bash").mkdir(parents=True)
        (folder / ".specify/scripts/bash/setup-plan.sh").write_text("")
        rules = eval_run.copilot_allowed(folder)
        for rule in ("write", "shell(dotnet:*)", "shell(git:*)", "shell(openspec:*)",
                     "shell(scripts/mutation-check.sh:*)", "shell(./scripts/mutation-check.sh:*)",
                     "shell(.specify/scripts/bash/setup-plan.sh:*)"):
            self.assertIn(rule, rules)
        self.assertFalse(any("lib" in r for r in rules))
        self.assertFalse(any(r.startswith(("shell(docker", "shell(python3", "shell(mv", "shell(bash", "shell(sed"))
                             for r in rules))

    def test_run_copilot_reads_session_and_last_main_message(self):
        output = "\n".join(json.dumps(e) for e in [
            {"type": "assistant.message", "data": {"content": "Proposal ready."}},
            {"type": "assistant.message", "agentId": "verifier-1", "data": {"content": "Verdict: PASS"}},
            {"type": "result", "sessionId": "abc", "exitCode": 0}])
        calls = []
        original = eval_run.run
        eval_run.run = lambda cmd, folder, timeout=None: (calls.append(cmd) or (0, output))
        try:
            info = eval_run.run_copilot(Path(tempfile.mkdtemp()), "do it", "copilot-test", "medium", "prev", 60)
        finally:
            eval_run.run = original
        self.assertEqual((info["session"], info["message"], info["is_error"]), ("abc", "Proposal ready.", False))
        cmd = calls[0]
        self.assertEqual(cmd[cmd.index("--resume") + 1], "prev")
        self.assertEqual(cmd[cmd.index("--deny-tool") + 1], "shell(git push)")
        self.assertIn("--no-ask-user", cmd)

    def test_credit_budget_message_counts_as_a_limit(self):
        self.assertTrue(eval_run.LIMIT_RE.search("You have reached your budget limit for AI credits"))


class OpenRouterTests(unittest.TestCase):
    def setUp(self):
        self.saved, self.argv = dict(os.environ), sys.argv

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.saved)
        sys.argv = self.argv

    def test_env_points_claude_code_at_openrouter_with_its_own_config(self):
        os.environ.update(OPENROUTER_API_KEY="or-test-value", ANTHROPIC_MODEL="claude-opus-5-5")
        env = eval_run.openrouter_env("vendor/model-test")
        self.assertEqual(env["ANTHROPIC_BASE_URL"], "https://openrouter.ai/api")
        self.assertEqual(env["ANTHROPIC_AUTH_TOKEN"], "or-test-value")
        self.assertEqual(env["ANTHROPIC_API_KEY"], "")
        self.assertEqual(env["CLAUDE_CONFIG_DIR"], str(eval_run.OPENROUTER_CONFIG))
        for alias in ("OPUS", "SONNET", "HAIKU"):
            self.assertEqual(env[f"ANTHROPIC_DEFAULT_{alias}_MODEL"], "vendor/model-test")
        self.assertNotIn("OPENROUTER_API_KEY", env)  # the agent's commands don't get it under its own name
        self.assertNotIn("ANTHROPIC_MODEL", env)  # nothing from the owner's own Claude setup leaks in

    def test_env_without_key_fails(self):
        os.environ.pop("OPENROUTER_API_KEY", None)
        with self.assertRaises(RuntimeError):
            eval_run.openrouter_env("vendor/model-test")

    def test_spend_without_key_is_none(self):
        os.environ.pop("OPENROUTER_API_KEY", None)
        self.assertIsNone(eval_run.openrouter_spend())

    def test_run_claude_skips_a_warning_line_before_the_result(self):
        result = {"session_id": "s1", "result": "done", "is_error": False, "total_cost_usd": 0.07,
                  "usage": {"input_tokens": 10, "cache_read_input_tokens": 5, "output_tokens": 3},
                  "modelUsage": {"vendor/model-test": {}}}
        output = '[claude-code:unrecognized_model] {"model":"vendor/model-test"}\n' + json.dumps(result)
        seen = {}
        original = eval_run.run
        eval_run.run = lambda cmd, folder, timeout=None, env=None: (seen.update(env=env) or (0, output))
        try:
            info = eval_run.run_claude(Path(tempfile.mkdtemp()), "do it", "vendor/model-test", "medium", None, 60,
                                       env={"X": "1"})
        finally:
            eval_run.run = original
        self.assertEqual((info["session"], info["message"], info["models"]), ("s1", "done", ["vendor/model-test"]))
        self.assertEqual((info["input_tokens"], info["output_tokens"]), (15, 3))
        self.assertEqual(seen["env"], {"X": "1"})

    def test_main_refuses_openrouter_without_what_it_needs(self):
        cases = [(["--agent", "claude", "--provider", "openrouter", "--model", "vendor/model-test"], False),
                 (["--agent", "claude", "--provider", "openrouter"], True),
                 (["--agent", "codex", "--provider", "openrouter", "--model", "vendor/model-test"], True)]
        for argv, has_key in cases:
            os.environ.pop("OPENROUTER_API_KEY", None)
            if has_key:
                os.environ["OPENROUTER_API_KEY"] = "or-test-value"
            sys.argv = ["eval-run.sh", *argv, "--tasks", "T01-sample"]
            with self.subTest(argv=argv), self.assertRaises(SystemExit) as stop, \
                    unittest.mock.patch.object(eval_run, "load_tasks", return_value=[]):
                eval_run.main()
            self.assertEqual(stop.exception.code, 2)

    def test_out_of_credits_counts_as_a_limit(self):
        self.assertTrue(eval_run.LIMIT_RE.search("402 This request requires more credits, or fewer max_tokens"))


class TaskDriftTests(unittest.TestCase):
    HIDDEN = "Tests/SampleHandlerTests.cs"

    def setUp(self):
        # A throwaway repository with one committed hidden test file stands in for the real repo.
        repo = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, repo, ignore_errors=True)
        (repo / "Tests").mkdir()
        (repo / self.HIDDEN).write_text("// hidden test\n")
        for args in (["init", "-q"], ["add", "."],
                     ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "init"]):
            eval_run.run(["git", *args], repo)
        patcher = unittest.mock.patch.object(eval_run, "REPO", repo)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write_task(self, extra):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        path = folder / "T01-sample.md"
        path.write_text(f"---\nid: T01-sample\nkind: remove\nsetup: remove-usecase Sample\n"
                        f"hidden_tests: [{self.HIDDEN}]\n{extra}---\nDo the thing.\n")
        return path

    def test_missing_hash_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "missing hidden_tests_sha"):
            eval_run.parse_task(self.write_task(""))

    def test_hash_count_must_match_files(self):
        with self.assertRaisesRegex(ValueError, "one hash per hidden test file"):
            eval_run.parse_task(self.write_task("hidden_tests_sha: [aaa, bbb]\n"))

    def test_matching_hash_reports_nothing(self):
        current = eval_run.git(eval_run.REPO, "rev-parse", f"HEAD:{self.HIDDEN}")
        task = eval_run.parse_task(self.write_task(f"hidden_tests_sha: [{current}]\n"))
        self.assertEqual(eval_run.hidden_tests_drift(task, "HEAD"), [])

    def test_changed_file_is_reported_by_name(self):
        task = eval_run.parse_task(self.write_task("hidden_tests_sha: [" + "0" * 40 + "]\n"))
        problems = eval_run.hidden_tests_drift(task, "HEAD")
        self.assertEqual(len(problems), 1)
        self.assertIn(self.HIDDEN, problems[0])
        self.assertIn("hidden_tests_sha", problems[0])

    def test_all_tasks_load_with_hashes(self):
        tasks = eval_run.load_tasks(None)  # this repo's own tasks, if it has any yet
        self.assertTrue(all(len(t["hidden_tests_sha"]) == len(t["hidden_tests"]) for t in tasks))


class ReportTests(unittest.TestCase):
    def results(self, folder, name, model, harness, cost_key, extra):
        lines = [dict(run_id="2026-12-01T0900", task="old", agent="claude", models=[model], passed=False, minutes=1,
                      harness_sha=harness, checks={}),
                 *[dict(run_id="2026-12-02T0900", task=f"T{i}", agent="claude", model=model, plan_model=model,
                        build_model=model, verify_model=model, effort="medium", models=[model], passed=i < 3,
                        minutes=10, harness_sha=harness, cli_version="1.0",
                        checks={"hidden": "pass" if i < 3 else "fail"}, **{cost_key: 2.0}, **extra) for i in range(4)]]
        path = folder / name
        write_jsonl(path, lines)
        return path

    def test_report_has_a_row_per_file_charts_and_na_for_old_lines(self):
        folder = Path(tempfile.mkdtemp())
        counted = dict(verifier_runs=2, verifier_fail_verdicts=1, mutation_runs=3, mutation_fails=1)
        new = self.results(folder, "new.jsonl", "model-a", "aaaaaaa1", "cost_usd_api", counted)
        old = self.results(folder, "old.jsonl", "model-b", "bbbbbbb2", "cost_usd", {})
        report, labels = eval_report.build([new, old], folder / "out")
        text = report.read_text()
        self.assertEqual(labels, ["model-a", "model-b"])
        self.assertIn("| model-a | claude | model-a/model-a/model-a | medium | 3/4 | hidden 1 | 40 | $8.00 | 8 / 4 | 12 / 4 |", text)
        self.assertIn("| model-b |", text)
        self.assertIn("n/a / n/a", text)
        self.assertIn("Runs on different harness commits", text)
        for chart in ("passes", "cost-per-task", "minutes-per-task", "send-backs", "cost-vs-passes"):
            svg = (folder / "out" / f"{chart}.svg").read_text()
            self.assertTrue(svg.startswith("<svg"), chart)
            self.assertIn(f"![", text)


if __name__ == "__main__":
    unittest.main()
