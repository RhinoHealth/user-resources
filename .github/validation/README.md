# user-resources validation

Automated checks for tutorials (DO-597). Scope starts at `tutorials/`; widen `SCOPE` in the workflow to onboard `examples/`.

## Layers
| Layer | What | Runs | Creds |
|---|---|---|---|
| 1. Static (`validate_static.py`) | Relative links/anchors, malformed links (missing `mailto:`/`https://`), deprecated branding/URLs, notebook JSON + Python syntax, committed outputs, hard-coded secrets, `requirements.txt` hygiene (deprecated `sklearn`, NVFlare > 2.6, unpinned), missing READMEs, README Resources/Getting Help coverage | Every PR + weekly | None |
| 2. SDK drift (`sdk_drift.py`) | Every `rhino_health` import and every `session.<endpoint>.<method>()` call (notebooks, scripts, **and READMEs/CLAUDE.md**) exists in the latest SDK | Every PR + weekly | None |
| 3. External links (lychee) | Dead external URLs | Every PR + weekly | None |
| 4. Deps resolve | Each `requirements.txt` resolves on Python 3.10 | Every PR + weekly | None |
| 5. Local execution (next) | `nvflare simulator`, `gc-docker-run.sh`, Docker builds | Weekly | None |
| 6. Live FCP execution (next) | Run notebooks via papermill against a dedicated test workgroup (dev env) | Weekly | Service account in GH secrets |
| 7. Claude review (next) | Weekly agent reads READMEs as a new user would; flags confusing/outdated steps, cross-checks RhinoDocs + SDK changelog, tests MCP-prompt tutorials | Weekly | Claude + Slack/Jira |

## Run locally
```bash
python .github/validation/validate_static.py . tutorials
pip install rhino-health && python .github/validation/sdk_drift.py . tutorials
```
python .github/validation/report.py      # -> report.html (open in browser) + slack_summary.txt (paste into Slack)
```
Exit code 1 = errors found. `findings.json` / `sdk_findings.json` hold full results (incl. info-level).
```bash
open report.html                          # macOS: view the clean list
pbcopy < slack_summary.txt                # macOS: copy Slack summary to clipboard

## Known allowlists
- Files containing `put code here` are fill-in exercises and skip Python syntax checks.
- Leaf folders (`notebooks/`, `src/`, `config/`, data folders, etc.) don't require their own README.
