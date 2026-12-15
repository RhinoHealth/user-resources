# claude-rhino-kit

Check, test and build tools for the Rhino Claude skills in the parent folder. **Start with
[`../README.md`](../README.md)**: it has the step-by-step guide and a map of every file.

Every tool works on **all** skills: any folder next to this one that contains a `SKILL.md`. Adding a skill
needs no changes here, apart from adding its questions to `evals/behavior_tests.json`.

## Resources

| Run (from the `claude/` folder, in the IDE of your choice or a terminal) | Calls | What it does |
|---|---|---|
| `bash claude-rhino-kit/setup.sh` | | One-time: creates `.venv/` with the latest `rhino-health` SDK |
| `bash claude-rhino-kit/check.sh` | `validate_skills.py` | Checks every skill folder: structure, linked files, every code example vs the SDK (no login) |
| `bash claude-rhino-kit/build.sh` | `build_skills.py` | Checks, then packages `dist/<folder>-v<version>.skill` (older builds move to `dist/previous/`), warns if `../CHANGELOG.md` has no entry for the version, and refreshes `.claude/skills/` for use in Claude Code |
| `bash claude-rhino-kit/smoke-test.sh` | `live_smoke_test.py` | Read-only run of the SDK patterns the skills teach against a real environment (default `PROD_AWS_URL`); you pick the project, dataset version and columns from lists |
| `bash claude-rhino-kit/behavior-test.sh` | `run_behavior_tests.py` | Asks Claude every question in `evals/behavior_tests.json` using the newest `dist/` builds, isolated from MCP connectors and personal setup, and grades the answers four ways: required text, the right skill loaded, the code in the answer run against the SDK, and optional rubric criteria graded by a separate Claude |
| `bash claude-rhino-kit/update-sdk.sh` | `generate_references.py` | After an SDK release: upgrades the SDK, regenerates the reference files of every skill that has them, re-checks |

Other files:
- `_common.sh` is shared by the `.sh` files to find `.venv/`; don't run it directly.
- `evals/behavior_tests.json` holds the test questions.
- `evals/results/` and `evals/manual/` hold answers and aren't committed.

**What each tool checks, where, and why** is explained in detail in the comment at the top of each `.py` file.
Add `--help` to any `.sh` command to see its options.

## What the behavior tests test

Always the skill files you would publish: the newest `dist/<folder>-v<version>.skill` of each skill. Builds in
`dist/previous/` are never used. The run stops if:
- a skill has edits that aren't built yet;
- a test names a skill that doesn't exist.

It warns about skills with no tests.

- **What's isolated:** Claude runs in an empty temporary folder holding only those builds. It has no MCP servers
  or connectors (such as the Rhino MCP), none of your personal plugins or skills, and can't run commands.
- **How that's checked:** the run confirms this from Claude's startup report and stops if anything else was
  available.
- **What's recorded:** every result line, saved answer and `REPORT.md` names the build tested (version, file,
  checksum) and the skill Claude actually loaded. A test fails if its skill wasn't loaded.

## Troubleshooting and help

See [Troubleshooting](../README.md#troubleshooting) and [Getting help](../README.md#getting-help) in the
main guide.
