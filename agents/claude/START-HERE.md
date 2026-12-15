# Rhino Claude skills: how to test, build and publish

This folder holds Rhino's two Claude skills and the tools to test them. Follow these steps every time you change
a skill, and whenever Rhino releases a new version of the Python SDK. No coding knowledge is needed: you copy
commands into VS Code, or ask Claude in VS Code to do it for you.

```
claude/
├── START-HERE.md            ← this guide
├── rhino-sdk/               ← SKILL 1: writing rhino-health Python code. Edit files here.
├── rhino-cohort-builder/    ← SKILL 2: building cohorts with the Rhino MCP tools. Edit files here.
├── claude-rhino-kit/        ← test and build tools (never uploaded)
└── dist/                    ← the finished .skill files to upload (created by step 3; don't edit)
```

Only edit files in the two skill folders. `dist/` and the hidden `.venv/` and `.claude/` folders are rebuilt
by the tools.

---

## Before you start (once per computer)

1. **Open this folder in VS Code:** File → Open Folder… → choose
   `Desktop/workspace/user-resources/agents/claude` → Open.
2. **Open a terminal inside VS Code:** Terminal → New Terminal. A panel opens at the bottom, already "inside"
   this folder. You paste each command there and press Enter.
3. **Run the setup:**
   ```
   bash claude-rhino-kit/setup.sh
   ```
   ✅ Success looks like: `Setup complete. Rhino SDK version: 2.3.0` (or a newer number).
   ❌ If it says Python 3.10 or newer wasn't found: install Python from https://www.python.org/downloads/,
   close and reopen VS Code, and run the command again.

Running setup again later is safe; it also updates the SDK.

> **Prefer to let Claude do it?** In the Claude panel in VS Code, paste:
> *"Open START-HERE.md and run the 'Before you start' setup for me. Tell me if anything fails."*
> Claude will ask permission before running each command; approve it.

---

## Every time you change a skill

### Step 1: Make your edit
Change files only inside `rhino-sdk/` or `rhino-cohort-builder/`. Then open that skill's `SKILL.md` and raise
the `version:` number near the top (for example `1.0.0` → `1.0.1` for a small fix, `1.1.0` for new content), so
you can tell which version people have.

### Step 2: Check (1 minute, no login)
```
bash claude-rhino-kit/check.sh
```
This checks that each skill is well formed, that every file it points to exists, and that every piece of example
code really works with the Rhino SDK.
✅ Success: the last line says `RESULT: ALL CHECKS PASSED`.
❌ Each `FAIL` line names the file and line number, and what's wrong. Fix it (or ask Claude: *"Fix the failures
from claude-rhino-kit/check.sh"*), then run the check again.

### Step 3: Build the upload files
```
bash claude-rhino-kit/build.sh
```
This checks each skill again and packages every skill that passes into `dist/` (for example
`dist/rhino-sdk.skill`). ✅ Success: the last line says `Done.`
❌ `NOT BUILT: <skill>` means that skill failed a check; it lists why. The other skills are still built.

### Step 4: Test against a real Rhino environment (5 minutes; do this when you changed code examples)
```
bash claude-rhino-kit/smoke-test.sh
```
It asks for the environment (pick the number for `SOLUTIONS_GCP_URL` for internal testing), your email, a
project name, one numeric column (e.g. `Height`) and one category column (e.g. `Gender`), then your password.
It only reads and computes; it never creates or deletes anything.
✅ Success: `RESULT: ALL CHECKS PASSED`.

### Step 5: Check Claude's answers (15–20 minutes)
This sends 15 test questions to Claude and checks the answers. Use **one** of these:

**A. Automatic, in VS Code** (needs Claude Code installed; if it isn't, the command tells you):
```
bash claude-rhino-kit/behavior-test.sh
```
Step 3 must have run first: it puts copies of the skills where Claude in VS Code can find them.
✅ Success: `15 of 15 passed` (13 when cohort tests are skipped, which is the default).
A report with every answer is saved in `claude-rhino-kit/evals/results/<date>/REPORT.md`.

**B. By hand, in claude.ai** (tests exactly what your users get; do this before publishing to the org):
1. Upload the new files from `dist/` to your own Claude account first (step 6, part 1).
2. Show the questions: `bash claude-rhino-kit/behavior-test.sh --print-prompts`
3. For each question: start a **new** chat in claude.ai, paste the question, then copy Claude's whole answer
   into a new file named after the test, inside `claude-rhino-kit/evals/manual/`
   (for example `claude-rhino-kit/evals/manual/filter-row.md`).
4. Grade them all: `bash claude-rhino-kit/behavior-test.sh --grade evals/manual`

Tests marked with notes (mostly the cohort tests) also need a quick read: for example, Claude should ask a
clarifying question rather than give a number.

A test can fail because Claude worded something differently while the answer is still right. Open the
answer in the report and judge it; change the test in `claude-rhino-kit/evals/behavior_tests.json` if the
criteria are too strict.

### Step 6: Publish
1. **Your own account first.** In claude.ai, open the page where you manage your skills and upload
   `dist/rhino-sdk.skill` and `dist/rhino-cohort-builder.skill`. If an older copy of the same skill is listed,
   replace it or turn it off, so Claude never sees two versions.
2. **Then the organization.** Submit the skill to the Rhino organization's skill library from the same page.
   Only an organization Owner can install a skill for everyone (Organization settings → Plugins & skills →
   Add → Upload a skill). Send them the two files from `dist/` along with the version numbers.
3. **Then GitHub.** Commit this folder (including `dist/`) to the `user-resources` repository, so the
   repository always has the latest published version and anyone outside Rhino can download it.

---

## When Rhino releases a new SDK version
```
bash claude-rhino-kit/update-sdk.sh
```
This updates the SDK, rewrites the skill's API and metrics reference files from the new version, and runs the
check. If the check fails, the new SDK changed something the skill teaches: fix it, then continue from step 3.
Raise the skill's `version:` number too.

---

## Ask Claude in VS Code to do any step
Paste one of these into the Claude panel:

| You want to… | Say |
|---|---|
| Run the whole checklist | *"Follow START-HERE.md steps 2 and 3 and tell me the results."* |
| Fix failures | *"Run claude-rhino-kit/check.sh and fix what fails. Explain each change."* |
| Add something to a skill | *"Add <topic> to the rhino-sdk skill's references, then run check.sh."* |
| Update for a new SDK | *"Follow 'When Rhino releases a new SDK version' in START-HERE.md."* |
| Understand a failing test | *"Explain why behavior test <id> failed, using the latest report."* |

Claude in VS Code asks before running commands. Approve the ones from this guide. Don't share your Rhino password
with Claude: type it only when the smoke test asks, in the terminal.

---

## Things to know

- **Skill names.** Each skill's name is the `name:` line at the top of its `SKILL.md`. That name is what
  appears in Claude, and it must stay the same between versions, or an upload creates a second skill instead of
  replacing the old one. Lowercase letters, numbers and hyphens only.
- **Cohort builder reference files.** `rhino-cohort-builder/SKILL.md` points to five files in
  `rhino-cohort-builder/references/`. Until they're in that folder, step 2 reports them as missing and step 3
  won't build that skill.
- **Example code.** The files in `rhino-sdk/references/examples/` come from Rhino's public `user-resources`
  examples. The check reads them but never runs them.

## Troubleshooting

| You see | Do this |
|---|---|
| `bash: ... No such file or directory` | The terminal isn't in this folder. Close it, open this folder in VS Code (File → Open Folder), and open a new terminal. |
| `The test tools aren't set up yet` | Run `bash claude-rhino-kit/setup.sh`. |
| `Python 3.10 or newer is needed` | Install Python from python.org, reopen VS Code, run setup again. |
| `Install failed` during setup | Check your internet connection or VPN, then run setup again. |
| `NOT BUILT: <skill>` | That skill failed a check. Fix the `FAIL` lines listed under it, then build again. |
| `The claude command isn't installed` | Use option B in step 5, or install Claude Code. |
| Smoke test: `login` fails | Wrong environment, password, or MFA code. The default environment is production. |
| Smoke test: `get_project_by_name` fails | The project name must match exactly, in the environment you picked. |
