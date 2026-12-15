# CLAUDE.md: maintaining the Rhino Claude skills

Notes for Claude, and for anyone, changing files in this folder. The user-facing guide is `README.md` (in this folder);
keep it accurate when you change how anything works.

## How this folder works

- **A skill is any folder here that contains a `SKILL.md`.** Every tool in `claude-rhino-kit/` discovers skills
  by that rule. Never hard-code a skill's folder or name in a tool: loop over the skill folders instead.
  (`live_smoke_test.py` is the one exception: it tests SDK patterns directly, not skill files.)
- **Folder name vs skill name.** The folder (e.g. `claude-rhino-sdk/`) names the build file. The `name:` in
  `SKILL.md` (e.g. `rhino-sdk`) is the skill's identity in Claude. Never change an existing `name:`: an upload
  would then create a second skill instead of replacing the old one.
- **Version.** `metadata.version` in `SKILL.md` is in every build's file name
  (`dist/<folder>-v<version>.skill`). Raise it on every change that will be published: patch for fixes,
  minor for new content.
- **Generated files.** Don't hand-edit `references/sdk_reference.md` or `references/metrics_reference.md`.
  Change `claude-rhino-kit/generate_references.py` and run `bash claude-rhino-kit/update-sdk.sh`.
- **Don't edit `dist/`, `.venv/` or `.claude/`.** The tools rebuild them. `dist/previous/` keeps old builds and
  is never used for testing.

## After changing a skill (do all of these)

1. Raise `version:` in that skill's `SKILL.md`, and add a `### <version> (<YYYY-MM-DD>)` entry with plain-language
   bullets under the skill's `## <name>` section in `CHANGELOG.md`. `build.sh` warns if it's missing.
2. `bash claude-rhino-kit/check.sh` must end with `RESULT: ALL CHECKS PASSED`.
   - A ```` ```python ```` block in a skill is executed against mocks of the SDK. If it can't run outside a
     container (pandas, `/input` paths), make `# validate: skip` its first line. Never skip a block just to
     hide a real SDK error.
3. `bash claude-rhino-kit/build.sh`.
4. If the skill's behavior changed, add or update its tests in `claude-rhino-kit/evals/behavior_tests.json`.
   The field reference is the docstring of `claude-rhino-kit/run_behavior_tests.py`.
   - Prefer a `rubric` (plain-language criteria graded by a separate Claude) over long exact-text lists.
   - Exact text is for things that must appear verbatim, e.g. `FilterType.BETWEEN`. Don't require one exact
     expression when several correct answers exist.
   - Python in answers is also run through `validate_skills.py` automatically.
5. If what the skill does or needs changed, update "Using the skills" in `README.md` (requirements, example
   questions, what to expect).
6. `bash claude-rhino-kit/behavior-test.sh` (it uses the `claude` CLI; ask the user before running it, since it
   takes about a minute per test). Use `--only <id>` to rerun one test.
7. If code examples changed in an SDK skill, ask the user to run `bash claude-rhino-kit/smoke-test.sh`. It needs
   their Rhino login; never ask for or handle their password.

## Adding a skill

Follow "Adding a new skill" in `README.md` (in this folder): folder with `SKILL.md` (name, description, metadata.version),
optional generated SDK references, behavior tests in `behavior_tests.json`, a row in README's "Skills in
this folder today" table, its entry in README's "Using the skills" (what it needs, example questions), a
`## <name>` section in `CHANGELOG.md`, then check → build → behavior tests.

## Changing the tools in `claude-rhino-kit/`

- Each `.py` file starts with a docstring explaining what it checks, where and why. Update it with the code.
- `.sh` files are thin wrappers. They source `_common.sh`, which `cd`s to `claude/` and finds `.venv`'s Python.
- Behavior tests must stay isolated:
  - they test only the newest `dist/` builds, unpacked in an empty temporary folder;
  - they run with no MCP servers (`--strict-mcp-config`) and project settings only (`--setting-sources
    project`);
  - they read Claude's startup report to verify this, and fail a test if its skill wasn't loaded.

  Don't weaken any of these.
- Customer environments are `PROD_AWS_URL` (default), `PROD_GCP_URL` and `PROD_US2_GCP_URL`. Everything else in
  `ApiEnvironment` is Rhino-internal. That list lives in `CUSTOMER_ENVS` in both `live_smoke_test.py` and
  `generate_references.py`; keep the two in sync.
- After changing a tool, run it (or test it against mocks) before saying it works.

## Facts not to invent

- **Rhino MCP connector URL:** don't write one into the docs. Users get it from Rhino (support@rhinofcp.com).
- **Claude menu paths:** paths in claude.ai and the desktop app (Customize → Skills, Customize → Connectors,
  Organization settings) change over time. Verify them against Anthropic's help center before changing the
  README.

## Writing style for anything in this folder

- **Audience:** customers and people who don't code. Use plain words and full sentences, and say what success
  looks like.
- **Tools:** write "the IDE of your choice (e.g., VS Code)", not just VS Code. Keep instructions working in a
  plain terminal too, and on Windows via WSL or Git Bash.
- **Public repository:** this folder is published in Rhino's public `user-resources` repository. No
  credentials, customer names, customer data or internal-only details.
- **Terminology:** "Rhino Federated Computing Platform (FCP)", not "Rhino Health". Docs link:
  https://docs.rhinofcp.com/. Support: support@rhinofcp.com.
- **Rhino-only steps:** publishing to `user-resources` is for Rhino staff only. Everything else must work for a
  customer using their own Claude account or organization.
