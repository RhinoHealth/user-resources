# Rhino FCP Claude Skills

## Description

This folder holds **Claude skills** for the Rhino Federated Computing Platform (FCP), plus the tools to check,
test and package them.

A *skill* is a small package of instructions and reference files. Once added to Claude, it teaches Claude how to
do one job well. For example, the `rhino-sdk` skill teaches Claude to write correct Python code for the Rhino SDK.
Claude decides by itself when a skill is relevant and loads it automatically.

This guide is for two kinds of readers:

- **You just want to use the skills.** Read [Using the skills](#using-the-skills) to see what each one does and
  needs, then [Install the skills](#install-the-skills). It takes a few minutes and needs no setup.
- **You maintain the skills** (Rhino staff, or a customer keeping their own copy). Follow
  [Prerequisites](#prerequisites), [Before you start](#before-you-start-once-per-computer) and
  [Every time you change a skill](#every-time-you-change-a-skill).

No coding knowledge is needed. You copy commands into a terminal, or ask Claude to run them for you.

**Contents:** [Key terms](#key-terms) · [Resources](#resources) · [Using the skills](#using-the-skills) ·
[Install the skills](#install-the-skills) · [Prerequisites](#prerequisites) ·
[Before you start](#before-you-start-once-per-computer) ·
[Every time you change a skill](#every-time-you-change-a-skill) ·
[Sharing as a Claude Code plugin](#sharing-as-a-claude-code-plugin-not-set-up-yet) ·
[Adding a new skill](#adding-a-new-skill) · [New SDK version](#when-rhino-releases-a-new-sdk-version) ·
[Ask Claude to do it](#ask-claude-to-do-any-step) · [Things to know](#things-to-know) ·
[Troubleshooting](#troubleshooting) · [Getting help](#getting-help)

### Key terms

| Term | Meaning |
|---|---|
| **Skill** | A folder with a `SKILL.md` file (instructions for Claude) and optional reference files. |
| **`.skill` file** | A skill packaged into one file (a zip) that you upload to Claude. Built into `dist/` by step 3. |
| **Skill name** | The `name:` line at the top of `SKILL.md`, e.g. `rhino-sdk`. This is how Claude identifies the skill. |
| **Version** | The `version:` line in `SKILL.md`, e.g. `1.0.2`. It's also in each `.skill` file name. |
| **Terminal** | A text window where you type commands. Most editors (IDEs) have one built in. |
| **IDE** | A code editor such as VS Code or PyCharm. Any IDE works; so does a plain terminal. |
| **Claude Code** | Claude's coding assistant. It runs in a terminal or inside an IDE, and can run this guide's steps for you. |
| **Rhino SDK** | `rhino-health`, the Python package for working with Rhino FCP from code. |
| **MCP connector** | A live connection that lets Claude use Rhino FCP tools directly. Separate from skills. |
| **Environment** | Which Rhino FCP server you log in to. Customers use `PROD_AWS_URL` (most common), `PROD_GCP_URL` or `PROD_US2_GCP_URL`. |

---

## Resources

```
claude/
├── claude-rhino-cohort-builder/      ← SKILL: building cohorts with the Rhino MCP tools. Edit files here.
├── claude-rhino-kit/                 ← the tools. You run the .sh files; each calls the .py file next to it
│   ├── evals/
│   │   ├── behavior_tests.json       ← test questions for every skill, and what a good answer contains
│   │   ├── manual/                   ← answers you paste from claude.ai for grading (not committed)
│   │   └── results/<date_time>/      ← answers and REPORT.md from each automatic test run (not committed)
│   ├── _common.sh                    ← shared by the other .sh files (finds .venv/); never run it directly
│   ├── behavior-test.sh  → run_behavior_tests.py    step 5: ask Claude the test questions, grade the answers
│   ├── build.sh          → build_skills.py          step 3: check, then package dist/<folder>-v<version>.skill
│   ├── check.sh          → validate_skills.py       step 2: structure, links and every code example vs the SDK
│   ├── README.md                     ← one-line summary of every tool
│   ├── setup.sh                      ← one-time: creates .venv/ with the latest Rhino SDK
│   ├── smoke-test.sh     → live_smoke_test.py       step 4: SDK patterns against a real Rhino environment
│   └── update-sdk.sh     → generate_references.py   after an SDK release: refresh the SDK reference files
├── claude-rhino-sdk/                 ← SKILL: writing rhino-health Python code. Edit files here.
│   ├── references/                   ← extra files the skill points Claude to (loaded only when needed)
│   ├── scripts/                      ← a helper script the skill tells Claude to run
│   └── SKILL.md                      ← the skill itself: name, description, version and instructions
├── dist/                             ← built .skill files. Created by step 3; don't edit
│   ├── previous/                     ← older builds, kept with their version number
│   └── <folder>-v<version>.skill     ← the newest build of each skill: the one you test and install
├── CHANGELOG.md                      ← what changed in each version of each skill
├── CLAUDE.md                         ← rules for Claude (and people) editing this folder
└── README.md                         ← this guide

Hidden folders made by the tools (don't edit): .venv/ (private Python environment, made by setup.sh) and
.claude/skills/ (a copy made by step 3, so Claude Code can use the skills while you work in this folder).
```

**Skills in this folder today.** More can be added; every tool works on all of them.

| Folder | Skill name in Claude | What it helps with |
|---|---|---|
| [`claude-rhino-cohort-builder/`](./claude-rhino-cohort-builder/SKILL.md) | `rhino-cohort-builder` | Defining, counting and analyzing patient cohorts with the Rhino MCP tools |
| [`claude-rhino-sdk/`](./claude-rhino-sdk/SKILL.md) | `rhino-sdk` | Writing, explaining and debugging `rhino-health` Python SDK code |

Every tool script starts with a detailed comment explaining what it checks, where, and why. Open the `.py` file
to read it, or add `--help` to any command, e.g. `bash claude-rhino-kit/check.sh --help`.

---

## Using the skills

### What each skill needs

| Skill | What it does | What else you need |
|---|---|---|
| `rhino-sdk` | Writes, explains and fixes Python code that uses the Rhino SDK (`rhino-health`). Claude writes the code; **you** run it on your computer. | To run the code: Python 3.10+, `pip install rhino-health`, and a Rhino FCP login. No connector needed. |
| `rhino-cohort-builder` | Defines patient cohorts and runs counts and analyses (e.g. survival) on your Rhino FCP project, **live**, through the Rhino MCP connector. | **The Rhino MCP connector**, connected in the same Claude where the skill is installed ([how](#connecting-the-rhino-mcp-connector)), and a Rhino FCP login with access to the project. Without the connector it can only explain and plan, not compute. |

### Connecting the Rhino MCP connector
Only needed for `rhino-cohort-builder`. The connector is what lets Claude reach your Rhino FCP projects; the
skill only teaches Claude how to use it well.

1. **Get the connector URL from Rhino.** Ask your Rhino contact or [support@rhinofcp.com](mailto:support@rhinofcp.com)
   for the Rhino MCP connector address for your environment (for example, production on AWS).
2. **Add it where you use Claude:**
   - **claude.ai or the desktop app (personal plans):** Customize → Connectors → **+ Add** → **Add custom
     connector**, paste the URL, then click **Connect** and sign in with your Rhino FCP account.
   - **Team or Enterprise organizations:** an organization Owner adds it once under Organization settings →
     Connectors. Each person then opens Connectors, finds it and clicks **Connect** to sign in with their own
     Rhino FCP account.
   - **Claude Code:** in a terminal, run `claude mcp add --transport http rhino <URL> --scope user` (`--scope
     user` makes it available in every project). Then start Claude Code, type `/mcp`, choose `rhino` and
     sign in in the browser window that opens.
3. **Check it works.** Ask Claude: *"Check my Rhino connection and tell me who I'm logged in as."*

Menu names in Claude change from time to time. If a step doesn't match what you see, search Claude's help
center for "custom connectors". Each person signs in with their own Rhino FCP account, so Claude can only see
the projects and data that person is allowed to see.

### rhino-sdk: what to ask
Example questions:
- *"How do I log in to Rhino with the Python SDK?"*
- *"Write a script that computes the average Height across all datasets in project 'Demo', for women only."*
- *"Is systolic blood pressure different between smokers and non-smokers? Which Rhino metric should I use?"*
- *"Run a Cox model for time_to_death with event died and covariates age and treatment across all my sites."*
- *"I get `ImportError: cannot import name 'FilterVariable'`. Here's my code: …"*
- *"Plan a workflow: harmonize our site datasets to OMOP, then compute Kaplan-Meier survival."*

What to expect:
- **Complete scripts:** you get a full script with your project and column names filled in where you gave them,
  and clear placeholders where you didn't.
- **Your environment:** scripts log in to `PROD_AWS_URL` by default. If your organization uses Google Cloud,
  say so and Claude switches to `PROD_GCP_URL` or `PROD_US2_GCP_URL`.
- **Passwords:** the script asks for your password when it runs; Claude never puts it in the code. Don't
  paste your password into the chat.
- **Federated results:** the SDK returns aggregate results (counts, means, model coefficients), never patient
  rows.

What it won't do: run the code or touch your data itself (use `rhino-cohort-builder` for live answers), or
invent metrics or options the SDK doesn't have. It says so instead.

### rhino-cohort-builder: what to ask
Example questions:
- *"How many patients aged 40 or older have a COPD diagnosis, with at least 365 days of enrollment before it?"*
- *"Show me the attrition funnel for that cohort, step by step."*
- *"Compare survival between patients who started drug A and drug B."*
- *"Change the age cutoff to 50 and show me how the counts change."*

What to expect:
- **Questions first:** if your request is ambiguous (for example "started treatment *recently*"), Claude
  asks one focused question before computing anything.
- **Asks before changing anything:** Claude asks before saving a cohort as a new dataset or making any
  other change in your project.
- **Aggregate results only:** results are counts and statistics. Small counts that the platform suppresses
  are shown as suppressed, not as exact numbers, and patient-level rows, identifiers or dates are never returned.
- **Your project's permissions apply:** if the project doesn't allow pooled statistics across sites,
  Claude tells you instead of working around it.

---

## Install the skills

Install the newest files in `dist/` (not `dist/previous/`). The version is in each file name, and
[`CHANGELOG.md`](./CHANGELOG.md) says what changed in each version.

**Getting the files from GitHub** (if you don't have this folder on your computer):
1. Open the `agents/claude/dist/` folder in Rhino's [`user-resources`](https://github.com/RhinoHealth/user-resources)
   repository.
2. Click a `.skill` file.
3. Click the download button ("Download raw file").

Then choose where to install them. A, B and C can be combined.

#### A. Your own Claude account
1. **Turn on code execution.** Skills need "Code execution and file creation" switched on. On a personal plan
   it's under Settings → Capabilities. In a Team or Enterprise organization, an Owner turns it on for everyone.
2. **Upload each skill.** In Claude (claude.ai or the desktop app), go to Customize → Skills, click **+**,
   choose **Create skill** → **Upload a skill**, and pick the `.skill` file.
3. **Remove old versions.** If an older copy of the same skill is listed, delete it or turn it off, so Claude
   never sees two versions.

Menu names in Claude change from time to time. If these steps don't match what you see, search Claude's help
center for "use skills in Claude".

#### B. Everyone in your organization
Only an organization **Owner** can install a skill for everyone, from Organization settings (look for
"Plugins & skills"). Test the files in your own account first (A), then send them to your Owner along with the
relevant [`CHANGELOG.md`](./CHANGELOG.md) entries. If the skill needs the Rhino MCP connector, the Owner should
add that too ([how](#connecting-the-rhino-mcp-connector)).

#### C. Claude Code (in an IDE or a terminal)
Claude Code reads skills from folders instead of uploads. A `.skill` file is a zip containing one folder named
after the skill. Unzip it into one of these places:
- **Just for you, in every project:** `~/.claude/skills/`
- **For everyone working in one project:** `<that project>/.claude/skills/`. Commit it with the project.

Delete the old folder for that skill first, then unzip. For example, on macOS, Linux, WSL or Git Bash:
```
rm -rf ~/.claude/skills/rhino-sdk
unzip dist/claude-rhino-sdk-v1.0.2.skill -d ~/.claude/skills/
```
On Windows (PowerShell), delete `%USERPROFILE%\.claude\skills\rhino-sdk` and then run
`tar -xf dist\claude-rhino-sdk-v1.0.2.skill -C $env:USERPROFILE\.claude\skills`.
Restart Claude Code to pick up the change. (A simpler option, a plugin marketplace, is described in
[Sharing as a Claude Code plugin](#sharing-as-a-claude-code-plugin-not-set-up-yet).)

#### D. Rhino staff only: the public `user-resources` repository
**Customers can skip this.** Rhino staff commit this folder, including `dist/`, to Rhino's public
`user-resources` repository, so the newest versions are always available to download. The repository is
public: never commit credentials, customer names or data, or internal-only details.

---

## Prerequisites

To **install** the skills you only need a Claude account (or Claude Code), plus the Rhino MCP connector for
`rhino-cohort-builder`. See [Using the skills](#using-the-skills) and [Install the skills](#install-the-skills).

To **maintain** them you also need:

| What | Why | Where to get it |
|---|---|---|
| Python 3.10 or newer | Runs the check, build and test tools | [python.org/downloads](https://www.python.org/downloads/) |
| A bash terminal | The tools are bash scripts | Built into macOS and Linux. On Windows, use WSL (recommended) or Git Bash. |
| Internet access | Setup downloads the Rhino SDK from PyPI | |
| Claude Code (optional) | Step 5 option A, and asking Claude to run steps for you | [Claude Code docs](https://docs.claude.com/en/docs/claude-code) |
| A Rhino FCP login (optional) | Step 4 only | Your Rhino FCP administrator |

---

## Before you start (once per computer)

**1. Open a terminal in this `claude/` folder.** Pick whichever setup you use.

*In the IDE of your choice (e.g., VS Code or PyCharm):*

| | VS Code | PyCharm |
|---|---|---|
| Open this folder | File → Open Folder… → choose the `claude` folder | File → Open… → choose the `claude` folder |
| Open a terminal | Terminal → New Terminal | View → Tool Windows → Terminal |
| Add Claude (optional) | Install the **Claude Code** extension | Install the **Claude Code** plugin (Settings → Plugins) |

The terminal opens already "inside" this folder. Other IDEs work the same way: open the folder, then open the
built-in terminal.

*In a plain terminal (no IDE):*
- **macOS:** open the Terminal app. **Linux:** open your terminal app.
- **Windows:** open WSL or Git Bash. The tools don't run in plain PowerShell or Command Prompt.
- Then move into this folder with `cd`, for example `cd ~/Desktop/user-resources/agents/claude`.

**2. Run the setup.** Paste this into the terminal and press Enter:
```
bash claude-rhino-kit/setup.sh
```
✅ **Success looks like:** `Setup complete. Rhino SDK version: 2.3.0` (or a newer number).
❌ **If it says Python 3.10 or newer wasn't found:** install Python from python.org, close and reopen your
terminal (or IDE), and run the command again.

Running setup again later is safe; it also updates the SDK.

> **Prefer to let Claude do it?** In Claude Code, paste:
> *"Open README.md and run the 'Before you start' setup for me. Tell me if anything fails."*
> Claude asks permission before running each command; approve it.

---

## Every time you change a skill

Follow these steps in order. Steps 2 and 3 take a minute; steps 4 and 5 are needed when indicated.

| Step | Command | Time | When |
|---|---|---|---|
| [1. Edit](#step-1-make-your-edit) | (your editor) | | Always |
| [2. Check](#step-2-check) | `bash claude-rhino-kit/check.sh` | 1 min | Always |
| [3. Build](#step-3-build-the-skill-files) | `bash claude-rhino-kit/build.sh` | 1 min | Always |
| [4. Live test](#step-4-test-against-a-real-rhino-environment) | `bash claude-rhino-kit/smoke-test.sh` | 5 min | You changed code examples in an SDK skill |
| [5. Claude's answers](#step-5-check-claudes-answers) | `bash claude-rhino-kit/behavior-test.sh` | ~1 min per test | Always before installing for others |
| [6. Install](#install-the-skills) | (see that section) | 5 min | When you're ready to share |

### Step 1: Make your edit
1. Change files only inside the skill folders.
2. Open that skill's `SKILL.md` and raise the `version:` number near the top: `1.0.0` → `1.0.1` for a small
   fix, `1.1.0` for new content. This is how you, and the people you share with, tell versions apart.
3. Add an entry for the new version to [`CHANGELOG.md`](./CHANGELOG.md): a `### <version> (<date>)` heading
   under the skill's `## <skill name>` section, and a few bullets saying what changed. Step 3 warns if you forget.
4. If you changed what the skill should do, add or update its test questions in
   `claude-rhino-kit/evals/behavior_tests.json` (see [step 5](#step-5-check-claudes-answers)).

### Step 2: Check
```
bash claude-rhino-kit/check.sh
```
This checks every skill folder, without logging in to anything:
- **Structure:** `SKILL.md` has a valid name and description.
- **Links:** every file the skill points to exists.
- **Code:** every Python example runs against the installed Rhino SDK. Wrong import paths, misspelled option
  names or wrong parameters fail here.

✅ **Success:** the last line says `RESULT: ALL CHECKS PASSED`.
❌ **Failures:** each `FAIL` line names the file and line number, and what's wrong. Fix it (or ask Claude:
*"Fix the failures from claude-rhino-kit/check.sh"*), then run the check again.

### Step 3: Build the skill files
```
bash claude-rhino-kit/build.sh
```
This checks each skill again, then packages every skill that passes into `dist/`. Each file is named after
its folder plus its version, for example `dist/claude-rhino-sdk-v1.0.2.skill`.

- **Older builds:** the build being replaced moves to `dist/previous/`, with its version still in the name. So
  `dist/` only ever holds the latest version of each skill.
- **Same version number:** if nothing changed, the existing file is kept. If files changed but you forgot to
  raise `version:`, the file is replaced and the output reminds you to raise it.

✅ **Success:** the last line says `Done.`
❌ **`NOT BUILT: <skill>`:** that skill failed a check, and the reasons are listed. The other skills are still
built, and the failed skill's last good build stays in `dist/` untouched.

### Step 4: Test against a real Rhino environment
**Only needed** when you changed code examples in a skill that teaches Rhino SDK code (today:
`claude-rhino-sdk`). You need a Rhino FCP login with access to at least one project.
```
bash claude-rhino-kit/smoke-test.sh
```
It asks for each choice with a numbered list, so you don't need to know any names in advance:

1. **Environment.** Press Enter for `PROD_AWS_URL`, the default. Customer environments are listed first
   (`PROD_AWS_URL`, `PROD_GCP_URL`, `PROD_US2_GCP_URL`); pick the one your organization logs in to. Everything
   under "Rhino-internal environments" is for Rhino staff only.
2. **Your email, MFA, and password.** The password is typed into the terminal and is never shown or saved.
3. **Project.** Type the number of a project your account can see.
4. **Dataset.** Type a number. Each dataset version has its own line with its row count and site, newest first,
   for example `Hospital A Data  v2  (500 rows, Hospital A)`.
5. **Columns.** You see every column in that dataset with its type; numeric ones are marked `<- number`.
   - Pick a **numeric** column that is a measurement (e.g. `Age`, `Height`), not an ID or code, even if the codes
     look like numbers.
   - Then pick a **category** column with a few repeated values (e.g. `Gender`).

Before anything runs, it prints exactly what is being tested: project, dataset, version and both columns. It
then tries the following on that one dataset version, printing `PASS` or `FAIL` for each:
- login and project and dataset lookups;
- a metric on one dataset, and the multi-dataset (pooled) metric call;
- a group-by;
- three kinds of filters.

It only reads and computes; it never creates, changes or deletes anything. To skip the questions (for example
in a script), pass the answers on the command line; `bash claude-rhino-kit/smoke-test.sh --help` lists them.

✅ **Success:** `RESULT: ALL CHECKS PASSED`.
❌ **Failures:** each `FAIL` line shows the server's message. See [Troubleshooting](#troubleshooting).

### Step 5: Check Claude's answers
This asks Claude the test questions in `claude-rhino-kit/evals/behavior_tests.json`, for every skill, and
checks the answers.

**What is tested is always what you'd install.**
- **Newest builds only:** the test uses the newest build of every skill in `dist/`, never the older builds in
  `dist/previous/`.
- **Stops if a build is out of date:** if you edited a skill after building it, the test stops and asks you to
  raise `version:` and redo step 3.
- **Skill only:** answers must come from the skill alone, not from the Rhino MCP connectors or anything else.

Use **one** of these two options.

**Option A: automatic.** Needs Claude Code installed and signed in. Works from any terminal or IDE.
```
bash claude-rhino-kit/behavior-test.sh
```
What you'll see:
1. **The builds being tested,** with name, version, file and a short fingerprint (checksum), e.g.
   `rhino-sdk  v1.0.2  dist/claude-rhino-sdk-v1.0.2.skill  (sha256 f519e5eb4614)`.
2. **Confirmation that Claude only had the skills:** the questions run in an empty temporary folder with only
   those builds, with no MCP connectors, none of your personal plugins or skills, and no ability to run
   commands. The test reads Claude's own startup report and prints
   `Verified from Claude's startup report: MCP servers: none; Rhino skills available: ...`. If anything else
   was available, it stops rather than give results you can't trust.
3. **One line per question,** showing the result and which skill Claude loaded, e.g.
   `PASS  filter-range   [skill loaded: rhino-sdk v1.0.2]`.

Each answer is graded four ways, and fails if any of them fails:

| Check | What it looks at |
|---|---|
| **Text** | Required words or code are present (e.g. `FilterType.BETWEEN`), and known mistakes are absent. |
| **Skill** | Claude loaded the skill the question is meant for, and not a skill it shouldn't use. |
| **Code** | Every Python example in the answer that uses the Rhino SDK is run through the same checks as step 2. That catches wrong imports, options that don't exist and wrong parameters in what Claude actually wrote. |
| **Rubric** | For questions with a rubric, a separate Claude (with no skills or connectors) checks plain-language criteria, such as "asks what 'recently' means before giving a number". |

Questions marked `needs_mcp` need live Rhino data (like cohort counts), so they're skipped here. Test those with
option B, or add `--include-mcp-tests`.

✅ **Success:** `N of N passed`. Every answer and a summary `REPORT.md` are saved in
`claude-rhino-kit/evals/results/<date_time>/`, labelled with the builds used and the skill Claude loaded.

**Option B: by hand in claude.ai.** This tests exactly what your users get. Do it before installing for your
organization.
1. Run `bash claude-rhino-kit/behavior-test.sh --print-prompts`. It lists which `dist/` files to test, then
   the questions.
2. Install those files in your own Claude account ([install option A](#a-your-own-claude-account)). Remove or
   turn off any older version of the same skill.
3. For each question:
   1. Start a **new** chat.
   2. **Turn off the Rhino MCP connectors** for it (in the chat's tools or connectors menu), unless the
      question is marked `needs_mcp`.
   3. Paste the question and check that Claude shows it used the expected skill.
   4. Copy Claude's whole answer into a new file named after the question, in `claude-rhino-kit/evals/manual/`,
      for example `claude-rhino-kit/evals/manual/filter-row.md`.
4. Grade them all: `bash claude-rhino-kit/behavior-test.sh --grade evals/manual`. The grader runs the text,
   code and rubric checks; checking which skill answered was your job in step 3.

**Reading the results:**
- **Notes:** questions with notes (shown in the report) need a quick human read. For example, Claude should
  ask a clarifying question rather than give a number.
- **Failures that look wrong:** a question can fail because Claude worded something differently while the
  answer is still right. Open the answer, judge it, and relax the question in `behavior_tests.json` if it's
  too strict.

---

## Sharing as a Claude Code plugin (not set up yet)

For Claude Code users, unzipping `.skill` files ([install option C](#c-claude-code-in-an-ide-or-a-terminal)) works,
but updates are manual. Claude Code also supports **plugins**: a plugin bundles one or more skills, and a
**plugin marketplace** is a GitHub repository that lists plugins. Users add the marketplace once and then install
and update with one command. This isn't set up yet. Here is how a maintainer would do it.

**What users would type** (in Claude Code), once it's set up:
```
/plugin marketplace add RhinoHealth/user-resources
/plugin install rhino-fcp-skills@rhino-fcp
```
To update later: `/plugin marketplace update rhino-fcp`, then update the plugin from the **Installed** tab of
`/plugin` (or run `claude plugin update rhino-fcp-skills@rhino-fcp`), then `/reload-plugins`.

**What a maintainer would add to the repository:**

1. **A plugin folder** that holds the skills, e.g. `agents/claude/plugin/`:
   ```
   agents/claude/plugin/
   ├── .claude-plugin/
   │   └── plugin.json          ← {"name": "rhino-fcp-skills", "version": "1.0.0", "description": "...",
   │                               "author": {"name": "Rhino Federated Computing"}}
   └── skills/
       ├── rhino-sdk/            ← an exact copy of claude-rhino-sdk/ (SKILL.md, references/, scripts/)
       └── rhino-cohort-builder/ ← an exact copy of claude-rhino-cohort-builder/
   ```
   - The skill folders must sit in `skills/`, beside `.claude-plugin/`, not inside it.
   - Only `name` is required in `plugin.json`. Raise `version` whenever any skill changes, so users get the
     update.
2. **A marketplace file at the root of the repository:** `.claude-plugin/marketplace.json`.
   ```json
   {
     "name": "rhino-fcp",
     "owner": {"name": "Rhino Federated Computing"},
     "plugins": [
       {"name": "rhino-fcp-skills", "source": "./agents/claude/plugin",
        "description": "Claude skills for the Rhino Federated Computing Platform"}
     ]
   }
   ```
   - The plugin `name` here must match `plugin.json`.
   - `source` is relative to the repository root.
3. **Validate it:** `claude plugin validate .` from the repository root. Then try the two user commands above
   on your own machine.
4. **Keep it in sync.** The plugin's `skills/` folder must always match the newest builds. The easiest way is to
   have `build.sh` refresh `plugin/skills/` from the skill folders and bump `plugin.json`'s version, so it can
   never drift. That needs a small change to `build_skills.py`.
5. **Add the user steps** to [Install the skills](#install-the-skills) as option C's simpler alternative.

Things to know before choosing this:
- **Different skill names:** plugin skills are named with the plugin in front, e.g. `rhino-fcp-skills:rhino-sdk`.
  The behavior tests, which look for `rhino-sdk`, would need to accept that form if you test the plugin itself.
- **Claude Code only:** plugins don't replace `.skill` files for claude.ai or the desktop app.
- **Updates aren't automatic:** auto-update is off by default for marketplaces other than Anthropic's own, so
  users either update by hand or turn auto-update on in the **Marketplaces** tab of `/plugin`.
- **Confirm before building:** check the current details in the Claude Code docs, under "Plugins" and "Plugin
  marketplaces".

---

## Adding a new skill

The tools find skills automatically: **any folder here that contains a `SKILL.md` is a skill.** Nothing needs
to be registered.

1. **Create the folder,** e.g. `claude-rhino-<topic>/`, with a `SKILL.md` that starts like this:
   ```
   ---
   name: rhino-<topic>
   description: "What it does and when Claude should use it (max 1024 characters)."
   metadata:
     author: <your team or organization>
     version: "1.0.0"
   ---
   ```
   - `name:` is how Claude identifies the skill. Use lowercase letters, numbers and hyphens, and never change
     it later.
   - Put longer material in a `references/` folder, and link to it from `SKILL.md`.
2. **If it teaches Rhino SDK code,** generate its SDK reference files once:
   `.venv/bin/python claude-rhino-kit/generate_references.py --skill-dir claude-rhino-<topic>`
   (on Windows with Git Bash: `.venv/Scripts/python.exe` instead of `.venv/bin/python`). From then on,
   `update-sdk.sh` keeps them current.
3. **Add test questions** in `claude-rhino-kit/evals/behavior_tests.json`, with `"skill"` set to the new skill's
   `name:`.
   - Add a few typical questions, plus one that should go to a *different* skill (use `expect_skill`).
   - Every field is explained at the top of `claude-rhino-kit/run_behavior_tests.py`.
   - Until the skill has questions, step 5 shows a warning.
   - Where exact wording isn't the point, add a `rubric`: plain-language criteria that a separate Claude
     checks.
4. **Document it for users:**
   - add a row to the "Skills in this folder today" table in [Resources](#resources);
   - add a row to "What each skill needs" and a "what to ask" section in [Using the skills](#using-the-skills);
   - add a `## <skill name>` section with a `### 1.0.0 (<date>)` entry to [`CHANGELOG.md`](./CHANGELOG.md).
5. **Run steps 2, 3 and 5** (and step 4 if it teaches SDK code), then [install](#install-the-skills).

Or ask Claude: *"Add a new skill in a folder called claude-rhino-<topic> that does …, following CLAUDE.md and
'Adding a new skill' in README.md."*

---

## When Rhino releases a new SDK version
```
bash claude-rhino-kit/update-sdk.sh
```
This does three things:
1. updates the SDK in `.venv/`;
2. refreshes the SDK reference files of every skill that has them;
3. runs the check on every skill.

- **If the check fails:** the new SDK changed something a skill teaches. Fix it, then continue from step 3.
- **Either way:** raise the `version:` of every skill whose files changed.

---

## Ask Claude to do any step

Use Claude Code in the IDE of your choice (e.g., VS Code or PyCharm), or run `claude` in a terminal opened in
this folder. Paste one of these:

| You want to… | Say |
|---|---|
| Run the whole checklist | *"Follow README.md steps 2 and 3 and tell me the results."* |
| Fix failures | *"Run claude-rhino-kit/check.sh and fix what fails. Explain each change."* |
| Add something to a skill | *"Add <topic> to the claude-rhino-sdk skill's references, then run check.sh."* |
| Add a new skill | *"Follow 'Adding a new skill' in README.md for a skill that …"* |
| Update for a new SDK | *"Follow 'When Rhino releases a new SDK version' in README.md."* |
| Understand a failing test | *"Explain why behavior test <id> failed, using the latest report."* |

Claude asks before running commands; approve the ones from this guide. It also follows the rules in
`CLAUDE.md`. **Never share your Rhino password with Claude.** Type it only into the terminal, when the
smoke test asks.

---

## Things to know

- **Every version gets a changelog entry.** [`CHANGELOG.md`](./CHANGELOG.md) is how users and organization
  Owners learn what changed. `build.sh` warns when the current version has no entry.
- **Skill names never change.** Each skill's name is the `name:` line in its `SKILL.md`, not the folder or
  file name. It must stay the same between versions, or installing a new version creates a second skill
  instead of replacing the old one.
- **Some files are generated.** `references/sdk_reference.md` and `references/metrics_reference.md` (in SDK
  skills) are rewritten by `update-sdk.sh`. Don't edit them by hand; your changes would be overwritten.
- **Code that runs elsewhere.** Some Python examples are meant to run inside a container (they need pandas or
  `/input` files), so the check can't run them. Put `# validate: skip` on the first line of such an example.
- **Example code.** The files in `claude-rhino-sdk/references/examples/` are copied from the public
  [`examples/rhino-sdk/`](../../examples/rhino-sdk/README.md) folder of this repository. The check reads
  them but never runs them.

---

## Troubleshooting

| You see | What it means and what to do |
|---|---|
| `bash: ... No such file or directory` | The terminal isn't in this folder. Open the `claude` folder in your IDE (or `cd` into it), then open a new terminal. |
| `bash: command not found` (Windows) | You're in PowerShell or Command Prompt. Use WSL or Git Bash. |
| `The test tools aren't set up yet` | Run `bash claude-rhino-kit/setup.sh`. |
| `Python 3.10 or newer is needed` | Install Python from python.org, reopen your terminal or IDE, and run setup again. |
| `Install failed` during setup | Check your internet connection or VPN, then run setup again. |
| `NOT BUILT: <skill>` | That skill failed a check. Fix the `FAIL` lines listed under it, then build again. |
| Step 5: `has changes that aren't in dist/...` | You edited a skill after building it. Raise its `version:` and redo step 3. |
| Step 5: `has no behavior tests` | Add questions for that skill to `claude-rhino-kit/evals/behavior_tests.json`. |
| Step 5: `The claude command isn't installed` | Install Claude Code, or use option B. |
| Step 5: `the test environment isn't isolated` | Something besides the skill builds was available to Claude; the message says what. Contact whoever maintains these tools (or [support](#getting-help)). |
| Step 4: `login` fails | Wrong environment, password, or MFA code. The default is `PROD_AWS_URL`; if your organization uses Google Cloud, pick `PROD_GCP_URL` or `PROD_US2_GCP_URL`. |
| Step 4: no projects or datasets listed | Your account can't see any in the environment you picked. Check the environment, or ask your project admin for access. |
| Step 4: an `HTTP` error on Mean, group_by or BETWEEN | Read the message after the `HTTP` status code. Usually the numeric column isn't really a number (a code or ID stored as text); run again and pick a column marked `<- number`. |
| A new skill version doesn't show up in Claude | Remove or turn off the old version, then start a new chat (claude.ai) or restart Claude Code. |

## Getting help

- Rhino FCP documentation: [RhinoDocs](https://docs.rhinofcp.com/)
- Questions or problems: [support@rhinofcp.com](mailto:support@rhinofcp.com)
