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
KNOWN = {"openspec", "speckit", "none", "claude", "codex", "mutation", "ui"}


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout


PROFILE = {
    "build": {"Shop.Api": ["Shop.Api/"]},
    "tests": ["Shop.Tests/"],
    "unitTests": "Shop.Tests",
    "mutation": {"project": "Shop.Api", "folders": ["UseCases"], "skip": ["*Repository.cs"]},
    "migrations": {"project": "Shop.Api"},
    "ui": {"files": ["Shop.Web/*.razor"]},
}


def write_profile(folder, **changes):
    (folder / "repo-profile.json").write_text(json.dumps({**PROFILE, **changes}, indent=2) + "\n")


def new_repo():
    folder = Path(tempfile.mkdtemp(prefix="kit-target-"))
    git(folder, "init", "-q", "-b", "main")
    git(folder, "config", "user.email", "test@example.com")
    git(folder, "config", "user.name", "Test")
    (folder / "Shop.Api/UseCases").mkdir(parents=True)
    (folder / "Shop.Api/UseCases/GetOrder.cs").write_text("class GetOrder {}\n")
    (folder / "Shop.Api/Shop.Api.csproj").write_text("<Project />\n")
    (folder / "Shop.Tests").mkdir()
    (folder / "Shop.Tests/Shop.Tests.csproj").write_text("<Project />\n")
    write_profile(folder)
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
        for spec, agents in itertools.product(kit["options"]["spec"]["choices"], [["claude"], ["codex"], ["claude", "codex"]]):
            for chosen in ([], modules, [m for m in modules if m != "agent-runs"], ["ui"], ["mutation"], ["migrations"]):
                if "agent-runs" in chosen and "claude" not in agents:
                    continue
                with self.subTest(spec=spec, agents=agents, modules=chosen):
                    choices, _ = install.resolve_choices(kit, spec, agents, list(chosen))
                    rendered = install.render_kit(KIT, choices, {})
                    for dest, entry in rendered.items():
                        if entry[0] == "file":
                            self.assertNotRegex(entry[1], r"kit:(if|else|end)\b", dest)
                            if dest.endswith("SKILL.md"):
                                self.assertRegex(entry[1], r"\A---\nname: \S+\ndescription: [^\n]+\n---\n", dest)

    def test_instructions_name_only_the_chosen_spec_tool(self):
        kit = install.load_kit(KIT)
        words = {"openspec": r"openspec|opsx", "speckit": r"spec ?kit|specify|specs/<number>", "none": r"changes/<name>/plan\.md"}
        for spec in words:
            choices, _ = install.resolve_choices(kit, spec, ["claude", "codex"], list(kit["options"]["modules"]))
            rendered = install.render_kit(KIT, choices, {})
            for dest in ("AGENTS.md", "CLAUDE.md", "docs/sdlc.md", ".agents/agents/verifier.md", ".github/pull_request_template.md",
                         ".github/agent-prompts/plan.md", ".github/agent-prompts/revise.md", ".github/agent-prompts/build.md"):
                for other in set(words) - {spec}:
                    with self.subTest(spec=spec, file=dest, other=other):
                        self.assertNotRegex(rendered[dest][1].lower(), words[other])

    def test_spec_choice_shapes_the_files(self):
        kit = install.load_kit(KIT)
        none, _ = install.resolve_choices(kit, "none", ["claude", "codex"], ["ui"])
        rendered = install.render_kit(KIT, none, {})
        self.assertIn(".agents/skills/change-plan/SKILL.md", rendered)
        self.assertIn(".claude/skills/change-plan", rendered)
        self.assertNotIn("openspec/config.yaml", rendered)
        self.assertIn("CHANGES_DIR=changes ", rendered["scripts/change-layout.sh"][1])
        self.assertNotIn("/opsx:", rendered["AGENTS.md"][1])
        self.assertNotIn(".specify/memory/constitution.md", rendered)
        self.assertNotIn(".specify", rendered["scripts/protected-paths.sh"][1])
        speckit, _ = install.resolve_choices(kit, "speckit", ["claude", "codex"], ["ui"])
        rendered = install.render_kit(KIT, speckit, {})
        self.assertIn(".specify/memory/constitution.md", rendered)
        self.assertIn(".claude/skills/change-plan", rendered)
        self.assertNotIn("openspec/config.yaml", rendered)
        self.assertIn("speckit-specify", rendered[".agents/skills/change-plan/SKILL.md"][1])
        self.assertIn("speckit-implement", rendered[".agents/skills/change-apply/SKILL.md"][1])
        self.assertIn("CHANGES_DIR=specs ", rendered["scripts/change-layout.sh"][1])
        self.assertIn("  .specify/\n", rendered["scripts/protected-paths.sh"][1])
        ask = json.loads(rendered[".claude/settings.json"][1])["permissions"]["ask"]
        self.assertIn("Edit(/.specify/extensions/**)", ask)
        for rule in ("Edit(/.specify/**)", "Edit(/.specify/*/**)"):
            self.assertNotIn(rule, ask, "both also match .specify/feature.json, which the skills write")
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
        self.assertEqual(run("--target", str(self.repo), "--spec", "none", "--modules", "mutation,migrations",
                             "--set", "EfCoreVersion=11.0.1", "--projects", "Shop.Api"), 0)
        manifest = json.loads((self.repo / install.MANIFEST).read_text())
        self.assertEqual(manifest["options"]["spec"], "none")
        self.assertEqual(manifest["values"], {"EfCoreVersion": "11.0.1"})
        self.assertTrue((self.repo / ".claude/skills/change-plan").is_symlink())
        self.assertTrue((self.repo / ".claude/skills/change-plan/SKILL.md").is_file())
        self.assertTrue(os.access(self.repo / "scripts/spec-check.sh", os.X_OK))
        stryker = json.loads((self.repo / "Shop.Tests/stryker-config.json").read_text())["stryker-config"]
        self.assertEqual(stryker["project"], "Shop.Api.csproj")
        self.assertEqual(stryker["mutate"], ["**/UseCases/**/*.cs"])
        self.assertIn("Edit(/Shop.Api/Migrations/**)", (self.repo / ".claude/settings.json").read_text())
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

    def test_needs_a_valid_profile(self):
        (self.repo / "repo-profile.json").unlink()
        self.assertEqual(run("--target", str(self.repo), "--modules", ""), 1)
        write_profile(self.repo, tests=["No.Such.Tests/"])
        self.assertEqual(run("--target", str(self.repo), "--modules", ""), 1)
        self.assertFalse((self.repo / install.MANIFEST).exists())

    def test_module_needs_its_profile_section(self):
        profile = {k: v for k, v in PROFILE.items() if k != "mutation"}
        (self.repo / "repo-profile.json").write_text(json.dumps(profile))
        self.assertEqual(run("--target", str(self.repo), "--modules", "mutation"), 1)

    def test_provided_files_are_never_written(self):
        write_profile(self.repo, provides=[".githooks/", ".github/workflows/ci.yml", ".config/dotnet-tools.json"])
        for args in ([], ["--update"]):
            self.assertEqual(run("--target", str(self.repo), "--modules", "mutation", *args), 0)
            for path in (".githooks/pre-commit", ".github/workflows/ci.yml", ".config/dotnet-tools.json"):
                self.assertFalse((self.repo / path).exists(), path)
                self.assertFalse((self.repo / (path + ".kit-new")).exists(), path)
        self.assertTrue((self.repo / ".github/workflows/spec-check.yml").is_file())

    def test_deleted_file_stays_deleted(self):
        run("--target", str(self.repo), "--modules", "")
        (self.repo / ".github/workflows/ci.yml").unlink()
        for _ in range(2):
            run("--target", str(self.repo), "--update")
            self.assertFalse((self.repo / ".github/workflows/ci.yml").exists())

    def test_merged_file_is_not_offered_again(self):
        (self.repo / "AGENTS.md").write_text("# Mine\n")
        run("--target", str(self.repo), "--modules", "")
        (self.repo / "AGENTS.md.kit-new").unlink()
        for _ in range(2):
            run("--target", str(self.repo), "--update")
            self.assertFalse((self.repo / "AGENTS.md.kit-new").exists())
        self.assertEqual((self.repo / "AGENTS.md").read_text(), "# Mine\n")

    def test_retired_module_leaves_its_files(self):
        run("--target", str(self.repo), "--modules", "")
        skill = self.repo / ".agents/skills/create-usecase/SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("use cases\n")
        path = self.repo / install.MANIFEST
        manifest = json.loads(path.read_text())
        manifest["options"]["modules"] = ["usecase-pattern"]
        manifest["files"][".agents/skills/create-usecase/SKILL.md"] = install.current_digest(skill)
        path.write_text(json.dumps(manifest))
        self.assertEqual(run("--target", str(self.repo), "--update"), 0)
        self.assertTrue(skill.is_file())
        self.assertNotIn(".agents/skills/create-usecase/SKILL.md", json.loads(path.read_text())["files"])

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
        run("--target", str(self.repo), "--update", "--spec", "speckit")
        self.assertIn("CHANGES_DIR=specs ", (self.repo / "scripts/change-layout.sh").read_text())
        self.assertIn("speckit-specify", (self.repo / ".agents/skills/change-plan/SKILL.md").read_text())
        self.assertTrue((self.repo / ".specify/memory/constitution.md").is_file())

    def test_own_constitution_is_kept(self):
        own = self.repo / ".specify/memory/constitution.md"
        own.parent.mkdir(parents=True)
        own.write_text("# Ours\n")
        run("--target", str(self.repo), "--spec", "speckit", "--modules", "")
        self.assertEqual(own.read_text(), "# Ours\n")
        self.assertTrue(own.with_name("constitution.md.kit-new").is_file())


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
        self.kit_edit("AGENTS.md", "## Review guidelines", "## Review guidelines\n\nNew kit rule.")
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
        self.verify()
        code, out = self.check()
        self.assertEqual(code, 0, out)

    def verify(self):
        """Commit everything, then record a passing verdict on that commit."""
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "work")
        sha = git(self.repo, "rev-parse", "HEAD").strip()
        (self.repo / "changes/add-note/verification.md").write_text(f"# Verification\n\nVerdict: PASS\n\nVerified at: {sha}\n")

    def test_code_changed_after_the_verdict_fails(self):
        (self.repo / "src/Order.cs").write_text("class Order { string Note; }\n")
        self.plan(["src/Order.cs"])
        self.verify()
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "verdict")
        self.assertEqual(self.check()[0], 0)
        (self.repo / "src/Order.cs").write_text("class Order { string Notes; }\n")
        code, out = self.check()
        self.assertEqual(code, 1, "uncommitted")
        self.assertIn("changed after the verifier's verdict", out)
        git(self.repo, "commit", "-q", "-am", "late edit")
        self.assertEqual(self.check()[0], 1, "committed")
        self.verify()
        self.assertEqual(self.check()[0], 0)

    def test_naming_the_migrations_folder_covers_its_files(self):
        migration = self.repo / "Shop.Api/Migrations/20260102030405_AddNote.cs"
        migration.parent.mkdir(parents=True, exist_ok=True)
        migration.write_text("class AddNote {}\n")
        self.plan(["src/Order.cs"])
        self.verify()
        self.assertIn("20260102030405_AddNote.cs", self.check()[1])
        self.plan(["Shop.Api/Migrations/"])
        self.verify()
        self.assertEqual(self.check()[0], 0, self.check()[1])

    def bug_fix(self, test):
        """A fix/ branch: failing test committed first, then the fix, then the record and the verdict."""
        git(self.repo, "switch", "-q", "-c", "fix/note")
        (self.repo / test).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / test).write_text("class NoteTests {}\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "failing test")
        sha = git(self.repo, "rev-parse", "HEAD").strip()
        (self.repo / "src/Order.cs").write_text("class Order { string Note; }\n")
        self.plan(["src/Order.cs", test])
        (self.repo / "changes/add-note/failing-test.md").write_text(f"Commit: {sha}\n\nTest files:\n- `{test}`\n")
        self.verify()
        return self.check()

    def test_bug_fix_with_a_flat_test_project(self):
        code, out = self.bug_fix("Shop.Tests/NoteTests.cs")
        self.assertEqual(code, 0, out)

    def test_bug_fix_with_a_tests_folder(self):
        (self.repo / "tests").mkdir()
        write_profile(self.repo, tests=["tests/"])
        git(self.repo, "commit", "-q", "-am", "layout")
        git(self.repo, "branch", "-f", "main")
        code, out = self.bug_fix("tests/Shop.Domain.UnitTests/NoteTests.cs")
        self.assertEqual(code, 0, out)

    def test_bug_fix_test_outside_the_test_folders_fails(self):
        code, out = self.bug_fix("src/NoteTests.cs")
        self.assertEqual(code, 1)
        self.assertIn("outside the test folders", out)


class SpecCheckWithSpecKit(unittest.TestCase):
    """scripts/spec-check.sh and the UI scripts in a repo installed with --spec speckit."""

    def setUp(self):
        self.repo = new_repo()
        self.addCleanup(shutil.rmtree, self.repo, ignore_errors=True)
        run("--target", str(self.repo), "--spec", "speckit", "--agents", "claude", "--modules", "ui")
        (self.repo / "src").mkdir()
        (self.repo / "src/Order.cs").write_text("class Order {}\n")
        self.commit("setup")
        git(self.repo, "switch", "-q", "-c", "add-note")
        self.folder = self.repo / "specs/004-add-note"

    def commit(self, message):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", message)
        return git(self.repo, "rev-parse", "HEAD").strip()

    def script(self, *command, **options):
        result = subprocess.run(command, cwd=self.repo, capture_output=True, text=True, **options)
        return result.returncode, result.stdout + result.stderr

    def plan(self, *missing):
        self.folder.mkdir(parents=True, exist_ok=True)
        docs = {"spec.md": "x\n", "plan.md": "x\n", "tasks.md": "- [x] T001 Add the note in src/Order.cs\n", "analysis.md": "x\n"}
        for doc, text in docs.items():
            if doc not in missing:
                (self.folder / doc).write_text(text)

    def test_plan_needs_its_analysis_and_a_verdict(self):
        (self.repo / "src/Order.cs").write_text("class Order { string Note; }\n")
        code, out = self.script("scripts/spec-check.sh")
        self.assertEqual(code, 1)
        self.assertIn("no change folder in specs/", out)
        self.plan("analysis.md")
        code, out = self.script("scripts/spec-check.sh")
        self.assertEqual(code, 1)
        self.assertIn("specs/004-add-note/analysis.md is missing", out)
        self.assertIn("verification.md is missing", out)
        self.plan()
        sha = self.commit("work")
        (self.folder / "verification.md").write_text(f"Verdict: PASS\nVerified at: {sha}\n")
        code, out = self.script("scripts/spec-check.sh")
        self.assertEqual(code, 0, out)

    def test_unplanned_file_fails(self):
        (self.repo / "src/Note.cs").write_text("class Note {}\n")
        self.plan()
        self.assertIn("  src/Note.cs", self.script("scripts/spec-check.sh")[1])

    def test_spec_kit_files_are_not_code(self):
        for path in (".specify/templates/spec-template.md", ".claude/skills/speckit-plan/SKILL.md", ".agents/skills/speckit-plan/SKILL.md"):
            (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / path).write_text("x\n")
        code, out = self.script("scripts/spec-check.sh")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.script("scripts/protected-paths.sh")[0], 1, "but the owner approves them")

    def test_change_found_with_or_without_its_number(self):
        for name in ("003-note", "004-add-note", "005-add-notes", "0004-old", "20270102-030405-dated"):
            (self.repo / "specs" / name).mkdir(parents=True)
        for name, folder in {"add-note": "004-add-note", "004-add-note": "004-add-note", "note": "003-note",
                             "dated": "20270102-030405-dated", "notes": ""}.items():
            _, out = self.script("bash", "-c", f". scripts/change-layout.sh; change_folder {name}")
            self.assertEqual(out.strip(), folder and f"specs/{folder}", name)

    def test_mock_up_goes_in_the_numbered_folder(self):
        self.plan()
        self.assertEqual(self.script("scripts/ui-mockups.sh", "--new", "add-note", "orders")[0], 0)
        self.assertTrue((self.folder / "mockups/orders.html").is_file())
        code, out = self.script("scripts/ui-mockups.sh", "--new", "other", "orders")
        self.assertEqual(code, 1)
        self.assertIn("No change folder for other in specs/", out)

    def edit(self, path):
        """What the Claude hook says about an edit to this file: 0 allows it, 2 blocks it."""
        return self.script(".claude/hooks/protect-failing-test.sh", env={**os.environ, "CLAUDE_PROJECT_DIR": str(self.repo)},
                           input=json.dumps({"tool_input": {"file_path": str(self.repo / path)}}))[0]

    def test_failing_test_is_locked_until_its_fix_is_merged(self):
        self.folder.mkdir(parents=True)
        (self.folder / "failing-test.md").write_text("Commit: x\n\nTest files:\n- `Shop.Tests/NoteTests.cs`\n")
        self.assertEqual(self.edit("Shop.Tests/NoteTests.cs"), 2)
        self.commit("fix")
        self.assertEqual(self.edit("Shop.Tests/NoteTests.cs"), 2)
        self.assertEqual(self.edit("Shop.Tests/OtherTests.cs"), 0)
        git(self.repo, "switch", "-q", "main")
        git(self.repo, "merge", "-q", "add-note")
        git(self.repo, "switch", "-q", "-c", "next-change")
        self.assertEqual(self.edit("Shop.Tests/NoteTests.cs"), 0, "the folder stays, but the fix is merged")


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
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "work")
        sha = git(repo, "rev-parse", "HEAD").strip()
        (folder / "verification.md").write_text(f"Verdict: PASS WITH MANUAL CHECKS\nVerified at: {sha}\n")
        result = subprocess.run(["scripts/spec-check.sh"], cwd=repo, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class Scripts(unittest.TestCase):
    """The checks read their paths from repo-profile.json."""

    def setUp(self):
        self.repo = new_repo()
        self.addCleanup(shutil.rmtree, self.repo, ignore_errors=True)
        run("--target", str(self.repo), "--spec", "none", "--agents", "codex", "--modules", "mutation")
        self.commit("setup")
        git(self.repo, "switch", "-q", "-c", "work")

    def commit(self, message):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", message)

    def script(self, name, **env):
        result = subprocess.run([f"scripts/{name}"], cwd=self.repo, capture_output=True, text=True, env={**os.environ, **env})
        return result.returncode, result.stdout + result.stderr

    def test_central_package_version_needs_approval(self):
        (self.repo / "eng").mkdir()
        (self.repo / "eng/Packages.props").write_text('<Project><ItemGroup>\n<PackageVersion Include="Moq" Version="5.0.0" />\n</ItemGroup></Project>\n')
        code, out = self.script("protected-paths.sh")
        self.assertEqual(code, 1)
        self.assertIn("package: <PackageVersion Include=\"Moq\"", out)

    def test_project_adds_protected_paths(self):
        (self.repo / "infra").mkdir()
        (self.repo / "infra/main.tf").write_text("x\n")
        self.assertEqual(self.script("protected-paths.sh")[0], 0)
        git(self.repo, "switch", "-q", "main")
        write_profile(self.repo, protected=["infra/"])
        git(self.repo, "commit", "-q", "-am", "protect infra")
        git(self.repo, "switch", "-q", "work")
        git(self.repo, "merge", "-q", "main")
        self.assertEqual(self.script("protected-paths.sh")[0], 1)

    def test_mutation_scope(self):
        """An entity named ...Repository is checked unless mutation.skip says otherwise."""
        write_profile(self.repo, mutation={"project": "Shop.Api", "folders": ["UseCases"], "skip": ["Shop.Api/UseCases/Data/*"]})
        (self.repo / "Shop.Api/UseCases/Data").mkdir()
        (self.repo / "Shop.Api/UseCases/Data/OrderStore.cs").write_text("class OrderStore {}\n")
        (self.repo / "Shop.Api/UseCases/GitHubRepository.cs").write_text("class GitHubRepository {}\n")
        code, out = self.script("mutation-check.sh", PATH="/usr/bin:/bin")
        self.assertIn("  Shop.Api/UseCases/GitHubRepository.cs", out)
        self.assertNotIn("OrderStore", out)


if __name__ == "__main__":
    unittest.main()
