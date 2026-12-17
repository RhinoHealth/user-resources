#!/usr/bin/env python3
"""Execute a tutorial notebook the way a user would, non-interactively.

Harness substitutions (reported as such, NOT as tutorial findings):
  * values on lines marked `# REPLACE` are set from --set var=value
  * getpass() is replaced by os.environ["RHINO_PASSWORD"] (notebooks can't prompt when run headless)
Everything else runs exactly as committed. Stops at the first failing cell, like a user would.

Usage:
  python .claude/skills/validate-tutorial/scripts/run_notebook.py <notebook.ipynb> --out-dir <run_dir> \
      --set my_username=devex+site1admin@rhinofcp.com --set site1_results_dataset=<uid> [--dry-run]
Writes <run_dir>/<name>.prepared.ipynb, <name>.executed.ipynb and <name>.cells.json (per-cell status).
"""
import argparse, copy, json, os, re, shutil, subprocess, sys, pathlib

ap = argparse.ArgumentParser()
ap.add_argument("notebook"); ap.add_argument("--out-dir", required=True)
ap.add_argument("--set", action="append", default=[]); ap.add_argument("--dry-run", action="store_true")
ap.add_argument("--timeout", type=int, default=1800, help="per-cell timeout seconds")
a = ap.parse_args()

src = pathlib.Path(a.notebook).resolve(); out = pathlib.Path(a.out_dir).resolve(); out.mkdir(parents=True, exist_ok=True)
values = dict(s.split("=", 1) for s in a.set)
nb = json.loads(src.read_text())
subs, unreplaced = [], []
for i, c in enumerate(nb["cells"]):
    if c["cell_type"] != "code": continue
    text = "".join(c["source"]); new = []
    for line in text.splitlines(keepends=True):
        if "# REPLACE" in line:
            m = re.match(r'^(\s*)([A-Za-z_]\w*)\s*=', line)
            if m and m.group(2) in values:
                line = f'{m.group(1)}{m.group(2)} = {json.dumps(values[m.group(2)])}  # REPLACE (set by validator)\n'
                subs.append({"cell": i, "var": m.group(2)})
            else:
                unreplaced.append({"cell": i, "line": line.strip()})
        if "getpass()" in line:
            line = line.replace("getpass()", 'os.environ["RHINO_PASSWORD"]')
            if "import os" not in text: line = "import os\n" + line
            subs.append({"cell": i, "var": "getpass() -> RHINO_PASSWORD env"})
        new.append(line)
    c["source"] = new
prepared = out / (src.stem + ".prepared.ipynb"); prepared.write_text(json.dumps(nb, indent=1))
report = {"notebook": str(src), "substitutions": subs, "unreplaced_REPLACE_lines": unreplaced}
if unreplaced:
    report["error"] = "Some '# REPLACE' values were not provided; pass --set var=value for each."
if a.dry_run or unreplaced:
    print(json.dumps(report, indent=1)); sys.exit(1 if unreplaced else 0)

executed = out / (src.stem + ".executed.ipynb")
# Run from the notebook's own folder so relative paths behave as they would for a user; copy back after.
workdir = out / "nb_workdir"; shutil.rmtree(workdir, ignore_errors=True); shutil.copytree(src.parent, workdir)
shutil.copy(prepared, workdir / src.name)
cmd = [sys.executable, "-m", "jupyter", "nbconvert", "--to", "notebook", "--execute", str(workdir / src.name),
       "--output", str(executed), f"--ExecutePreprocessor.timeout={a.timeout}"]
proc = subprocess.run(cmd, capture_output=True, text=True)
# Per-cell results (nbconvert keeps outputs up to the failing cell)
cells = []
target = executed if executed.exists() else None
if not target:  # nbconvert didn't write output on failure: re-run allowing errors to capture state
    subprocess.run(cmd + ["--allow-errors"], capture_output=True, text=True); target = executed
ex = json.loads(target.read_text())
first_fail = None
for i, c in enumerate(ex["cells"]):
    if c["cell_type"] != "code": continue
    errs = [o for o in c.get("outputs", []) if o.get("output_type") == "error"]
    ran = c.get("execution_count") is not None
    st = "error" if errs else ("ok" if ran else "not_run")
    if errs and first_fail is None: first_fail = i
    cells.append({"cell": i, "status": st, "source_head": "".join(c["source"])[:120],
                  "error": (errs[0]["ename"] + ": " + errs[0]["evalue"]) if errs else None})
report.update({"exit_code": proc.returncode, "first_failing_cell": first_fail, "cells": cells,
               "nbconvert_stderr_tail": proc.stderr[-2000:] if proc.returncode else ""})
(out / (src.stem + ".cells.json")).write_text(json.dumps(report, indent=1))
print(json.dumps({k: report[k] for k in ("exit_code", "first_failing_cell", "substitutions")}, indent=1))
for c in cells: print(f"cell {c['cell']:>3} {c['status']:8} {c['error'] or ''}")
sys.exit(proc.returncode)
