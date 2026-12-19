"""Tests for tools/install.py. Run from the kit root: python3 -m unittest discover tools/tests"""
import contextlib
import io
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import install  # noqa: E402

KIT = Path(install.KIT)
KNOWN = {"openspec", "none", "claude", "codex", "mutation", "ui"}


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout


def new_repo():
    folder = Path(tempfile.mkdtemp(prefix="kit-target-"))
    git(folder, "init", "-q", "-b", "main")
    git(folder, "config", "user.email", "test@example.com")
    git(folder, "config", "user.name", "Test")
    return folder


def run(*args):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return install.main(list(args) + ["--json"])


class Render(unittest.TestCase):
    def render(self, text, active):
        return install.render_text(text, set(active), KNOWN, {})

    def test_if_else_end(self):
        text = "a\n# kit:if ui\nb\n# kit:else\nc\n# kit:end\nd\n"
        self.assertEqual(self.render(text, ["ui"]), "a\nb\nd\n")
        self.assertEqual(self.render(text, []), "a\nc\nd\n")

    def test_nested_and_comment_styles(self):
        text = "<!-- kit:if openspec -->\nx\n// kit:if mutation\ny\n// kit:end\n<!-- kit:end -->\nz\n"
        self.assertEqual(self.render(text, ["openspec", "mutation"]), "x\ny\nz\n")
        self.assertEqual(self.render(text, ["openspec"]), "x\nz\n")
        self.assertEqual(self.render(text, ["mutation"]), "z\n")

    def test_conditions(self):
        self.assertTrue(install.evaluate("claude & ui", {"claude", "ui"}, KNOWN))
        self.assertFalse(install.evaluate("claude & ui", {"claude"}, KNOWN))
        self.assertTrue(install.evaluate("mutation | ui", {"ui"}, KNOWN))
        self.assertTrue(install.evaluate("!codex", {"claude"}, KNOWN))
        with self.assertRaises(install.KitError):
            install.evaluate("typo", set(), KNOWN)

    def test_unbalanced_and_inline_markers_fail(self):
        for text in ["# kit:if ui\nx\n", "x\n# kit:end\n", "see <!-- kit:if ui --> here\n"]:
            with self.assertRaises(install.KitError):
                self.render(text, ["ui"])

    def test_placeholders_replaced(self):
        self.assertEqual(install.render_text("dotnet build <ApiProject>\n", set(), KNOWN, {"ApiProject": "Shop.Api"}),
                         "dotnet build Shop.Api\n")

    def test_json_trailing_commas_removed(self):
        self.assertEqual(json.loads(install.fix_json('{"a": [1, 2,\n], "b": 1,\n}', "x")), {"a": [1, 2], "b": 1})


class Kit(unittest.TestCase):
    def test_every_template_has_a_rule(self):
        kit = install.load_kit(KIT)
        for rel, _ in install.template_entries(KIT):
            install.rule_for(kit, rel)

    def test_every_combination_renders(self):
        kit = install.load_kit(KIT)
        modules = list(kit["options"]["modules"])
        for spec, agents in itertools.product(["openspec", "none"], [["claude"], ["codex"], ["claude", "codex"]]):
            for chosen in ([], modules, [m for m in modules if m != "agent-runs"], ["ui"], ["mutation"], ["migrations"]):
                if "agent-runs" in chosen and "claude" not in agents:
                    continue
                with self.subTest(spec=spec, agents=agents, modules=chosen):
                    choices, _ = install.resolve_choices(kit, spec, agents, list(chosen))
                    rendered = install.render_kit(KIT, choices, {})
                    for dest, entry in rendered.items():
                        if entry[0] == "file":
                            self.assertNotRegex(entry[1], r"kit:(if|else|end)\b", dest)

    def test_spec_choice_shapes_the_files(self):
        kit = install.load_kit(KIT)
        none, _ = install.resolve_choices(kit, "none", ["claude", "codex"], ["ui"])
        rendered = install.render_kit(KIT, none, {})
        self.assertIn(".agents/skills/change-plan/SKILL.md", rendered)
        self.assertIn(".claude/skills/change-plan", rendered)
        self.assertNotIn("openspec/config.yaml", rendered)
        self.assertIn("CHANGES_DIR=changes ", rendered["scripts/change-layout.sh"][1])
        self.assertNotIn("/opsx:", rendered["AGENTS.md"][1])
        openspec, _ = install.resolve_choices(kit, "openspec", ["claude"], [])
        rendered = install.render_kit(KIT, openspec, {})
        self.assertIn("openspec/config.yaml", rendered)
        self.assertNotIn(".agents/skills/change-plan/SKILL.md", rendered)
        self.assertNotIn(".codex/agents/verifier.toml", rendered)
        self.assertIn("CHANGES_DIR=openspec/changes ", rendered["scripts/change-layout.sh"][1])
        self.assertNotIn("mutation-check", rendered[".claude/settings.json"][1])

    def test_required_modules_added(self):
        kit = install.load_kit(KIT)
        choices, notes = install.resolve_choices(kit, None, ["claude"], ["agent-runs"])
        self.assertIn("cost-report", choices["modules"])
        self.assertTrue(notes)
        with self.assertRaises(install.KitError):
            install.resolve_choices(kit, None, ["codex"], ["agent-runs"])


class InstallAndUpdate(unittest.TestCase):
    def setUp(self):
        self.repo = new_repo()

    def tearDown(self):
        shutil.rmtree(self.repo, ignore_errors=True)

    def test_install_writes_manifest_and_links(self):
        self.assertEqual(run("--target", str(self.repo), "--spec", "none", "--modules", "usecase-pattern",
                             "--set", "ApiProject=Shop.Api", "--projects", "Shop.Api"), 0)
        manifest = json.loads((self.repo / install.MANIFEST).read_text())
        self.assertEqual(manifest["options"]["spec"], "none")
        self.assertEqual(manifest["values"], {"ApiProject": "Shop.Api"})
        self.assertTrue((self.repo / ".claude/skills/create-usecase").is_symlink())
        self.assertTrue((self.repo / ".claude/skills/create-usecase/SKILL.md").is_file())
        self.assertTrue(os.access(self.repo / "scripts/spec-check.sh", os.X_OK))
        self.assertIn("Shop.Api", (self.repo / "AGENTS.md").read_text())
        self.assertTrue((self.repo / "Shop.Api/AGENTS.md").is_file())
        self.assertEqual((self.repo / "Shop.Api/CLAUDE.md").read_text(), "@AGENTS.md\n")
        self.assertIn("__pycache__/", (self.repo / ".gitignore").read_text())
        self.assertEqual(run("--target", str(self.repo)), 2, "a second install without --update is refused")

    def test_existing_file_is_kept(self):
        (self.repo / ".editorconfig").write_text("root = true\n")
        run("--target", str(self.repo), "--modules", "")
        self.assertEqual((self.repo / ".editorconfig").read_text(), "root = true\n")
        self.assertTrue((self.repo / ".editorconfig.kit-new").is_file())
        manifest = json.loads((self.repo / install.MANIFEST).read_text())
        self.assertNotIn(".editorconfig", manifest["files"])

    def test_update_replaces_untouched_and_removes_dropped_module(self):
        run("--target", str(self.repo), "--modules", "mutation")
        self.assertTrue((self.repo / "scripts/mutation-check.sh").is_file())
        self.assertEqual(run("--target", str(self.repo), "--update", "--modules", ""), 0)
        self.assertFalse((self.repo / "scripts/mutation-check.sh").exists())
        self.assertNotIn("mutation-check", (self.repo / ".claude/settings.json").read_text())

    def test_update_keeps_edits_to_files_leaving_the_kit(self):
        run("--target", str(self.repo), "--modules", "mutation")
        script = self.repo / "scripts/mutation-check.sh"
        script.write_text(script.read_text() + "# mine\n")
        run("--target", str(self.repo), "--update", "--modules", "")
        self.assertTrue(script.is_file())

    def test_update_switches_spec_tool(self):
        run("--target", str(self.repo), "--spec", "openspec", "--modules", "")
        run("--target", str(self.repo), "--update", "--spec", "none")
        self.assertFalse((self.repo / "openspec/config.yaml").exists())
        self.assertIn("CHANGES_DIR=changes ", (self.repo / "scripts/change-layout.sh").read_text())


class ThreeWayUpdate(unittest.TestCase):
    """An update from an older kit commit merges the owner's edits with the kit's."""

    def setUp(self):
        self.kit = Path(tempfile.mkdtemp(prefix="kit-copy-"))
        shutil.copytree(KIT / "templates", self.kit / "templates", symlinks=True)
        shutil.copy(KIT / "kit.json", self.kit / "kit.json")
        git(self.kit, "init", "-q", "-b", "main")
        git(self.kit, "config", "user.email", "test@example.com")
        git(self.kit, "config", "user.name", "Test")
        git(self.kit, "add", "-A")
        git(self.kit, "commit", "-q", "-m", "v1")
        self.repo = new_repo()
        self.old_kit = install.KIT
        install.KIT = self.kit

    def tearDown(self):
        install.KIT = self.old_kit
        shutil.rmtree(self.kit, ignore_errors=True)
        shutil.rmtree(self.repo, ignore_errors=True)

    def kit_edit(self, rel, old, new):
        path = self.kit / "templates" / rel
        text = path.read_text()
        self.assertIn(old, text)
        path.write_text(text.replace(old, new, 1))
        git(self.kit, "commit", "-q", "-am", "v2")

    def test_owner_edit_and_kit_edit_merge(self):
        run("--target", str(self.repo), "--modules", "")
        agents = self.repo / "AGENTS.md"
        agents.write_text(agents.read_text().replace("## Code Style", "## Code Style\n\nOwner's own rule.", 1))
        self.kit_edit("AGENTS.md", "## Git Workflow", "## Git Workflow\n\nNew kit rule.")
        self.assertEqual(run("--target", str(self.repo), "--update"), 0)
        text = agents.read_text()
        self.assertIn("Owner's own rule.", text)
        self.assertIn("New kit rule.", text)
        self.assertNotIn("<<<<<<<", text)

    def test_conflict_is_left_in_the_file(self):
        run("--target", str(self.repo), "--modules", "")
        agents = self.repo / "AGENTS.md"
        agents.write_text(agents.read_text().replace("## Code Style", "## Owner Style", 1))
        self.kit_edit("AGENTS.md", "## Code Style", "## Kit Style")
        run("--target", str(self.repo), "--update")
        self.assertIn("<<<<<<< yours", agents.read_text())


class SpecCheckWithoutSpecTool(unittest.TestCase):
    """scripts/spec-check.sh in a repo installed with --spec none."""

    def setUp(self):
        self.repo = new_repo()
        run("--target", str(self.repo), "--spec", "none", "--agents", "codex", "--modules", "")
        (self.repo / "src").mkdir()
        (self.repo / "src/Order.cs").write_text("class Order {}\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "setup")
        git(self.repo, "switch", "-q", "-c", "add-note")

    def tearDown(self):
        shutil.rmtree(self.repo, ignore_errors=True)

    def check(self):
        result = subprocess.run(["scripts/spec-check.sh"], cwd=self.repo, capture_output=True, text=True)
        return result.returncode, result.stdout + result.stderr

    def plan(self, files):
        folder = self.repo / "changes/add-note"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "plan.md").write_text("# Add note\n\n## Files\n" + "".join(f"- `{f}`: change\n" for f in files))

    def test_code_without_plan_fails(self):
        (self.repo / "src/Order.cs").write_text("class Order { string Note; }\n")
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertIn("no change folder in changes/", out)

    def test_plan_must_name_every_file_and_verifier_must_pass(self):
        (self.repo / "src/Order.cs").write_text("class Order { string Note; }\n")
        (self.repo / "src/Note.cs").write_text("class Note {}\n")
        self.plan(["src/Order.cs"])
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertIn("src/Note.cs", out)
        self.assertIn("verification.md is missing", out)
        self.plan(["src/Order.cs", "src/Note.cs"])
        (self.repo / "changes/add-note/verification.md").write_text("# Verification\n\nVerdict: PASS\n")
        code, out = self.check()
        self.assertEqual(code, 0, out)


class SpecCheckWithOpenSpec(unittest.TestCase):
    """scripts/spec-check.sh keeps its OpenSpec behaviour, archived changes included."""

    def test_archived_change_passes(self):
        repo = new_repo()
        self.addCleanup(shutil.rmtree, repo, ignore_errors=True)
        run("--target", str(repo), "--spec", "openspec", "--agents", "codex", "--modules", "")
        (repo / "src").mkdir()
        (repo / "src/Order.cs").write_text("class Order {}\n")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "setup")
        git(repo, "switch", "-q", "-c", "add-note")
        (repo / "src/Order.cs").write_text("class Order { string Note; }\n")
        folder = repo / "openspec/changes/archive/2026-12-01-add-note"
        (folder / "specs/orders").mkdir(parents=True)
        (folder / "specs/orders/spec.md").write_text("#### Scenario: note\n")
        for doc in ("proposal.md", "design.md"):
            (folder / doc).write_text("x\n")
        (folder / "tasks.md").write_text("- [x] 1.1 `src/Order.cs`\n")
        result = subprocess.run(["scripts/spec-check.sh"], cwd=repo, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("verification.md is missing", result.stderr)
        (folder / "verification.md").write_text("Verdict: PASS WITH MANUAL CHECKS\n")
        result = subprocess.run(["scripts/spec-check.sh"], cwd=repo, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
