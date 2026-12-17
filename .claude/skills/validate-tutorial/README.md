# /validate-tutorial

A Claude Code skill that walks through ONE tutorial in this repo like a real user — dashboard steps in the browser, code steps executed for real — and writes a step-by-step report with errors and suggested fixes. Part of DO-597.

## One-time setup
1. Install Claude Code: `curl -fsSL https://claude.ai/install.sh | bash` (check with `claude --version`).
2. Install the [Claude in Chrome extension](https://chromewebstore.google.com/detail/claude/fcoeoabgfenejglbffodgkkbkcdhcgfn) in Chrome and sign in with the same Claude account/org as Claude Code.
3. Docker Desktop running (used to test-build the tutorial's containers).
4. Get the devex password from 1Password (`devex+site1admin@rhinofcp.com`).

## Start a run
From the repo root, in Terminal:
```bash
read -s "RHINO_PASSWORD?Devex password: "; export RHINO_PASSWORD   # zsh (macOS). Typing is hidden; nothing is saved to disk.
claude --chrome
```
Then in Claude Code:
```
/validate-tutorial 0_Foundational/1_tutorial_one
```
- When Chrome shows the FCP login page, log in yourself. Claude never types passwords.
- Approve browser/command permission prompts as they come up (or allow them for the session).
- A full Tutorial 1 run takes ~45-60 min (container preparation + training).
- Results: `.validation-runs/<tutorial>/<timestamp>/report.md` (plus `log.md`, screenshots, executed notebooks). This folder is gitignored.
- When done, close the terminal (or `unset RHINO_PASSWORD`) to clear the password from memory.

## Adding a tutorial
Create `tutorials/<path>/validation.yml` (copy `tutorials/0_Foundational/1_tutorial_one/validation.yml`). No secrets in it. If it's missing, the skill asks for the values and offers to create it.

## Files
- `SKILL.md` — the instructions Claude follows
- `scripts/rhino_helper.py` — SDK login check, find objects by name, wait for a code run
- `scripts/run_notebook.py` — runs a notebook headless; fills `# REPLACE` values and swaps `getpass()` for the env var
- `scripts/validate_static.py` — static checks (no platform needed): relative links/anchors, malformed links, deprecated branding/URLs, notebook JSON + Python syntax, committed outputs, hard-coded secrets, `requirements.txt` hygiene, missing READMEs. Writes `findings.json`
- `scripts/sdk_drift.py` — checks that every `rhino_health` import and `session.<endpoint>.<method>()` call (notebooks, scripts, READMEs) exists in the installed SDK. Writes `sdk_findings.json`
- `scripts/report.py` — combines `findings.json` + `sdk_findings.json` into `report.html` and `slack_summary.txt`

## Running the static checks on their own
No login needed. From the repo root:
```bash
python .claude/skills/validate-tutorial/scripts/validate_static.py . tutorials/0_Foundational/1_tutorial_one
pip install rhino-health && python .claude/skills/validate-tutorial/scripts/sdk_drift.py . tutorials/0_Foundational/1_tutorial_one
python .claude/skills/validate-tutorial/scripts/report.py   # -> report.html + slack_summary.txt
```
Exit code 1 = errors found. Output files are gitignored. Known allowlists: files containing `put code here` skip Python syntax checks; leaf folders (`notebooks/`, `src/`, `config/`, data folders, etc.) don't need their own README.
