# SDK versions: checking, updating, and what to do on a mismatch

The skill's references were generated from the version stamped in SKILL.md ("Checked against `rhino-health` X").
The PyPI package is `rhino-health` (import name `rhino_health`). Current releases require **Python 3.10+**.

## Check the installed version

```bash
pip show rhino-health                                         # "Version: ..."
python -c "import rhino_health; print(rhino_health.__version__)"
pip index versions rhino-health                               # every version on PyPI, latest first
python scripts/check_env.py                                   # all of the above, plus a verdict
```

In a notebook use `%pip show rhino-health`. The SDK also prints a notice at `rh.login()` when PyPI has a newer
release.

## Update

```bash
pip install --upgrade rhino-health          # terminal / virtualenv
%pip install --upgrade rhino-health         # Jupyter: then restart the kernel
pip install "rhino-health==2.3.0"           # pin an exact version (reproducible analyses)
```

- If pip says "Requirement already satisfied" but the version is still old, your Python is too old for the latest
  release. Upgrade Python (3.10+) or use a new virtualenv.
- Install into the same interpreter that runs your code (`python -m pip ...` avoids mismatches).
- Pin the version in `requirements.txt` for anything you will rerun or share.

## When the user's version differs from the skill's

| Situation | What to do |
|---|---|
| User's SDK is **older** | Recommend upgrading first. Names in the references may not exist in their version; if they can't upgrade, write code only with names you can confirm for their version. |
| User's SDK is **newer** | The code here still applies in general. New metrics or methods may exist that the references don't list; ask the user to run `help(...)` or check the docs before relying on anything not listed. |
| Version unknown | Ask, or have them run `scripts/check_env.py`. Default to the stamped version and say so. |
| A sandbox with Python is available | `pip install rhino-health==<their version>` there and introspect the exact signatures before answering. |

## Keeping the skill current (maintainers)
After each SDK release: `pip install --upgrade rhino-health`, run `generate_references.py` (rewrites
`sdk_reference.md` and `metrics_reference.md` and the version stamp), then run `validate_skills.py`, which fails
on any snippet the new release breaks.
