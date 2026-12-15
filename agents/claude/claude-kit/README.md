# Rhino skills maintenance kit

Tools for testing and maintaining the `rhino-sdk` and `rhino-cohort-builder` skills.
Keep this folder **outside** the skill folders (it isn't part of what you upload), ideally in a Git repo next to
them:

```
rhino-skills/
├── rhino-sdk/              ← the skill (upload this)
├── rhino-cohort-builder/   ← the skill (upload this)
└── kit/                    ← this folder (never uploaded)
```

Setup once: `python -m pip install --upgrade rhino-health` (Python 3.10+).

## 1. Check every code snippet (1 minute, no login)

```bash
python kit/validate_skills.py rhino-sdk rhino-cohort-builder
```

Runs every ```python block in the skills against the installed SDK, with a mock session whose methods are
auto-specced from the real SDK. It catches wrong imports, enum names that don't exist, metric configs that don't
construct, misspelled endpoint methods and wrong arguments. Example `.py` files are checked statically (parsed,
never run). Exit code 1 on any failure, so it can run in CI.
You can also point it at any file: `python kit/validate_skills.py some-draft.md`.

## 2. Check against a real environment (5 minutes, read-only)

```bash
python kit/live_smoke_test.py --username you@rhinofcp.com --env SOLUTIONS_GCP_URL \
    --project "Your Test Project" --numeric Height --category Gender
```

Logs in, looks up the project and runs per-site, pooled, grouped and filtered metrics using exactly the
patterns the skill teaches. It creates and deletes nothing. Add `--mfa` if your account uses MFA.

## 3. Check the skills' behavior (15 minutes)

`evals/behavior_tests.json` has 15 prompts with pass criteria. For each: open a new chat with the skill
enabled, paste the prompt, and check the `must_include` / `must_not_include` items and notes. To check code a
response produced, paste it into a `.md` file in a ```python block and run step 1 on that file.
If your account has the skill-creator skill, you can ask Claude to "run these evals against the rhino-sdk skill"
and give it the JSON file.

## 4. After every SDK release

```bash
python -m pip install --upgrade rhino-health
python kit/generate_references.py --skill-dir rhino-sdk   # rewrites sdk_reference.md, metrics_reference.md, version stamps
python kit/validate_skills.py rhino-sdk rhino-cohort-builder
```

Fix anything that fails, bump `metadata.version` in the SKILL.md you changed, and re-upload.
`patterns.md`, `errors.md`, `workflows.md` and `version.md` are hand-written and never overwritten.
