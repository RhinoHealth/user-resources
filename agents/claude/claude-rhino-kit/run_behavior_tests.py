#!/usr/bin/env python3
"""
run_behavior_tests.py: check that the skills make Claude give correct answers.

Usually run through:  bash claude-rhino-kit/behavior-test.sh            (claude/README.md step 5)

WHY
  check.sh proves the skill files are well formed and their code is valid. It can't tell whether Claude
  actually picks the right skill for a question, follows what it teaches, and avoids known mistakes. This
  script asks Claude real questions and screens the answers.

WHAT IS TESTED
  Always the skill files you would publish: for every skill folder next to claude-rhino-kit/, the newest
  dist/<folder>-v<version>.skill (highest version in the file name). Builds in dist/previous/ are never used.
  The run stops before asking anything if:
    * a skill folder has no build in dist/ yet, or
    * a skill folder has edits that aren't in its newest build (raise version: and run build.sh first), or
    * a test in the test file names a skill that doesn't exist.
  It warns about any skill that has no tests at all. The name, version, file and checksum of every build
  under test are printed first and saved in the report.

WHERE THE QUESTIONS LIVE: evals/behavior_tests.json
  One entry per test, for every skill. Fields:
    id               short unique name; the answer is saved as <id>.md
    skill            the `name:` of the skill the prompt is for (e.g. "rhino-sdk"), as in its SKILL.md
    prompt           exactly what a user would type
    must_include     text that must appear in the answer (exact, case-sensitive substrings)
    must_not_include text that must not appear
    must_not_match   (optional) regular expressions that must not match, for mistakes that only count in
                     one place (e.g. a double-nested list inside DataHarmonizationRunInput but not elsewhere)
    expect_skill     (optional) the skill Claude must load, when it differs from `skill` (routing tests)
    must_not_load    (optional) skills Claude must not load for this prompt
    needs_mcp        (optional) true when a good answer needs live Rhino MCP tools (e.g. cohort counts).
                     Skipped in automatic mode unless --include-mcp-tests; better tested by hand (mode B).
    rubric           (optional) plain-language pass/fail criteria, e.g. "Asks what 'recently' means before
                     giving a number". A separate Claude call (no skills, tools or connectors) grades the
                     answer against each one. Use it for what exact text can't capture.
    notes            (optional) what a person should check by reading the answer; shown in the report

TWO WAYS TO RUN IT
  A. Automatic (needs the `claude` command from Claude Code, signed in):
         bash claude-rhino-kit/behavior-test.sh            [--only <test id>] [--include-mcp-tests]
     1. Unpacks the newest dist/ builds into an empty temporary folder: <tmp>/.claude/skills/<skill name>/.
     2. For each test, runs `claude -p "<prompt>"` in that folder with:
          --strict-mcp-config + an empty --mcp-config   no MCP servers or claude.ai connectors (so Claude
                                                        can't answer by querying Rhino live);
          --setting-sources project                     only that folder's settings: none of your personal
                                                        plugins or skills (some ship their own Rhino skills);
          --allowedTools Skill,Read,Glob,Grep           Claude can load skills and read their files, but
                                                        can't run commands or edit files.
     3. Reads Claude's startup report (the stream-json "init" event) and stops if any MCP server was
        connected, a skill under test was missing, or another Rhino skill was available.
     4. Records which skills Claude loaded (its Skill tool calls) and grades the final answer.
     5. Saves each answer to evals/results/<date_time>/<id>.md (with the builds used and the skill loaded at
        the top) and a summary table to REPORT.md in the same folder. The temporary folder is then deleted.
     Grading, in this order (a test fails on any of them):
       1. text: every must_include present; nothing from must_not_include or must_not_match.
       2. skill: the expected skill was loaded (expect_skill, else skill); nothing from must_not_load.
       3. code: every ```python block in the answer that uses rhino_health is run through validate_skills.py,
          exactly like the skills' own examples (against mocks, no login). Wrong imports, enum members that
          don't exist, unknown endpoints and wrong arguments fail. Blocks meant for a container (/input,
          /output) and errors that only mean the mock couldn't go further are ignored.
       4. rubric: if the test has one, a separate Claude grades the answer against each criterion.
     Notes always need a human look.

  B. By hand in claude.ai (tests the skills exactly as your users get them):
         bash claude-rhino-kit/behavior-test.sh --print-prompts
     Lists which dist/ files to upload, then the prompts. For each prompt: new chat, Rhino MCP connectors off,
     paste the prompt, check Claude says it used the expected skill, and save its whole answer as
     evals/manual/<test id>.md. Then grade them:
         bash claude-rhino-kit/behavior-test.sh --grade evals/manual
     The grader checks the text, code and rubric; which skill and version answered is the person's check.

The grader is a quick screen, not a judge: a correct answer worded differently can fail. Open the answer,
decide, and loosen the test in behavior_tests.json if it is too strict.
"""
import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

KIT = Path(__file__).resolve().parent
ROOT = KIT.parent
DIST = ROOT / "dist"
TESTS = KIT / "evals" / "behavior_tests.json"
SKIP = {"__pycache__", ".DS_Store"}  # same as build_skills.py
VERSION_IN_FILENAME = re.compile(r"-v(\d+(?:\.\d+)*)\.skill$")
ISOLATION = ("Claude runs in an empty temporary folder containing only the skill builds listed above: no MCP "
             "servers or connectors, no personal plugins or skills, no other project files, and no commands.")


# ---------------------------------------------------------------- which skill builds are tested

def frontmatter(text):
    name = re.search(r"^name:\s*[\"']?([^\"'\n]+)", text, re.M)
    version = re.search(r"^\s+version:\s*[\"']?([^\"'\n]+)", text, re.M)
    return (name.group(1).strip() if name else "?"), (version.group(1).strip() if version else "unversioned")


def version_key(path):
    m = VERSION_IN_FILENAME.search(path.name)
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def latest_builds():
    """The newest dist/<folder>-v<version>.skill for every skill folder, plus any problems found."""
    builds, problems = [], []
    folders = [d for d in sorted(ROOT.iterdir()) if d.is_dir() and not d.name.startswith(".") and (d / "SKILL.md").exists()]
    for folder in folders:
        candidates = list(DIST.glob(f"{folder.name}-v*.skill"))  # top level of dist/ only, never dist/previous/
        if not candidates:
            problems.append(f"{folder.name}: no build in dist/. Run:  bash claude-rhino-kit/build.sh")
            continue
        newest = max(candidates, key=lambda p: (version_key(p), p.stat().st_mtime))
        with zipfile.ZipFile(newest) as z:
            built = {n.split("/", 1)[1]: z.read(n) for n in z.namelist() if not n.endswith("/") and "/" in n}
        name, version = frontmatter(built.get("SKILL.md", b"").decode("utf-8", "replace"))
        source = {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*")
                  if p.is_file() and not (set(p.parts) & SKIP)}
        if source != built:
            changed = sorted(k for k in set(source) | set(built) if source.get(k) != built.get(k))
            problems.append(f"{folder.name}/ has changes that aren't in dist/{newest.name} "
                            f"({', '.join(changed[:5])}{' ...' if len(changed) > 5 else ''}).\n"
                            "      Raise version: in its SKILL.md and run  bash claude-rhino-kit/build.sh  so you test "
                            "what you will publish.")
        builds.append({"folder": folder.name, "name": name, "version": version, "path": newest,
                       "sha256": hashlib.sha256(newest.read_bytes()).hexdigest()[:12],
                       "others": len(candidates) - 1})
    return builds, problems


def describe_builds(builds):
    lines = ["Skill builds being tested (the newest file in dist/ for each skill; dist/previous/ is never used):"]
    for b in builds:
        extra = f"   [{b['others']} older file(s) in dist/ ignored]" if b["others"] else ""
        lines.append(f"  {b['name']:22} v{b['version']:8} dist/{b['path'].name}   (sha256 {b['sha256']}){extra}")
    return lines


def make_sandbox(builds):
    """An empty folder whose only content is .claude/skills/<skill name>/ unpacked from the dist/ builds."""
    sandbox = Path(tempfile.mkdtemp(prefix="rhino-skill-test-"))
    skills = sandbox / ".claude" / "skills"
    skills.mkdir(parents=True)
    for b in builds:
        with zipfile.ZipFile(b["path"]) as z:
            z.extractall(skills)
    return sandbox


# ---------------------------------------------------------------- tests and grading

def expected_skill(test):
    return test.get("expect_skill", test["skill"])


def load_tests(only=None, include_mcp=True):
    tests = json.loads(TESTS.read_text())["tests"]
    if only:
        tests = [t for t in tests if t["id"] == only]
        if not tests:
            sys.exit(f"No test with id '{only}'")
    if not include_mcp:
        tests = [t for t in tests if not t.get("needs_mcp")]
    return tests


def coverage_problems(builds):
    """(errors, warnings) about how the tests line up with the skills that exist."""
    names = {b["name"] for b in builds}
    tests = load_tests()
    errors = [f"test '{t['id']}' is for skill '{expected_skill(t)}', which isn't one of the skills here "
              f"({', '.join(sorted(names))}). Use the name: from that skill's SKILL.md."
              for t in tests if expected_skill(t) not in names]
    tested = {expected_skill(t) for t in tests} | {t["skill"] for t in tests}
    warnings = [f"skill '{n}' has no behavior tests. Add some to claude-rhino-kit/evals/behavior_tests.json."
                for n in sorted(names - tested)]
    return errors, warnings


CODE_BLOCK = re.compile(r"```(?:python|py)[ \t]*\n(.*?)```", re.S)
# Errors that mean the code misuses the SDK. Anything else (e.g. the answer's own `raise RuntimeError` firing
# because a mock never reports "Completed") only means the mock couldn't take the code further.
SDK_ERRORS = ("ImportError", "ModuleNotFoundError", "AttributeError", "ValidationError", "SyntaxError")


def check_answer_code(answer, timeout=120):
    """Run the answer's rhino_health code blocks through validate_skills.py, like the skill's own examples.

    Returns (number of blocks checked, list of SDK-misuse problems). Blocks that don't use the SDK, or that are
    meant to run inside a container (they read /input or /output), are not checked."""
    blocks = [b for b in CODE_BLOCK.findall(answer)
              if ("rhino_health" in b or "session." in b) and "/input" not in b and "/output" not in b]
    if not blocks:
        return 0, []
    with tempfile.TemporaryDirectory(prefix="answer-code-") as tmp:
        md = Path(tmp) / "answer.md"
        md.write_text("\n\n".join(f"```python\n{b}```" for b in blocks))
        try:
            r = subprocess.run([sys.executable, str(KIT / "validate_skills.py"), str(md)],
                               capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:  # e.g. a polling loop that never ends against a mock
            return len(blocks), []
    problems = []
    for detail in re.findall(r"^FAIL\s+\S+\n\s+(.+)$", r.stdout, re.M):
        kind = detail.split(":", 1)[0]
        if kind == "ModuleNotFoundError" and "rhino_health" not in detail:
            continue  # pandas, numpy ...: not installed here, not an SDK mistake
        if kind in SDK_ERRORS or (kind == "TypeError" and "argument" in detail):
            problems.append(f"code: {detail}")
    return len(blocks), problems


def judge_rubric(test, answer, timeout=300):
    """Ask a separate Claude, with no skills, tools or connectors, whether the answer meets each rubric item.

    Returns a list of failed items ("rubric: ..."), or a note if the judge couldn't run."""
    items = test.get("rubric", [])
    if not items or shutil.which("claude") is None:
        return []
    numbered = "\n".join(f"{i}. {c}" for i, c in enumerate(items, 1))
    prompt = ("You are grading an AI assistant's answer. Judge only from the text below; don't use tools.\n\n"
              f"USER QUESTION:\n{test['prompt']}\n\nANSWER:\n<<<\n{answer}\n>>>\n\n"
              f"CRITERIA (each is pass/fail):\n{numbered}\n\n"
              'Reply with JSON only, no other text: {"results": [{"criterion": 1, "pass": true, "reason": "..."}, ...]}')
    with tempfile.TemporaryDirectory(prefix="rubric-judge-") as empty:
        try:
            r = subprocess.run(["claude", "-p", prompt, "--output-format", "text", "--allowedTools", "",
                                "--strict-mcp-config", "--mcp-config", '{"mcpServers": {}}',
                                "--setting-sources", "project"],
                               cwd=empty, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
            verdicts = json.loads(re.search(r"\{.*\}", r.stdout, re.S).group(0))["results"]
        except Exception:  # noqa: BLE001 - a judge failure must not hide the rest of the grade
            return ["rubric: the grader couldn't run; read the answer and check the rubric by hand"]
    failed = []
    for v in verdicts:
        i = int(v.get("criterion", 0))
        if not v.get("pass") and 1 <= i <= len(items):
            failed.append(f"rubric: {items[i - 1]} ({v.get('reason', '').strip()[:200]})")
    return failed


def grade(test, answer, loaded=None):
    """loaded: names of the skills Claude loaded (mode A), or None when unknown (by-hand mode)."""
    missing = [s for s in test.get("must_include", []) if s not in answer]
    forbidden = [s for s in test.get("must_not_include", []) if s in answer]
    forbidden += [f"/{p}/" for p in test.get("must_not_match", []) if re.search(p, answer, re.S)]
    if loaded is not None:
        expected = expected_skill(test)
        if expected not in loaded:
            missing.append(f"skill {expected} was not loaded")
        forbidden += [f"skill {s} was loaded" for s in test.get("must_not_load", []) if s in loaded]
    _, code_problems = check_answer_code(answer)
    forbidden += code_problems
    missing += judge_rubric(test, answer)
    return not missing and not forbidden, missing, forbidden


# ---------------------------------------------------------------- running Claude

def ask_claude(prompt, sandbox, timeout):
    """Returns (answer text, skills loaded, Claude's startup report)."""
    cmd = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose",
           "--allowedTools", "Skill,Read,Glob,Grep",
           "--strict-mcp-config", "--mcp-config", '{"mcpServers": {}}',  # no MCP servers or connectors
           "--setting-sources", "project"]                                # no personal plugins or settings
    try:
        r = subprocess.run(cmd, cwd=sandbox, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return "[no answer: timed out]", [], {}
    init, loaded, answer = {}, [], ""
    for line in r.stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            init = event
        elif event.get("type") == "assistant":
            for part in event.get("message", {}).get("content", []):
                if part.get("type") == "tool_use" and part.get("name") == "Skill":
                    skill = str(part.get("input", {}).get("skill", "")).split(":")[-1]
                    if skill and skill not in loaded:
                        loaded.append(skill)
        elif event.get("type") == "result":
            answer = event.get("result") or ""
    if r.returncode != 0 or not answer:
        return f"[claude exited with code {r.returncode}]\n{answer}\n{r.stderr}", loaded, init
    return answer, loaded, init


def check_isolation(init, builds):
    """Problems with the environment Claude reported at startup (empty list when it is isolated)."""
    problems = []
    if init.get("mcp_servers"):
        names = [s.get("name", "?") if isinstance(s, dict) else str(s) for s in init["mcp_servers"]]
        problems.append(f"MCP servers were available: {', '.join(names)}")
    ours = {b["name"] for b in builds}
    available = [str(s).split(":")[-1] for s in init.get("skills", [])]
    missing = sorted(ours - set(available))
    extra = sorted({s for s in available if "rhino" in s.lower()} - ours)
    if missing:
        problems.append(f"skills under test not available to Claude: {', '.join(missing)}")
    if extra:
        problems.append(f"other Rhino skills were available: {', '.join(extra)}")
    return problems


def loaded_label(loaded, builds):
    versions = {b["name"]: b["version"] for b in builds}
    return ", ".join(f"{s} v{versions[s]}" if s in versions else s for s in loaded) or "none"


# ---------------------------------------------------------------- report

def report(rows, out_dir, header):
    lines = ["# Behavior test results", ""] + [f"    {l}" for l in header] + [""]
    lines += ["| Test | Result | Skill loaded | Missing | Should not appear | Notes |", "|---|---|---|---|---|---|"]
    for t, ok, missing, forbidden, loaded in rows:
        lines.append(f"| {t['id']} | {'PASS' if ok else 'FAIL'} | {loaded} | {', '.join(f'`{m}`' for m in missing)} | "
                     f"{', '.join(f'`{f}`' for f in forbidden)} | {t.get('notes', '')} |")
    passed = sum(1 for r in rows if r[1])
    lines += ["", f"**{passed} of {len(rows)} passed.** Tests with notes need a human look even when they pass."]
    (out_dir / "REPORT.md").write_text("\n".join(lines) + "\n")
    print(lines[-1])
    print(f"Full report: {out_dir / 'REPORT.md'}")
    return passed == len(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--print-prompts", action="store_true")
    ap.add_argument("--grade", metavar="FOLDER")
    ap.add_argument("--only")
    ap.add_argument("--include-mcp-tests", "--include-cohort", dest="include_mcp", action="store_true",
                    help="also run tests marked needs_mcp in automatic mode (they can't use live MCP tools here)")
    ap.add_argument("--timeout", type=int, default=300, help="seconds per prompt (default 300)")
    args = ap.parse_args()

    if args.grade:
        folder = Path(args.grade)
        if not folder.is_absolute():
            folder = (KIT / folder) if (KIT / folder).exists() else Path.cwd() / folder
        rows = []
        for t in load_tests(args.only):
            f = folder / f"{t['id']}.md"
            if not f.exists():
                print(f"SKIP  {t['id']} (no {f.name})")
                continue
            ok, missing, forbidden = grade(t, f.read_text())
            print(f"{'PASS' if ok else 'FAIL'}  {t['id']}")
            rows.append((t, ok, missing, forbidden, "not checked (by hand)"))
        header = ["Answers pasted by hand from claude.ai. Which skill version produced them, and that the Rhino MCP",
                  "connectors were off, is what the person running the test checked; the grader can't see it."]
        return 0 if report(rows, folder, header) else 1

    builds, problems = latest_builds()
    print("\n".join(describe_builds(builds)) + "\n")
    errors, warnings = coverage_problems(builds)
    for w in warnings:
        print(f"WARNING: {w}")
    if problems or errors:
        print("Can't test yet:\n" + "\n".join(f"  - {p}" for p in problems + errors))
        return 1

    if args.print_prompts:
        print("Upload exactly these files to your claude.ai account (replace or turn off any older version of the\n"
              "same skill). For every prompt, start a NEW chat with the Rhino MCP connectors turned off, so the\n"
              "answer comes from the skill and not from a live connector. Check that Claude shows it used the skill.\n")
        for t in load_tests(args.only):
            print(f"--- {t['id']}  (expected skill: {expected_skill(t)}; "
                  f"save the answer as evals/manual/{t['id']}.md)\n{t['prompt']}\n")
        return 0

    if shutil.which("claude") is None:
        sys.exit("The `claude` command isn't installed, so automatic mode can't run.\n"
                 "Use the by-hand mode instead:  python run_behavior_tests.py --print-prompts\n"
                 "(or install Claude Code: https://docs.claude.com/en/docs/claude-code)")

    out = KIT / "evals" / "results" / dt.datetime.now().strftime("%Y-%m-%d_%H%M")
    out.mkdir(parents=True, exist_ok=True)
    tests = load_tests(args.only, args.include_mcp)
    skipped = [t["id"] for t in load_tests(args.only) if t not in tests]
    if skipped:
        print(f"Skipping {len(skipped)} test(s) that need live MCP tools ({', '.join(skipped)}); test them by hand "
              "(--print-prompts) or add --include-mcp-tests.")
    sandbox = make_sandbox(builds)
    print(ISOLATION)
    print(f"Running {len(tests)} tests (about a minute each). Answers are saved in {out}\n")
    header = describe_builds(builds) + [ISOLATION]
    rows = []
    try:
        for i, t in enumerate(tests):
            answer, loaded, init = ask_claude(t["prompt"], sandbox, args.timeout)
            if answer.startswith("[claude exited") or answer.startswith("[no answer"):
                print(f"ERROR {t['id']}: Claude didn't answer.\n{answer.strip()[:600]}")
                if i == 0:
                    sys.exit("\nStopping: the claude command isn't working here (for example, not signed in).\n"
                             "Run `claude` once in this terminal to sign in, or use the by-hand mode:\n"
                             "    bash claude-rhino-kit/behavior-test.sh --print-prompts")
            isolation_problems = check_isolation(init, builds) if init else ["Claude sent no startup report"]
            if isolation_problems:
                sys.exit("\nStopping: the test environment isn't isolated, so answers might not come from the skill "
                         "builds above:\n" + "\n".join(f"  - {p}" for p in isolation_problems))
            if i == 0:
                print("Verified from Claude's startup report: MCP servers: none; Rhino skills available: "
                      + ", ".join(f"{b['name']} v{b['version']}" for b in builds) + "\n")
            label = loaded_label(loaded, builds)
            available = ", ".join("dist/" + b["path"].name for b in builds)
            (out / f"{t['id']}.md").write_text(
                f"# {t['id']}\n\n**Prompt:** {t['prompt']}\n\n"
                f"**Skill builds available:** {available}  \n"
                f"**Skill(s) Claude loaded:** {label}  \n**MCP servers / connectors:** none\n\n---\n\n{answer}")
            ok, missing, forbidden = grade(t, answer, loaded)
            print(f"{'PASS' if ok else 'FAIL'}  {t['id']}   [skill loaded: {label}]"
                  + (f"   missing: {missing}" if missing else "")
                  + (f"   should not appear: {forbidden}" if forbidden else ""))
            rows.append((t, ok, missing, forbidden, label))
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)
    return 0 if report(rows, out, header) else 1


if __name__ == "__main__":
    sys.exit(main())
