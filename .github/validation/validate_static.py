#!/usr/bin/env python3
"""Static validation for RhinoHealth/user-resources. No credentials needed.
Usage: python validate_static.py <repo_root> [subdir]  -> prints findings, writes findings.json"""
import ast, json, re, sys, pathlib, urllib.parse
root = pathlib.Path(sys.argv[1]).resolve(); scope = root / (sys.argv[2] if len(sys.argv) > 2 else ".")
F = []
def add(sev, cat, path, msg, line=None):
    F.append(dict(severity=sev, category=cat, file=str(path.relative_to(root)), line=line, message=msg))

DEPRECATED = [(r"dashboard\.rhinohealth\.com", "Old dashboard domain - confirm current FCP dashboard URL"),
              (r"docs\.rhinohealth\.com", "Deprecated docs URL -> https://docs.rhinofcp.com/"),
              (r"support@rhinohealth\.com", "Deprecated support email -> support@rhinofcp.com"),
              (r"\bRhino Health\b", "Deprecated brand name 'Rhino Health' -> 'Rhino Federated Computing Platform (FCP)'")]
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
EXERCISE = re.compile(r"put code here|TODO: implement", re.I)  # intentional fill-in-the-blank exercise files
LEAF = {"notebooks","src","scripts","config","custom","data","images","utils","solution","train","test","val","schemas","dicom_data","input"}
SKIP = {".git", ".venv", "__pycache__", ".ipynb_checkpoints"}
files = [p for p in scope.rglob("*") if p.is_file() and not SKIP & set(p.parts)]

def anchors(md):
    out = set()
    for h in re.findall(r"^#+\s+(.*)$", md.read_text(errors="ignore"), re.M):
        s = re.sub(r"[^\w\- ]", "", h.strip().lower()).replace(" ", "-"); out.add(s)
    return out

def check_text(p, text, cell=None):
    for i, ln in enumerate(text.splitlines(), 1):
        loc = f"cell {cell}, line {i}" if cell is not None else i
        for pat, msg in DEPRECATED:
            if re.search(pat, ln): add("warn", "branding", p, msg, loc)
        for m in LINK.finditer(ln):
            tgt = m.group(1)
            if tgt.startswith(("http://", "https://", "mailto:")):
                continue
            if re.fullmatch(r"[\w.+-]+@[\w-]+\.[\w.]+", tgt):
                add("error", "malformed-link", p, f"Email link missing 'mailto:' (renders as broken relative link): {tgt}", loc); continue
            if re.match(r"^[\w-]+(\.[\w-]+)+\.(com|org|io|net|ai)(/|$)", tgt):
                add("error", "malformed-link", p, f"URL missing 'https://' (renders as broken relative link): {tgt}", loc); continue  # external links: checked by lychee in CI
            path_part, _, frag = urllib.parse.unquote(tgt).partition("#")
            dest = (p.parent / path_part).resolve() if path_part else p
            if not dest.exists():
                add("error", "broken-link", p, f"Relative link target missing: {tgt}", loc)
            elif frag and dest.suffix.lower() == ".md" and frag.lower() not in anchors(dest):
                add("warn", "broken-anchor", p, f"Anchor '#{frag}' not found in {dest.name}", loc)

for p in files:
    rel = p.relative_to(root)
    if p.suffix == ".md":
        check_text(p, p.read_text(errors="ignore"))
    elif p.suffix == ".ipynb":
        try: nb = json.loads(p.read_text())
        except Exception as e: add("error", "notebook-json", p, f"Invalid notebook JSON: {e}"); continue
        for ci, c in enumerate(nb.get("cells", [])):
            src = "".join(c.get("source", []))
            if c["cell_type"] == "markdown": check_text(p, src, ci)
            elif c["cell_type"] == "code":
                if c.get("outputs"): add("warn", "notebook-outputs", p, "Committed outputs (nb-clean hook bypassed?)", f"cell {ci}")
                code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith(("!", "%")))
                try: ast.parse(code)
                except SyntaxError as e: add("error", "notebook-syntax", p, f"SyntaxError: {e.msg}", f"cell {ci}, line {e.lineno}")
                for pat, msg in DEPRECATED[:2]:
                    if re.search(pat, src): add("warn", "branding", p, msg, f"cell {ci}")
                if re.search(r"(password|api_key|token)\s*=\s*['\"][^'\"]{4,}['\"]", src, re.I):
                    add("error", "secret", p, "Possible hard-coded credential", f"cell {ci}")
    elif p.suffix == ".py" and not EXERCISE.search(p.read_text(errors="ignore")):
        try: ast.parse(p.read_text())
        except SyntaxError as e: add("error", "python-syntax", p, f"SyntaxError: {e.msg}", e.lineno)
    elif p.name == "requirements.txt":
        for i, ln in enumerate(p.read_text().splitlines(), 1):
            s = ln.split("#")[0].strip()
            if not s: continue
            if re.match(r"^sklearn\s*([=<>~!]|$)", s):
                if "==0.0" in s.replace(" ", ""): add("warn", "deps", p, "'sklearn' is deprecated (pinned 0.0 still installs); replace with scikit-learn", i)
                else: add("error", "deps", p, "Unpinned 'sklearn' fails to install (deprecated); use scikit-learn", i)
            m = re.match(r"^nvflare\s*[=~<>]=?\s*([\d.]+)", s)
            if m and tuple(map(int, m.group(1).split(".")[:2])) > (2, 6):
                add("error", "deps", p, f"nvflare {m.group(1)} exceeds FCP ceiling (2.6.x)", i)
            if not re.search(r"[=<>~]", s) and "/" not in s:
                add("info", "deps", p, f"Unpinned dependency: {s}", i)

# Structure: every folder with content should have a README.md (repo convention)
for d in {p.parent for p in files}:
    if not (d / "README.md").exists() and not LEAF & set(d.relative_to(root).parts) and "MedMNIST" not in d.parts:
        add("warn", "missing-readme", d, "Folder has no README.md")
# README must list files present in folder (Resources section)
for rd in [p for p in files if p.name == "README.md"]:
    txt = rd.read_text(errors="ignore")
    for child in rd.parent.iterdir():
        if child.name.startswith(".") or child.name == "README.md": continue
        if child.name not in txt and child.name.replace(" ", "%20") not in txt:
            add("info", "readme-resources", rd, f"README does not mention '{child.name}'")
    if "Getting Help" not in txt: add("info", "readme-structure", rd, "No 'Getting Help' section")

order = {"error": 0, "warn": 1, "info": 2}
F.sort(key=lambda f: (order[f["severity"]], f["category"], f["file"]))
json.dump(F, open("findings.json", "w"), indent=1)
from collections import Counter
print("Totals:", dict(Counter(f["severity"] for f in F)), "| by category:", dict(Counter(f["category"] for f in F)))
for f in F:
    if f["severity"] != "info": print(f"[{f['severity']}] {f['category']}: {f['file']}:{f['line'] or ''} — {f['message']}")
sys.exit(1 if any(f["severity"] == "error" for f in F) else 0)
