#!/usr/bin/env python3
"""
validate_skills.py: check every skill's files and code examples against the installed rhino-health SDK.

Usually run through:  bash claude-rhino-kit/check.sh                     (claude/README.md step 2)
Other uses:
    python validate_skills.py                                   every skill folder next to claude-rhino-kit/
    python validate_skills.py ../claude-rhino-sdk               one skill folder
    python validate_skills.py ../dist/claude-rhino-sdk-v1.0.2.skill   a packaged build (unzipped to a temp folder)
    python validate_skills.py some-draft.md                     a single Markdown or Python file
    python validate_skills.py -v                                also list what passed

WHY
  Skills teach code. A wrong import path, a misspelled enum member or a parameter the SDK doesn't have is
  copied straight into users' scripts. This catches those mistakes without logging in to anything.

WHICH SKILLS
  With no arguments: every folder next to claude-rhino-kit/ that contains a SKILL.md. A new skill folder is
  picked up automatically; nothing needs registering.

WHAT IS CHECKED, AND WHERE
  1. Structure (each skill folder's SKILL.md):
       * it starts with a --- frontmatter block containing name: and description:;
       * name: is lowercase letters, numbers and hyphens, 64 characters max;
       * description: is 1024 characters max;
       * every file SKILL.md links to under references/ or scripts/ exists in the folder.
  2. Code blocks in Markdown (every ```python block in every .md file of the skill, including references/):
       each block is run on its own, in this Python process, against mocks instead of a real Rhino server:
       * imports must resolve (catches `from rhino_health.lib.metrics import FilterVariable`);
       * enum members must exist (catches `FilterType.EQUALS`);
       * metric configs and CreateInput / RunInput dataclasses must construct with the given fields;
       * every `session.<endpoint>.<method>(...)` must exist and accept the arguments given (the session is
         a mock whose endpoints are auto-specced from the real SDK classes);
       * names a fragment uses without defining (session, project, dataset_uid ...) are filled in with mocks,
         and login, getpass, input and sleep are patched, so short fragments still run.
       Put `# validate: skip` on the first line of a block that is intentionally not runnable (pseudo-code,
       shell commands, or code meant to run inside a container that needs pandas or /input files).
  3. Python files (every .py in the skill except scripts/): parsed but never executed. Syntax, rhino_health
     imports and enum member names are checked.

WHAT IT DOESN'T CHECK
  Whether the code gives the right numbers on real data (that's smoke-test.sh), or whether Claude uses the
  skill well (that's behavior-test.sh). It never logs in or contacts a Rhino environment.

Exit code: 0 when everything passes, 1 when anything fails, so it can run in CI.
"""
import argparse
import builtins
import getpass
import io
import re
import sys
import time
import traceback
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import rhino_health
from rhino_health.lib.rhino_client import PUBLIC_ENDPOINTS
from rhino_health.lib.rhino_session import RhinoSession

# Everything a real session offers besides the endpoint groups (current_user, get, post, switch_workgroup ...).
SESSION_MEMBERS = {n for n in dir(RhinoSession) if not n.startswith("_")}

FENCE = re.compile(r"^```(?:python|py)\s*\n(.*?)^```", re.S | re.M)


FAKE_UID = "00000000-0000-0000-0000-000000000000"


class UidMock(mock.MagicMock):
    """MagicMock whose `.uid` (at any depth) is a string, like real SDK objects."""

    uid = FAKE_UID


def specced(cls):
    m = mock.create_autospec(cls, instance=True)
    for name in dir(cls):
        if not name.startswith("_") and callable(getattr(cls, name, None)):
            getattr(m, name).return_value = UidMock(name=f"{cls.__name__}.{name}()")
    return m


class FakeSession:
    """A session whose endpoint groups are autospecced from the real SDK classes."""

    def __init__(self, *a, **k):
        for cls in PUBLIC_ENDPOINTS:
            setattr(self, cls._endpoint_name(), specced(cls))

    def __getattr__(self, name):  # raw API calls (session.get/post ...) and other real session members
        if name in SESSION_MEMBERS:  # e.g. current_user, switch_workgroup, get_container_image_uri
            return UidMock(name=f"session.{name}")
        raise AttributeError(f"RhinoSession has no attribute '{name}'")


class MockNames(dict):
    """Locals mapping: any name a fragment uses but never defines becomes a MagicMock."""

    def __missing__(self, key):
        if hasattr(builtins, key):
            return getattr(builtins, key)
        if key == "session":
            value = FakeSession()
        elif key.endswith("uid"):
            value = FAKE_UID
        elif key.endswith("uids"):
            value = [FAKE_UID]
        else:
            value = UidMock(name=key)
        self[key] = value
        return value


def check_py_statically(path: Path):
    """Parse a .py example WITHOUT running it: check syntax, rhino_health imports and enum member names."""
    import ast
    import importlib

    problems = []
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError as e:
        return [f"line {e.lineno}: SyntaxError: {e.msg}"]
    imported = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("rhino_health"):
            try:
                mod = importlib.import_module(node.module)
            except ImportError as e:
                problems.append(f"line {node.lineno}: {e}")
                continue
            for a in node.names:
                if a.name == "*":
                    continue
                if not hasattr(mod, a.name):
                    problems.append(f"line {node.lineno}: cannot import name '{a.name}' from '{node.module}'")
                else:
                    imported[a.asname or a.name] = getattr(mod, a.name)
    for node in ast.walk(tree):  # Enum.MEMBER references such as FilterType.EQUALS
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in imported:
            obj = imported[node.value.id]
            if isinstance(obj, type) and not hasattr(obj, node.attr):
                problems.append(f"line {node.lineno}: {node.value.id} has no attribute '{node.attr}'")
    return problems


def snippets_from(path: Path):
    text = path.read_text(encoding="utf-8")
    for m in FENCE.finditer(text):
        line = text[: m.start()].count("\n") + 2
        yield line, m.group(1)


def run_snippet(code: str):
    if code.lstrip().startswith("# validate: skip"):
        return "skip", ""
    # Notebook exports call display-only helpers; neutralise IPython magics.
    code = re.sub(r"^\s*[%!].*$", "", code, flags=re.M)
    try:
        compiled = compile(code, "<snippet>", "exec")
    except SyntaxError as e:
        return "fail", f"SyntaxError: {e.msg} (snippet line {e.lineno})"
    g = {"__name__": "__snippet__", "__builtins__": builtins}
    patches = [
        mock.patch.object(rhino_health, "login", side_effect=lambda *a, **k: FakeSession()),
        mock.patch.object(getpass, "getpass", return_value="x"),
        mock.patch("builtins.input", return_value="x"),
        mock.patch.object(time, "sleep", return_value=None),
    ]
    for p in patches:
        p.start()
    try:
        with redirect_stdout(io.StringIO()):
            exec(compiled, g, MockNames(g))
        return "pass", ""
    except SystemExit:
        return "pass", ""
    except Exception as e:  # noqa: BLE001 - we want every failure reported
        tb = traceback.extract_tb(e.__traceback__)
        where = next((f"snippet line {f.lineno}" for f in reversed(tb) if f.filename == "<snippet>"), "")
        msg = str(e).strip().splitlines()
        short = " | ".join(msg[:3])
        return "fail", f"{type(e).__name__}: {short} ({where})"
    finally:
        for p in patches:
            p.stop()


NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
LINKED_FILE = re.compile(r"(?:\]\(|`)((?:references|scripts)/[\w./-]+\.(?:md|py))")


def check_structure(skill_dir: Path):
    """Problems with a skill folder's SKILL.md and the files it points to."""
    problems = []
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.exists():
        return [f"{skill_dir}: no SKILL.md"]
    text = skill_md.read_text(encoding="utf-8")
    fm = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not fm:
        return [f"{skill_md}: missing the --- frontmatter block at the top"]
    name = re.search(r"^name:\s*\"?([^\"\n]+)\"?", fm.group(1), re.M)
    desc = re.search(r"^description:\s*\"?(.*?)\"?$", fm.group(1), re.M)
    if not name:
        problems.append(f"{skill_md}: frontmatter has no name")
    elif not NAME_RE.match(name.group(1).strip()) or len(name.group(1).strip()) > 64:
        problems.append(f"{skill_md}: name '{name.group(1)}' must be lowercase-with-hyphens, 64 characters max")
    if not desc:
        problems.append(f"{skill_md}: frontmatter has no description")
    elif len(desc.group(1)) > 1024:
        problems.append(f"{skill_md}: description is {len(desc.group(1))} characters (max 1024)")
    for rel in sorted(set(LINKED_FILE.findall(text))):
        if not (skill_dir / rel).exists():
            problems.append(f"{skill_md}: points to {rel}, which is missing from the skill folder")
    return problems


def expand_targets(targets):
    """Turn .skill files into temporary folders; default to the skill folders next to this kit."""
    import tempfile
    import zipfile

    if not targets:
        root = Path(__file__).resolve().parent.parent
        targets = [str(d) for d in sorted(root.iterdir()) if (d / "SKILL.md").exists()]
        if not targets:
            sys.exit(f"No skill folders (folders containing SKILL.md) found in {root}")
    out = []
    for t in targets:
        p = Path(t)
        if p.suffix == ".skill" and p.is_file():
            tmp = Path(tempfile.mkdtemp(prefix="skill_"))
            with zipfile.ZipFile(p) as z:
                z.extractall(tmp)
            out += [d.parent for d in tmp.rglob("SKILL.md")]
        else:
            out.append(p)
    return out


def collect(targets):
    files = []
    for t in targets:
        p = Path(t)
        if p.is_file():
            files.append(p)
        else:
            files += sorted(p.rglob("*.md")) + sorted(p.rglob("*.py"))
    # Don't execute the kit's own scripts or a skill's helper scripts as snippets.
    return [f for f in files if "scripts" not in f.parts and f.name not in {"validate_skills.py", "generate_references.py", "live_smoke_test.py"}]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("targets", nargs="*", help="skill folders, .skill files or single .md/.py files (default: every skill folder next to this kit)")
    ap.add_argument("-v", "--verbose", action="store_true", help="also list passing snippets")
    args = ap.parse_args()

    print(f"Validating against rhino-health {rhino_health.__version__} (Python {sys.version.split()[0]})\n")
    totals = {"pass": 0, "fail": 0, "skip": 0}
    targets = expand_targets(args.targets)
    for t in targets:
        if t.is_dir():
            print(f"Checking {t.name}")
            problems = check_structure(t)
            totals["fail" if problems else "pass"] += 1
            for pr in problems:
                print(f"FAIL  {pr}")
    print()
    for f in collect(targets):
        if f.suffix == ".py":  # example scripts are checked statically and never executed
            problems = check_py_statically(f)
            totals["fail" if problems else "pass"] += 1
            for pr in problems:
                print(f"FAIL  {f}:{pr}")
            if not problems and args.verbose:
                print(f"PASS  {f} (static)")
            continue
        for line, code in snippets_from(f):
            status, detail = run_snippet(code)
            totals[status] += 1
            if status == "fail":
                print(f"FAIL  {f}:{line}\n      {detail}")
            elif args.verbose:
                print(f"{status.upper():5} {f}:{line}")
    print(f"\n{totals['pass']} passed, {totals['fail']} failed, {totals['skip']} skipped")
    print("RESULT: ALL CHECKS PASSED" if not totals["fail"] else "RESULT: FIX THE FAILURES ABOVE")
    sys.exit(1 if totals["fail"] else 0)


if __name__ == "__main__":
    main()
