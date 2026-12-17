#!/usr/bin/env python3
"""Check that rhino_health imports / class names used in notebooks & scripts exist in the installed SDK.
Usage: python sdk_drift.py <repo_root> [subdir]"""
import ast, json, sys, pathlib, importlib, warnings
warnings.filterwarnings("ignore", category=SyntaxWarning)
SKIP = {".git", ".venv", "venv", "site-packages", "__pycache__", ".ipynb_checkpoints", "node_modules"}
def walk(pattern): return [p for p in scope.rglob(pattern) if not SKIP & set(p.relative_to(root).parts) and not any(x.startswith(".venv") for x in p.relative_to(root).parts)]
root = pathlib.Path(sys.argv[1]).resolve(); scope = root / (sys.argv[2] if len(sys.argv) > 2 else ".")
import rhino_health; ver = getattr(rhino_health, "__version__", "?")
issues = []
def sources(p):
    if p.suffix == ".py": yield 0, p.read_text(errors="ignore")
    else:
        for i, c in enumerate(json.loads(p.read_text()).get("cells", [])):
            if c["cell_type"] == "code":
                yield i, "\n".join(l for l in "".join(c["source"]).splitlines() if not l.lstrip().startswith(("!", "%")))
for p in [*walk("*.ipynb"), *walk("*.py")]:
    for cell, src in sources(p):
        try: tree = ast.parse(src)
        except SyntaxError: continue
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom) and n.module and n.module.startswith("rhino_health"):
                try: mod = importlib.import_module(n.module)
                except Exception as e: issues.append((p, cell, f"module '{n.module}' not importable: {e}")); continue
                for a in n.names:
                    if a.name != "*" and not hasattr(mod, a.name):
                        try: importlib.import_module(f"{n.module}.{a.name}")
                        except Exception: issues.append((p, cell, f"'{a.name}' not found in {n.module}"))
            elif isinstance(n, ast.Import):
                for a in n.names:
                    if a.name.startswith("rhino_health"):
                        try: importlib.import_module(a.name)
                        except Exception as e: issues.append((p, cell, f"module '{a.name}' not importable: {e}"))
print(f"rhino_health {ver}: {len(issues)} issue(s)")
for p, c, m in issues: print(f"[error] sdk-drift: {p.relative_to(root)} (cell {c}) — {m}")
# (exit deferred so the endpoint check below always runs)

# ---- Part 2: session.<endpoint>.<method>() calls must exist on the SDK endpoint classes ----
import re, rhino_health.lib.rhino_client as rc
EP = {re.sub(r"(?<!^)(?=[A-Z])", "_", n[:-9]).lower().replace("s_q_l", "sql").replace("v_m_", "vm_"): getattr(rc, n)
      for n in dir(rc) if n.endswith("Endpoints") and n != "Endpoints"}
CALL = re.compile(r"\bsession\.([a-z_]+)\.([a-z_]+)\s*\(")
bad = []
for p in [*walk("*.ipynb"), *walk("*.py"), *walk("*.md")]:
    for cell, src in (sources(p) if p.suffix != ".md" else [(0, p.read_text(errors="ignore"))]):
        for m in CALL.finditer(src):
            ep, meth = m.groups()
            if ep not in EP: bad.append((p, cell, f"session.{ep} is not an SDK endpoint (known: {', '.join(sorted(EP))})"))
            elif not hasattr(EP[ep], meth): bad.append((p, cell, f"{EP[ep].__name__}.{meth}() does not exist in rhino_health {ver}"))
bad = sorted(set(bad), key=str)
print(f"endpoint-method check: {len(bad)} issue(s)")
for p, c, m in sorted(set(bad), key=str): print(f"[error] sdk-drift: {p.relative_to(root)} ({'cell ' + str(c) if p.suffix=='.ipynb' else 'md'}) — {m}")
out = [dict(severity="error", category="sdk-drift", file=str(p.relative_to(root)), line=(f"cell {c}" if p.suffix == ".ipynb" else None), message=m) for p, c, m in [*issues, *sorted(set(bad), key=str)]]
json.dump(out, open("sdk_findings.json", "w"), indent=1)
sys.exit(1 if (issues or bad) else 0)
