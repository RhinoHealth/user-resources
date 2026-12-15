#!/usr/bin/env python3
"""
Check that the skills make Claude answer correctly, using the prompts in evals/behavior_tests.json.

Two ways to run it:

  A. Automatic (needs the `claude` command from Claude Code):
         python run_behavior_tests.py
     Sends each prompt to Claude with the local skills from .claude/skills/ (run build_skills.py first),
     saves every answer, and grades it. Claude can read files but cannot run commands, edit files or
     call Rhino tools during the test.

  B. By hand in claude.ai (tests the skills exactly as your users get them):
         python run_behavior_tests.py --print-prompts
     For each prompt: start a new chat, paste the prompt, copy Claude's whole answer into
     evals/manual/<test id>.md. Then grade all of them:
         python run_behavior_tests.py --grade evals/manual

Options: --only <test id> runs one test; --include-cohort also runs cohort-builder tests in mode A
(they mostly need the Rhino MCP tools, so they are better done by hand in claude.ai).

Grading is a quick automatic screen: each answer must contain every must_include item and none of the
must_not_include items. Read the "notes" of any test that has them; those need a human look.
"""
import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent
ROOT = KIT.parent
TESTS = KIT / "evals" / "behavior_tests.json"


def load_tests(only=None, include_cohort=True):
    tests = json.loads(TESTS.read_text())["tests"]
    if only:
        tests = [t for t in tests if t["id"] == only]
        if not tests:
            sys.exit(f"No test with id '{only}'")
    if not include_cohort:
        tests = [t for t in tests if t["skill"] != "rhino-cohort-builder"]
    return tests


def grade(test, answer):
    missing = [s for s in test.get("must_include", []) if s not in answer]
    forbidden = [s for s in test.get("must_not_include", []) if s in answer]
    return not missing and not forbidden, missing, forbidden


def ask_claude(prompt, timeout):
    cmd = ["claude", "-p", prompt, "--output-format", "text", "--allowedTools", "Skill,Read,Glob,Grep"]
    try:
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        return r.stdout if r.returncode == 0 else f"[claude exited with code {r.returncode}]\n{r.stdout}\n{r.stderr}"
    except subprocess.TimeoutExpired:
        return "[no answer: timed out]"


def report(rows, out_dir):
    lines = ["# Behavior test results", "", "| Test | Result | Missing | Should not appear | Notes |", "|---|---|---|---|---|"]
    for t, ok, missing, forbidden in rows:
        lines.append(f"| {t['id']} | {'PASS' if ok else 'FAIL'} | {', '.join(f'`{m}`' for m in missing)} | "
                     f"{', '.join(f'`{f}`' for f in forbidden)} | {t.get('notes', '')} |")
    passed = sum(1 for r in rows if r[1])
    lines += ["", f"**{passed} of {len(rows)} passed.** Tests with notes need a human look even when they pass."]
    (out_dir / "REPORT.md").write_text("\n".join(lines))
    print("\n".join(lines[-1:]))
    print(f"Full report: {out_dir / 'REPORT.md'}")
    return passed == len(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--print-prompts", action="store_true")
    ap.add_argument("--grade", metavar="FOLDER")
    ap.add_argument("--only")
    ap.add_argument("--include-cohort", action="store_true")
    ap.add_argument("--timeout", type=int, default=300, help="seconds per prompt (default 300)")
    args = ap.parse_args()

    if args.print_prompts:
        for t in load_tests(args.only):
            print(f"--- {t['id']}  (save the answer as evals/manual/{t['id']}.md)\n{t['prompt']}\n")
        return 0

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
            rows.append((t, ok, missing, forbidden))
        return 0 if report(rows, folder) else 1

    if shutil.which("claude") is None:
        sys.exit("The `claude` command isn't installed, so automatic mode can't run.\n"
                 "Use the by-hand mode instead:  python run_behavior_tests.py --print-prompts\n"
                 "(or install Claude Code: https://docs.claude.com/en/docs/claude-code)")
    if not (ROOT / ".claude" / "skills").exists():
        sys.exit("No local skills found. Run build first:  bash claude-rhino-kit/build.sh")

    out = KIT / "evals" / "results" / dt.datetime.now().strftime("%Y-%m-%d_%H%M")
    out.mkdir(parents=True, exist_ok=True)
    tests = load_tests(args.only, args.include_cohort)
    print(f"Running {len(tests)} tests (about a minute each). Answers are saved in {out}\n")
    rows = []
    for i, t in enumerate(tests):
        answer = ask_claude(t["prompt"], args.timeout)
        if answer.startswith("[claude exited") or answer.startswith("[no answer"):
            print(f"ERROR {t['id']}: Claude didn't answer.\n{answer.strip()[:600]}")
            if i == 0:
                sys.exit("\nStopping: the claude command isn't working here (for example, not signed in).\n"
                         "Run `claude` once in this terminal to sign in, or use the by-hand mode:\n"
                         "    bash claude-rhino-kit/behavior-test.sh --print-prompts")
        (out / f"{t['id']}.md").write_text(f"# {t['id']}\n\n**Prompt:** {t['prompt']}\n\n---\n\n{answer}")
        ok, missing, forbidden = grade(t, answer)
        print(f"{'PASS' if ok else 'FAIL'}  {t['id']}" + (f"   missing: {missing}" if missing else "")
              + (f"   should not appear: {forbidden}" if forbidden else ""))
        rows.append((t, ok, missing, forbidden))
    return 0 if report(rows, out) else 1


if __name__ == "__main__":
    sys.exit(main())
