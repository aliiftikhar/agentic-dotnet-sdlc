#!/usr/bin/env python3
"""Reads repo-profile.json: where this repository keeps what the SDLC scripts need (tests, mutation-tested
code, migrations, UI files). It holds facts for scripts only; rules for people and agents stay in AGENTS.md
and the documents it links. The fields are described in docs/sdlc.md ("The repo profile").

    scripts/repo_profile.py --check    fail when the file is wrong or names a path that doesn't exist
    scripts/repo_profile.py --shell    the same checks, then print the values as bash assignments (P_...)

Python 3.9+, standard library only.
"""
import json
import shlex
import sys
from pathlib import Path

NAME = "repo-profile.json"
TEXT, TEXTS, TEXT_MAP, TARGETS, APPS = "text", "a list of texts", "texts by name", "lists of texts by name", "apps"

# field -> (kind, required). A dotted field is only checked when its group is present.
FIELDS = {
    "build": (TARGETS, True),
    "format": (TEXT, False),
    "tests": (TEXTS, True),
    "unitTests": (TEXT, True),
    "protected": (TEXTS, False),
    "provides": (TEXTS, False),
    "mutation.project": (TEXT, True),
    "mutation.folders": (TEXTS, True),
    "mutation.skip": (TEXTS, False),
    "migrations.project": (TEXT, True),
    "migrations.startupProject": (TEXT, False),
    "migrations.folder": (TEXT, False),
    "migrations.modelPaths": (TEXTS, False),
    "migrations.env": (TEXT_MAP, False),
    "ui.files": (TEXTS, True),
    "ui.skip": (TEXTS, False),
    "ui.apps": (APPS, False),
    "ui.loginPath": (TEXT, False),
    "ui.env": (TEXT_MAP, False),
    "evals.useCases": (TEXT, True),
    "evals.unitTests": (TEXT, True),
    "evals.repositoryFile": (TEXT, False),
    "evals.programFile": (TEXT, True),
}
GROUPS = {field.split(".")[0] for field in FIELDS if "." in field}


class ProfileError(Exception):
    pass


def is_text(value):
    return isinstance(value, str) and value.strip() != "" and "\n" not in value


def is_texts(value):
    return isinstance(value, list) and all(is_text(v) for v in value)


def fits(kind, value):
    if kind == TEXT:
        return is_text(value)
    if kind == TEXTS:
        return is_texts(value)
    if kind == TEXT_MAP:
        return isinstance(value, dict) and all(is_text(k) and isinstance(v, str) for k, v in value.items())
    if kind == TARGETS:
        return isinstance(value, dict) and bool(value) and all(is_text(k) and is_texts(v) and v for k, v in value.items())
    return isinstance(value, list) and all(
        isinstance(app, dict) and all(is_text(app.get(k)) for k in ("name", "project", "url"))
        and set(app) <= {"name", "project", "url", "sources", "launchProfile"}
        and is_texts(app.get("sources", [])) and is_text(app.get("launchProfile", "x")) for app in value)


def lookup(profile, field):
    group, _, name = field.rpartition(".")
    return (profile.get(group) or {}).get(name) if group else profile.get(name)


def load(root="."):
    """The profile as a dict, or ProfileError with every problem found."""
    path = Path(root) / NAME
    if not path.is_file():
        raise ProfileError(f"{NAME} is missing at the repository root. See \"The repo profile\" in docs/sdlc.md.")
    try:
        profile = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ProfileError(f"{NAME} isn't valid JSON: {e}")
    if not isinstance(profile, dict):
        raise ProfileError(f"{NAME} must be a JSON object")

    problems = []
    for key, value in profile.items():
        if key == "$schema":
            continue
        if key in GROUPS:
            if not isinstance(value, dict):
                problems.append(f"{key} must be an object")
                continue
            problems += [f"unknown field {key}.{name}" for name in value if f"{key}.{name}" not in FIELDS]
        elif key not in FIELDS:
            problems.append(f"unknown field {key}")
    if problems:
        raise ProfileError(f"{NAME}: " + "; ".join(problems))
    for field, (kind, required) in FIELDS.items():
        group = field.rpartition(".")[0]
        if group and group not in profile:
            continue
        value = lookup(profile, field)
        if value is None:
            if required:
                problems.append(f"{field} is missing")
        elif not fits(kind, value):
            problems.append(f"{field} must be {kind}")
    if problems:
        raise ProfileError(f"{NAME}: " + "; ".join(problems))
    if profile.get("format", "whitespace") not in ("whitespace", "full"):
        problems.append('format must be "whitespace" or "full"')

    # A wrong path would make a check look at nothing and pass, so every path named must exist.
    def exists(field, value):
        if not (Path(root) / value).exists():
            problems.append(f"{field}: {value} doesn't exist")

    for target in profile["build"]:
        exists("build", target)
    for value in profile["tests"]:
        exists("tests", value)
        if not value.endswith("/"):
            problems.append(f"tests: {value} must end with / (it's a folder)")
    if not profile["tests"]:
        problems.append("tests is empty")
    exists("unitTests", profile["unitTests"])
    if "mutation" in profile:
        mutation = profile["mutation"]
        exists("mutation.project", mutation["project"])
        if not any((Path(root) / mutation["project"] / f).is_dir() for f in mutation["folders"]):
            problems.append(f"mutation.folders: none of them exists in {mutation['project']}")
    if "migrations" in profile:
        exists("migrations.project", profile["migrations"]["project"])
        if "startupProject" in profile["migrations"]:
            exists("migrations.startupProject", profile["migrations"]["startupProject"])
        for value in profile["migrations"].get("modelPaths", []):
            exists("migrations.modelPaths", value)
    for app in (profile.get("ui") or {}).get("apps", []):
        exists("ui.apps", app["project"])
        for value in app.get("sources", []):
            exists("ui.apps", value)
    if problems:
        raise ProfileError(f"{NAME}: " + "; ".join(problems))
    return profile


def shell(profile):
    """Bash assignments, every value quoted. Fields that aren't set become empty."""
    def one(name, value):
        return f"{name}={shlex.quote(value or '')}"

    def many(name, values):
        return f"{name}=({' '.join(shlex.quote(v) for v in values or [])})"

    mutation, migrations, ui = (profile.get(k) or {} for k in ("mutation", "migrations", "ui"))
    apps = ui.get("apps", [])
    return "\n".join([
        # P_BUILD_TARGETS[i] is built when a path starting with a word of P_BUILD_WHEN[i] (tab-separated) changes.
        many("P_BUILD_TARGETS", profile["build"]),
        many("P_BUILD_WHEN", ["\t".join(paths) for paths in profile["build"].values()]),
        one("P_FORMAT", profile.get("format", "whitespace")),
        many("P_TESTS", profile["tests"]),
        one("P_UNIT_TESTS", profile["unitTests"].rstrip("/")),
        many("P_PROTECTED", profile.get("protected")),
        one("P_MUTATION_PROJECT", mutation.get("project", "").rstrip("/")),
        many("P_MUTATION_FOLDERS", mutation.get("folders")),
        many("P_MUTATION_SKIP", mutation.get("skip")),
        one("P_MIGRATIONS_PROJECT", migrations.get("project", "").rstrip("/")),
        one("P_MIGRATIONS_STARTUP", migrations.get("startupProject", migrations.get("project", "")).rstrip("/")),
        one("P_MIGRATIONS_FOLDER", migrations.get("folder", "Migrations").strip("/") if migrations else ""),
        many("P_MODEL_PATHS", migrations.get("modelPaths") or ([migrations["project"]] if migrations else [])),
        many("P_MIGRATIONS_ENV", [f"{k}={v}" for k, v in migrations.get("env", {}).items()]),
        many("P_UI_FILES", ui.get("files")),
        many("P_UI_SKIP", ui.get("skip", ["*/wwwroot/lib/*", "*/wwwroot/bootstrap/*"]) if ui else []),
        many("P_UI_APPS", ["\t".join([a["name"], a["project"], a["url"], a.get("launchProfile", "-"),
                                      *(a.get("sources") or [a["project"]])]) for a in apps]),
        one("P_UI_URL", apps[-1]["url"].rstrip("/") if apps else ""),
        one("P_UI_LOGIN_PATH", ui.get("loginPath", "/")),
        many("P_UI_ENV", [f"{k}={v}" for k, v in ui.get("env", {}).items()]),
    ])


def main(argv):
    if argv not in (["--check"], ["--shell"]):
        print(__doc__, file=sys.stderr)
        return 2
    try:
        profile = load()
    except ProfileError as e:
        print(f"Repo profile: {e}", file=sys.stderr)
        return 1
    print(shell(profile) if argv == ["--shell"] else f"Repo profile: {NAME} is valid and every path in it exists.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
