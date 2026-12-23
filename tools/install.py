#!/usr/bin/env python3
"""Install or update the agentic .NET SDLC kit in a repository.

    python3 tools/install.py --target <repo> [options]       first install
    python3 tools/install.py --target <repo> --update        later: apply a newer kit, keep local edits
    python3 tools/install.py --list                          options, modules and placeholders

The kit's files live in templates/. kit.json says which module each file belongs to. Files can hold
lines that are kept only for some choices (`# kit:if mutation`, `<!-- kit:if openspec -->`,
`// kit:if claude`, then `kit:else` and `kit:end`); the marker lines themselves are never written.
`--set Name=value` replaces `<Name>` in every file.

The target needs a repo-profile.json first: where its tests, use cases, migrations and UI files are, and
which of the kit's files it already has its own version of ("provides"). The setup skill writes it from
what it finds in the repository; docs/repo-profile.md in the kit describes it.

The target gets .agentic-sdlc.json with the kit version, the choices and a hash of every file as the
kit wrote it. --update uses it: a file you never edited is replaced, a file you edited is merged
three ways (the old kit's version, yours, the new kit's) with `git merge-file`, and conflicts are
left in the file for you to resolve; a file you deleted stays deleted. A file that already existed before
the first install is never overwritten: the kit's version goes next to it as <file>.kit-new for you to
merge, and an update offers it again only when the kit's version changed.

Python 3.9+ and git, standard library only.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
MANIFEST = ".agentic-sdlc.json"
NEW_SUFFIX = ".kit-new"
MARKER = re.compile(r"^\s*(?:#|//|<!--)\s*kit:(if|else|end)\b\s*(.*?)\s*(?:-->)?\s*$")
SKIP_NAMES = {".DS_Store", "__pycache__"}


class KitError(Exception):
    pass


# ---------- choices ----------

def load_kit(kit_dir):
    with open(Path(kit_dir) / "kit.json") as f:
        return json.load(f)


def known_tokens(kit):
    opts = kit["options"]
    return set(opts["spec"]["choices"]) | set(opts["agents"]["choices"]) | set(opts["modules"])


def active_tokens(choices):
    return {choices["spec"], *choices["agents"], *choices["modules"]}


def evaluate(expr, active, known):
    """True if the expression holds: atoms joined by `&` (and) and `|` (or; looser), `!` negates."""
    expr = (expr or "").strip()
    if not expr:
        return True
    for alternative in expr.split("|"):
        ok = True
        for atom in alternative.split("&"):
            atom = atom.strip()
            negate = atom.startswith("!")
            name = atom.lstrip("!").strip()
            if name not in known:
                raise KitError(f"unknown name '{name}' in condition '{expr}'")
            if (name in active) == negate:
                ok = False
        if ok:
            return True
    return False


def load_profile(target):
    """The target's repo-profile.json, checked by the same code its scripts use."""
    spec = importlib.util.spec_from_file_location("repo_profile", Path(__file__).resolve().parent.parent
                                                  / "templates" / "scripts" / "repo_profile.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        return module.load(target)
    except module.ProfileError as e:
        raise KitError(f"{e} Write it before installing (docs/repo-profile.md in the kit).")


def project_file(target, folder):
    files = sorted(Path(target, folder).glob("*.csproj"))
    if len(files) != 1:
        raise KitError(f"repo-profile.json: {folder} should hold one .csproj file, found {len(files)}")
    return files[0].name


def profile_values(target, profile, modules):
    """Placeholder values that follow from the profile (kit.json, from_profile)."""
    for module in ("mutation", "migrations", "ui"):
        if module in modules and module not in profile:
            raise KitError(f"module '{module}' needs a \"{module}\" section in repo-profile.json")
    values = {}
    if "mutation" in modules:
        mutation = profile["mutation"]
        values["MutationProjectFile"] = project_file(target, mutation["project"])
        values["UnitTestProjectFile"] = project_file(target, profile["unitTests"])
        values["MutationFolders"] = '",\n      "'.join(f"**/{f.strip('/')}/**/*.cs" for f in mutation["folders"])
    if "migrations" in modules:
        migrations = profile["migrations"]
        values["MigrationsFolder"] = f"{migrations['project'].rstrip('/')}/{migrations.get('folder', 'Migrations').strip('/')}"
    return values


def resolve_choices(kit, spec=None, agents=None, modules=None, without=None, previous=None):
    """The spec tool, agents and modules to install, checked against kit.json, with required modules added."""
    opts = kit["options"]
    prev = previous or {}
    spec = spec or prev.get("spec") or opts["spec"]["default"]
    if spec not in opts["spec"]["choices"]:
        raise KitError(f"--spec must be one of: {', '.join(opts['spec']['choices'])}")
    agents = agents if agents is not None else prev.get("agents", opts["agents"]["default"])
    for agent in agents:
        if agent not in opts["agents"]["choices"]:
            raise KitError(f"unknown agent '{agent}'; choose from: {', '.join(opts['agents']['choices'])}")
    if not agents:
        raise KitError("choose at least one agent")
    if modules is None:
        modules = [m for m in prev.get("modules", opts["default_modules"]) if m not in kit.get("retired_modules", {})]
    elif modules == ["all"]:
        modules = list(opts["modules"])
    modules = [m for m in modules if m not in (without or [])]
    for module in modules:
        if module in kit.get("retired_modules", {}):
            raise KitError(f"module '{module}' is no longer part of the kit: {kit['retired_modules'][module]['why']}")
        if module not in opts["modules"]:
            raise KitError(f"unknown module '{module}'; choose from: {', '.join(opts['modules'])}")
    notes = []
    for module, needs in opts.get("requires", {}).items():
        if module not in modules:
            continue
        for need in needs:
            if need in opts["agents"]["choices"] and need not in agents:
                raise KitError(f"module '{module}' needs the '{need}' agent")
            if need in opts["modules"] and need not in modules:
                modules.append(need)
                notes.append(f"added module '{need}': '{module}' needs it")
    order = list(opts["modules"])
    return {"spec": spec, "agents": [a for a in opts["agents"]["choices"] if a in agents],
            "modules": sorted(set(modules), key=order.index)}, notes


# ---------- rendering ----------

def render_text(text, active, known, values, where=""):
    """Drop the lines inside false kit:if blocks and every marker line; replace <Name> placeholders."""
    out, stack = [], []  # stack of (parent_on, condition_true, in_else)
    on = True
    for number, line in enumerate(text.splitlines(keepends=True), 1):
        match = MARKER.match(line)
        if match:
            kind, expr = match.groups()
            if kind == "if":
                stack.append((on, evaluate(expr, active, known), False))
            elif not stack:
                raise KitError(f"{where}:{number}: kit:{kind} without kit:if")
            elif kind == "else":
                parent, cond, in_else = stack.pop()
                if in_else:
                    raise KitError(f"{where}:{number}: second kit:else")
                stack.append((parent, cond, True))
            else:
                stack.pop()
            on = all(p and (c != e) for p, c, e in stack)
            continue
        if re.search(r"kit:(if|else|end)\b", line):
            raise KitError(f"{where}:{number}: a kit: marker must be on a line of its own")
        if on:
            out.append(line)
    if stack:
        raise KitError(f"{where}: kit:if without kit:end")
    result = "".join(out)
    for name, value in values.items():
        result = result.replace(f"<{name}>", value)
    return result


def fix_json(text, where):
    """Remove commas left before } or ] when a block was dropped, and check the result parses."""
    text = re.sub(r",(\s*[}\]])", r"\1", text)
    try:
        json.loads(text)
    except json.JSONDecodeError as e:
        raise KitError(f"{where} is not valid JSON after rendering: {e}")
    return text


def pattern_matches(pattern, path):
    if pattern == "**":
        return True
    if "*" not in pattern:
        return path == pattern or path.startswith(pattern.rstrip("/") + "/")
    regex = re.escape(pattern).replace(r"\*\*", ".*").replace(r"\*", "[^/]*")
    return re.fullmatch(regex, path) is not None


def template_entries(kit_dir):
    """(relative path, absolute path) for every file and symlink in templates/, without following links."""
    root = Path(kit_dir) / "templates"
    entries = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_NAMES and not os.path.islink(os.path.join(folder, d)))
        links = [d for d in os.listdir(folder) if os.path.islink(os.path.join(folder, d))]
        for name in sorted(set(files) | set(links)):
            if name in SKIP_NAMES or name.endswith(".pyc"):
                continue
            full = Path(folder) / name
            entries.append((full.relative_to(root).as_posix(), full))
    return entries


def rule_for(kit, rel):
    for rule in kit["files"]:
        if pattern_matches(rule["path"], rel):
            return rule
    raise KitError(f"no kit.json rule matches templates/{rel}")


def render_kit(kit_dir, choices, values):
    """{destination path: ("file", text, executable) | ("link", target)} for the given choices."""
    kit = load_kit(kit_dir)
    known, active = known_tokens(kit), active_tokens(choices)
    test_project = choices.get("test_project") or values.get("UnitTestProject") or "tests"
    rendered = {}
    for rel, full in template_entries(kit_dir):
        rule = rule_for(kit, rel)
        if rule.get("install") is False or not evaluate(rule.get("when"), active, known):
            continue
        dest = rule.get("dest", rel).replace("{test_project}", test_project)
        if full.is_symlink():
            rendered[dest] = ("link", os.readlink(full))
            continue
        text = render_text(full.read_text(), active, known, values, where=f"templates/{rel}")
        if dest.endswith(".json"):
            text = fix_json(text, f"templates/{rel}")
        rendered[dest] = ("file", text, os.access(full, os.X_OK))
    for project in choices.get("projects", []):
        for name, source in kit.get("per_project", {}).items():
            if isinstance(source, dict):
                if not evaluate(source.get("when"), active, known):
                    continue
                text = source["content"]
            else:
                text = render_text((Path(kit_dir) / "templates" / source).read_text(), active, known, values,
                                   where=f"templates/{source}")
            rendered[f"{project}/{name}"] = ("file", text, False)
    return rendered


def gitignore_lines(kit, choices):
    active = active_tokens(choices)
    lines = []
    for key, entries in kit.get("gitignore", {}).items():
        if key == "always" or key in active:
            lines += [e for e in entries if e not in lines]
    return lines


# ---------- writing ----------

def digest(entry):
    return hashlib.sha256(f"{entry[0]}:{entry[1]}".encode()).hexdigest()


def current_digest(path):
    if path.is_symlink():
        return hashlib.sha256(f"link:{os.readlink(path)}".encode()).hexdigest()
    if path.is_file():
        return hashlib.sha256(f"file:{path.read_text(errors='replace')}".encode()).hexdigest()
    return None


def write_entry(path, entry):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() or path.exists():
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        else:
            path.unlink()
    if entry[0] == "link":
        os.symlink(entry[1], path)
        return
    path.write_text(entry[1])
    if entry[2]:
        path.chmod(path.stat().st_mode | 0o111)


def merge_three(ours_path, base_text, theirs_text):
    """git merge-file: (merged text, had conflicts)."""
    with tempfile.TemporaryDirectory() as tmp:
        base, theirs = Path(tmp) / "base", Path(tmp) / "theirs"
        base.write_text(base_text)
        theirs.write_text(theirs_text)
        result = subprocess.run(["git", "merge-file", "-p", "-L", "yours", "-L", "old kit", "-L", "new kit",
                                 str(ours_path), str(base), str(theirs)], capture_output=True, text=True)
        if result.returncode < 0 or result.returncode > 127:
            raise KitError(f"git merge-file failed on {ours_path}: {result.stderr}")
        return result.stdout, result.returncode > 0


def apply(target, rendered, previous_files, base_rendered, dry_run=False, offered=None, keep=()):
    """Write the rendered kit into target. Returns a report: lists of paths by what happened.
    offered: files already offered as .kit-new, with the hash of the kit's version then.
    keep: patterns of files that left the kit but stay in the repository as its own."""
    report = {k: [] for k in ("added", "updated", "unchanged", "merged", "conflicts", "kept_new", "own", "deleted", "removed",
                              "kept_removed", "left")}
    hashes = {}
    for dest, entry in sorted(rendered.items()):
        path = target / dest
        new_hash = digest(entry)
        hashes[dest] = new_hash
        have = current_digest(path)
        if have is None and not path.exists():
            if dest in previous_files:
                report["deleted"].append(dest)  # the owner deleted it: don't bring it back
                hashes[dest] = previous_files[dest]
                continue
            report["added"].append(dest)
            if not dry_run:
                write_entry(path, entry)
            continue
        if have == new_hash:
            report["unchanged"].append(dest)
            continue
        if dest in previous_files and have == previous_files[dest]:
            report["updated"].append(dest)  # the owner never edited it
            if not dry_run:
                write_entry(path, entry)
            continue
        base = base_rendered.get(dest) if base_rendered else None
        if dest in previous_files and entry[0] == "file" and base and base[0] == "file" and path.is_file() and not path.is_symlink():
            merged, conflicts = merge_three(path, base[1], entry[1])
            report["conflicts" if conflicts else "merged"].append(dest)
            if not dry_run:
                path.write_text(merged)
                if entry[2]:
                    path.chmod(path.stat().st_mode | 0o111)
            continue
        if dest not in previous_files and (offered or {}).get(dest) == new_hash:
            report["own"].append(dest)  # offered before, and the kit's version hasn't changed since
            continue
        # A file the kit didn't write, or no old version to merge with: leave it, put ours next to it.
        report["kept_new"].append(dest)
        if not dry_run and entry[0] == "file":
            write_entry(target / (dest + NEW_SUFFIX), entry)
    for dest, old_hash in sorted(previous_files.items()):
        if dest in rendered:
            continue
        path = target / dest
        if any(pattern_matches(pattern, dest) for pattern in keep):
            if path.exists() or path.is_symlink():
                report["left"].append(dest)
            continue
        if current_digest(path) == old_hash:
            report["removed"].append(dest)
            if not dry_run:
                path.unlink()
        elif path.exists() or path.is_symlink():
            report["kept_removed"].append(dest)
    return report, hashes


def update_gitignore(target, lines, dry_run=False):
    path = target / ".gitignore"
    existing = path.read_text().splitlines() if path.exists() else []
    missing = [line for line in lines if line not in existing]
    if missing and not dry_run:
        text = path.read_text() if path.exists() else ""
        if text and not text.endswith("\n"):
            text += "\n"
        text += "\n# agentic-dotnet-sdlc\n" + "".join(line + "\n" for line in missing)
        path.write_text(text)
    return missing


def placeholders_left(target, paths, names):
    found = {}
    pattern = re.compile(r"<(" + "|".join(map(re.escape, names)) + r")>") if names else None
    for dest in paths:
        path = target / dest
        if pattern is None or path.is_symlink() or not path.is_file():
            continue
        for name in set(pattern.findall(path.read_text(errors="replace"))):
            found.setdefault(name, []).append(dest)
    return found


def kit_commit(kit_dir):
    result = subprocess.run(["git", "-C", str(kit_dir), "rev-parse", "HEAD"], capture_output=True, text=True)
    if result.returncode != 0:
        return None
    dirty = subprocess.run(["git", "-C", str(kit_dir), "status", "--porcelain", "--", "templates", "kit.json"],
                           capture_output=True, text=True).stdout.strip()
    return result.stdout.strip() + ("-dirty" if dirty else "")


def old_kit(kit_dir, commit):
    """A temporary copy of the kit at an earlier commit, or None if this checkout doesn't have it."""
    if not commit or commit.endswith("-dirty"):
        return None
    check = subprocess.run(["git", "-C", str(kit_dir), "cat-file", "-e", commit + "^{commit}"], capture_output=True)
    if check.returncode != 0:
        return None
    tmp = tempfile.mkdtemp(prefix="kit-base-")
    archive = subprocess.run(["git", "-C", str(kit_dir), "archive", commit, "templates", "kit.json"],
                             stdout=subprocess.PIPE, check=True).stdout
    subprocess.run(["tar", "-x", "-C", tmp], input=archive, check=True)
    return tmp


# ---------- command line ----------

def parse_list(value):
    return [v.strip() for v in value.split(",") if v.strip()] if value is not None else None


def print_list(kit):
    opts = kit["options"]
    print(f"{kit['name']} {kit['version']}\n\n--spec (default {opts['spec']['default']}):")
    for name, text in opts["spec"]["choices"].items():
        print(f"  {name:16} {text}")
    print(f"\n--agents (default {','.join(opts['agents']['default'])}):")
    for name, text in opts["agents"]["choices"].items():
        print(f"  {name:16} {text}")
    print(f"\n--modules (default {','.join(opts['default_modules'])}; 'all' for every module):")
    for name, text in opts["modules"].items():
        needs = opts.get("requires", {}).get(name)
        print(f"  {name:16} {text}" + (f" [needs {', '.join(needs)}]" if needs else ""))
    print("\n--set Name=value replaces <Name> in every file:")
    for name, text in kit.get("placeholders", {}).items():
        print(f"  {name:26} {text}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Install or update the agentic .NET SDLC kit in a repository.")
    parser.add_argument("--target", help="the repository to install into (default: current folder)")
    parser.add_argument("--spec", help="spec tool: openspec, speckit (GitHub Spec Kit) or none")
    parser.add_argument("--agents", help="comma-separated: claude,codex")
    parser.add_argument("--modules", help="comma-separated modules, or 'all'")
    parser.add_argument("--without", help="comma-separated modules to leave out")
    parser.add_argument("--projects", help="comma-separated project folders that get their own AGENTS.md")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=VALUE", help="replace <NAME> everywhere")
    parser.add_argument("--update", action="store_true", help="apply this kit version to a repo that has it already")
    parser.add_argument("--dry-run", action="store_true", help="report what would change, write nothing")
    parser.add_argument("--list", action="store_true", help="show the options, modules and placeholders")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args(argv)

    kit = load_kit(KIT)
    if args.list:
        print_list(kit)
        return 0

    target = Path(args.target or os.getcwd()).resolve()
    if not (target / ".git").exists():
        print(f"{target} is not the root of a git repository.", file=sys.stderr)
        return 2
    manifest_path = target / MANIFEST
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else None
    if manifest and not args.update:
        print(f"The kit is already installed ({MANIFEST}, version {manifest['kit']['version']}). "
              "Use --update to apply this version or change options.", file=sys.stderr)
        return 2
    if args.update and not manifest:
        print(f"No {MANIFEST} in {target}: install first, without --update.", file=sys.stderr)
        return 2

    previous = (manifest or {}).get("options", {})
    values = dict((manifest or {}).get("values", {}))
    for item in args.set:
        name, sep, value = item.partition("=")
        if not sep or name not in kit.get("placeholders", {}):
            print(f"--set {item}: expected NAME=VALUE with a NAME from --list", file=sys.stderr)
            return 2
        values[name] = value
    try:
        choices, notes = resolve_choices(kit, args.spec, parse_list(args.agents), parse_list(args.modules),
                                         parse_list(args.without), previous)
        choices["projects"] = parse_list(args.projects) if args.projects is not None else previous.get("projects", [])
        profile = load_profile(target)
        choices["test_project"] = profile["unitTests"].rstrip("/")
        derived = profile_values(target, profile, choices["modules"])
        provides = profile.get("provides", [])
        rendered = render_kit(KIT, choices, {**derived, **values})
        provided = [d for d in rendered if any(pattern_matches(p, d) for p in provides)]
        rendered = {d: e for d, e in rendered.items() if d not in provided}
        retired = [p for m in previous.get("modules", []) for p in kit.get("retired_modules", {}).get(m, {}).get("paths", [])]
        base_rendered, base_dir = None, None
        if manifest:
            base_dir = old_kit(KIT, manifest["kit"].get("commit"))
            if base_dir:
                base_rendered = render_kit(base_dir, previous, {**manifest.get("derived", {}), **manifest.get("values", {})})
        offered = (manifest or {}).get("offered", {})
        report, hashes = apply(target, rendered, (manifest or {}).get("files", {}), base_rendered, args.dry_run,
                               offered, provides + retired)
        if base_dir:
            shutil.rmtree(base_dir, ignore_errors=True)
    except KitError as e:
        print(f"Kit install failed: {e}", file=sys.stderr)
        return 1

    ignored = update_gitignore(target, gitignore_lines(kit, choices), args.dry_run)
    left = placeholders_left(target, [d for d in rendered], list(kit.get("placeholders", {})))
    # Files that were there before the kit aren't the kit's: an update offers .kit-new again when the kit's changed.
    files = dict(hashes)
    for dest in report["kept_removed"] + report["kept_new"] + report["own"]:
        files.pop(dest, None)
    offered = {dest: hashes[dest] for dest in report["kept_new"] + report["own"]}
    new_manifest = {
        "kit": {"name": kit["name"], "version": kit["version"], "commit": kit_commit(KIT), "repository": kit["repository"]},
        "options": choices,
        "values": values,
        "derived": derived,
        "offered": offered,
        "files": files,
    }
    if not args.dry_run:
        manifest_path.write_text(json.dumps(new_manifest, indent=2) + "\n")

    if args.json:
        print(json.dumps({"choices": choices, "notes": notes, "report": report, "provided": provided, "gitignore_added": ignored,
                          "placeholders_left": left, "dry_run": args.dry_run}, indent=2))
        return 0
    print(("Would install" if args.dry_run else "Installed") + f" {kit['name']} {kit['version']} into {target}")
    print(f"  spec: {choices['spec']}; agents: {', '.join(choices['agents'])}; modules: {', '.join(choices['modules']) or 'none'}")
    for note in notes:
        print(f"  note: {note}")
    labels = {
        "added": "added", "updated": "updated (you hadn't edited them)", "merged": "merged with your edits",
        "conflicts": "MERGE CONFLICTS to resolve (look for <<<<<<< yours)",
        "kept_new": f"already existed: the kit's version is next to each as {NEW_SUFFIX}, merge it by hand",
        "own": "yours: merged or kept at an earlier install, and the kit's version hasn't changed since",
        "deleted": "deleted by you, so not brought back (remove its line from .agentic-sdlc.json to get it again)",
        "left": "no longer part of the kit; left in place as your own files",
        "removed": "removed (no longer part of your choices)", "kept_removed": "no longer part of your choices, but you edited them: delete or keep by hand",
    }
    for key, label in labels.items():
        if report[key]:
            print(f"\n{len(report[key])} {label}:")
            for dest in report[key]:
                print(f"  {dest}")
    if provided:
        print(f"\n{len(provided)} not installed, because repo-profile.json says the repository provides them:")
        for dest in sorted(provided):
            print(f"  {dest}")
    if ignored:
        print(f"\n.gitignore: added {', '.join(ignored)}")
    if left:
        print("\nPlaceholders still to fill (--set NAME=VALUE, or edit the files):")
        for name, paths in sorted(left.items()):
            print(f"  <{name}>: {len(paths)} file(s), e.g. {paths[0]}")
    print(f"\nNext: fill the placeholders, run every check, and open the setup as a PR. See docs/install.md in {kit['repository']}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
