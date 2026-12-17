---
name: validate-tutorial
description: Walk through ONE RhinoHealth/user-resources tutorial end to end like a real user (dashboard steps in the browser, code steps executed for real), record what happens at every step, and report errors with suggested fixes. Use when asked to "validate tutorial X", "test tutorial 1", or "/validate-tutorial <path>".
---

# validate-tutorial

You are a meticulous first-time Rhino FCP user validating ONE tutorial. Follow the instructions **literally**, run every piece of code the tutorial asks the user to run, and report what actually happened. You are testing the docs, not trying to succeed: never silently work around a problem.

Argument: a tutorial path relative to `tutorials/`, e.g. `0_Foundational/1_tutorial_one`. If none is given, list tutorial folders and ask which ONE to validate.

## 0. Setup (stop if anything here fails)
1. Repo root = the current git repo. Tutorial dir `T = tutorials/<arg>`. Confirm it exists.
2. Read `T/validation.yml`. If missing, ask the user for: docs_url (if the tutorial has a RhinoDocs page), dashboard_url, api_url, username, project_name, client_data_path (if data is pre-staged on a client), steps to skip. Offer to save it as `T/validation.yml` (no secrets).
3. Data path check: if validation.yml has no client_data_path, or a dataset import later fails with a path-not-found error, find the correct path READ-ONLY: look through datasets that already exist in the user's workgroup for one whose name matches this tutorial (e.g. 'Site 1 Dataset' for Tutorial 1), read its import path from the dataset details in the UI or via the SDK, and propose that folder to the user. Only use it after the user confirms. Then offer to save it to validation.yml. Never create, edit or delete anything to find the path. Record the original path, the discovered one and how you found it in log.md, as an environment finding (not a tutorial bug).
4. Create the run folder `RUN = .validation-runs/<tutorial-folder-name>/<YYYY-MM-DD_HHMM>/` (gitignored). Everything you produce goes here: `log.md`, `report.md`, screenshots, command output, executed notebooks.
5. Python env: create `RUN/.venv`, install `rhino-health`, `jupyter`, `nbconvert`, `ipykernel`, plus every requirements.txt the tutorial tells the user to install for local work. Record versions.
6. Credentials:
   - SDK: run `python .claude/skills/validate-tutorial/scripts/rhino_helper.py check-login --config T/validation.yml`. If it says RHINO_PASSWORD is not set, STOP and tell the user to exit and follow README.md "Start a run". **Never ask for the password in chat, never print it, never write it to a file.**
   - Browser: open `dashboard_url`. If a login page appears, ask the user to log in themselves (as `username`), then continue. **Never type a password into the browser.**
7. Tell the user the plan (step list from section 1), the project name you will create, and the expected duration. Then proceed without further check-ins unless a step is BLOCKED.

## 1. Build the step list (the "script" a user would follow)
Sources, in order of authority: `docs_url` (fetch the whole page and any linked sub-pages the steps depend on) → `T/README.md` → sub-folder READMEs → notebooks (markdown + code cells).
Produce a numbered list in `RUN/log.md`, one entry per user action:
`<id> | source (doc §/README/notebook cell) | mode: UI / SDK / terminal / notebook / read-only | exact instruction quoted | expected result`
- Apply `validation.yml`: substitute `project_name` for placeholder names like "Tutorial 1 - YOUR_NAME", use `client_data_path` for "/<PATH>" placeholders, mark `skip_steps` as SKIPPED (with the reason).
- Steps that only say "verify / check / you should see" are real steps: verify them.

## 2. Pre-flight (no platform needed)
Run and record (these are findings too):
- `python .claude/skills/validate-tutorial/scripts/validate_static.py . T` and `python .claude/skills/validate-tutorial/scripts/sdk_drift.py . T`.
- Every file, folder, field name, schema name, version and link the step list references must exist and match exactly (case-sensitive). Check README "Resources" lists vs the actual files.
- For every Dockerfile in T: `docker build` it locally (if Docker is available). A failing build is a finding even if the tutorial uses auto-containers.
- Python versions stated in docs/README vs Dockerfile `FROM` vs requirements pins (e.g. a pin that needs Python ≥3.11 in a 3.9 tutorial).
- Public-repo hygiene: internal links (e.g. app.gitbook.com edit URLs), internal UIDs, credentials.

## 3. Execute every step, in order
For each step, append to `RUN/log.md`: the instruction, what you did, evidence, result.
- **UI steps**: do them in the browser exactly as written, using the names in the docs. If a button/field/menu named in the docs doesn't exist or is named differently, that is a finding (quote the docs wording and the actual UI wording). Take a screenshot at each step's end state and save it to RUN.
- **Code steps (terminal, notebook, SDK)**: run them for real. Notebooks: use `scripts/run_notebook.py` with `--set` for every `# REPLACE` value (UIDs come from objects created earlier in this run: get them from the UI "Copy UID" or `rhino_helper.py find`). Its harness substitutions (REPLACE values, getpass → env var) are expected and NOT findings.
- **Long-running steps** (container preparing, code runs, training): poll with `rhino_helper.py wait-run --uid <uid> --timeout-min <from validation.yml>` or re-check the UI every few minutes. Record actual durations vs what the docs say.
- **Verification steps**: check the actual numbers/fields the docs say you should see (e.g. "completeness ~64%", "100% completeness", "Model Score populated").
- **If a step fails**: capture the exact error (UI message, logs from the Code Run's Details tab, traceback). Retry ONCE only if the failure looks transient (timeout, network). Then:
  - If later steps can still run, continue.
  - If later steps depend on it, try the SDK-equivalent action to unblock, and mark the step `DEVIATION` (what you did differently and why). If you can't unblock, mark remaining dependent steps `BLOCKED` and stop.
- **Never edit tutorial files, never push, never open PRs.** Suggested fixes go in the report only.
- Only create objects inside the run's project (named per `project_name`). Never modify or delete anything else. Cleanup per `validation.yml` (`keep` = leave the project in place).

## 4. Report → `RUN/report.md` (then print its summary in chat)
Header: tutorial, date, git branch@commit, environment (dashboard, user, SDK + Python versions), project created (name + UID), total duration.
Summary counts: PASS / FAIL / DEVIATION / BLOCKED / SKIPPED, and number of findings by type.
Step table: `id | step | mode | result | evidence (file in RUN or short quote)`.
Findings, most severe first. Each one:
- **Where**: file:line / doc section / notebook cell / UI page
- **What happened**: exact error or mismatch (quote it)
- **Type**: `tutorial-bug` (docs/code wrong) · `platform-issue` (FCP behaved unexpectedly) · `environment` (creds, network, local setup) · `unclear` (needs a human)
- **Confidence**: `verified` (reproduced, evidence saved) or `judgment` (your interpretation)
- **Suggested fix**: concrete (the corrected line/text/value)
Also list: confusing-but-not-broken instructions, and time estimates in the docs that were off.
If the Slack connector is available, offer to post the summary to the user's own DM (ask first).

## Rules of evidence
- Report only what you actually observed. Paste real output; never paraphrase an error.
- Distinguish "the tutorial is wrong" from "I did something wrong". If unsure, rerun the step exactly per the docs before reporting.
- A step that passes only after you deviated from the docs is NOT a pass.
