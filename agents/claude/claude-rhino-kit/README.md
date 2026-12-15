# claude-rhino-kit

Test and build tools for the Rhino Claude skills. **Start with `../START-HERE.md`**: it has the step-by-step guide.

| Run (from the `claude/` folder) | What it does |
|---|---|
| `bash claude-rhino-kit/setup.sh` | One-time: creates `.venv` with the latest `rhino-health` |
| `bash claude-rhino-kit/check.sh` | Checks every skill folder (structure, linked files, every code snippet vs the SDK) |
| `bash claude-rhino-kit/build.sh` | Check, then package `dist/<name>.skill` and refresh `.claude/skills/` |
| `bash claude-rhino-kit/smoke-test.sh` | Read-only test of the skill's patterns against a real environment |
| `bash claude-rhino-kit/behavior-test.sh` | Runs the 15 prompts in `evals/behavior_tests.json` and grades the answers |
| `bash claude-rhino-kit/update-sdk.sh` | After an SDK release: upgrade, regenerate references, re-check |

The `.sh` files are thin wrappers around the Python scripts here (`validate_skills.py`, `build_skills.py`,
`live_smoke_test.py`, `run_behavior_tests.py`, `generate_references.py`). Each script explains its options
with `--help`.
