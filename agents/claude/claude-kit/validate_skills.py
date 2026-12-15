#!/usr/bin/env python3
"""
Validate every Python snippet in one or more skill folders against the installed rhino-health SDK.

    pip install --upgrade rhino-health
    python validate_skills.py ../rhino-sdk ../rhino-cohort-builder
    python validate_skills.py path/to/old-skill/SKILL.md      # a single file works too

What it checks, without logging in or touching any Rhino environment:
  * every import resolves (catches wrong paths such as `from rhino_health.lib.metrics import FilterVariable`)
  * every enum member exists (catches `FilterType.EQUALS`)
  * every metric config / CreateInput / RunInput really constructs (catches wrong field names and shapes)
  * every `session.<endpoint>.<method>(...)` exists and is called with valid arguments
    (the session is a mock whose endpoints are auto-specced from the real SDK classes)

Each ```python block in a .md file is run on its own (only snippets you wrote, against mocks).
Example .py files are never executed: they are parsed and their rhino_health imports and enum names checked. Names a snippet uses without defining (session, project, dataset ...)
are supplied as mocks, so short fragments still validate.
Put `# validate: skip` on the first line of a block that is intentionally not runnable (pseudo-code, shell).

Exit code: 0 when everything passes, 1 when any snippet fails, so it can run in CI.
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

    def __getattr__(self, name):  # session.get(...) / session.post(...) raw API calls
        if name in ("get", "post", "patch", "delete", "put"):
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
    ap.add_argument("targets", nargs="+", help="skill folders or individual .md/.py files")
    ap.add_argument("-v", "--verbose", action="store_true", help="also list passing snippets")
    args = ap.parse_args()

    print(f"Validating against rhino-health {rhino_health.__version__} (Python {sys.version.split()[0]})\n")
    totals = {"pass": 0, "fail": 0, "skip": 0}
    for f in collect(args.targets):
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
    sys.exit(1 if totals["fail"] else 0)


if __name__ == "__main__":
    main()
