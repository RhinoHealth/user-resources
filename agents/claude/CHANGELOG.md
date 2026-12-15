# Changelog

What changed in each version of each skill, newest first. The version matches the `version:` in the skill's
`SKILL.md` and the number in its `dist/` file name.

Use this to decide whether to update, and to tell your organization's Claude Owner what changed. Maintainers:
add an entry here every time you raise a skill's version. `build.sh` warns when the current version has no
entry.

**Skills:** [rhino-sdk](#rhino-sdk) · [rhino-cohort-builder](#rhino-cohort-builder)

---

## rhino-sdk

Folder `claude-rhino-sdk/`. Writing, explaining and debugging `rhino-health` Python SDK code.

### 1.0.2 (2026-12-15)
- **Environments:** examples now log in with `ApiEnvironment.PROD_AWS_URL` and always pass it explicitly.
- **Customer vs internal:** the skill lists the customer environments (`PROD_AWS_URL`, `PROD_GCP_URL`,
  `PROD_US2_GCP_URL`) and tells Claude not to suggest Rhino-internal environments (dev, QA, staging, demo,
  solutions, localhost) unless the user names one.
- **SDK reference:** the environment table in `references/sdk_reference.md` is now split into customer and
  Rhino-internal environments.

### 1.0.1 (2026-12-15)
- **Generic hand-offs:** the skill now refers to other skills by what they do (the cohort builder, the
  Generalized Compute and NVFlare skills) instead of exact skill names, since names can differ between accounts.

### 1.0.0 (2026-12-15)
- First release: SDK patterns, metrics reference, workflows, error guide, version checks and examples for
  `rhino-health` 2.3.0.

---

## rhino-cohort-builder

Folder `claude-rhino-cohort-builder/`. Building and analyzing cohorts with the Rhino MCP tools.

### 1.0.1 (2026-12-15)
- **Reference files added:** `references/` now holds the files `SKILL.md` links to: OMOP tables, phenotype
  guide, Rhino MCP capabilities, code-object patterns (with `pattern_d.py`) and statistical methods.
  Version 1.0.0 shipped without them.
- **Generic hand-offs:** the skill now refers to the SDK skill by what it does instead of by its exact name.

### 1.0.0 (2026-12-15)
- First release.
