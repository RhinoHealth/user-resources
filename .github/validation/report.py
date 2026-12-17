#!/usr/bin/env python3
"""Combine findings.json + sdk_findings.json into report.html (open in browser) and slack_summary.txt (paste into Slack).
Usage: python report.py   (run from repo root after the two checkers)"""
import json, html, os, subprocess, datetime, collections
F = []
for f in ("findings.json", "sdk_findings.json"):
    if os.path.exists(f): F += json.load(open(f))
def git(*a):
    try: return subprocess.check_output(["git", *a], text=True).strip()
    except Exception: return "?"
branch, commit = git("rev-parse", "--abbrev-ref", "HEAD"), git("rev-parse", "--short", "HEAD")
today = datetime.date.today().isoformat()
sev = collections.Counter(f["severity"] for f in F)
errs = [f for f in F if f["severity"] == "error"]
by_cat = collections.defaultdict(list)
for f in errs: by_cat[f["category"]].append(f)
LABEL = {"sdk-drift": "SDK methods that don't exist", "malformed-link": "Malformed links", "broken-link": "Broken links",
         "deps": "Requirements that won't install", "notebook-syntax": "Notebook syntax errors", "python-syntax": "Python syntax errors",
         "secret": "Possible secrets", "notebook-json": "Invalid notebooks"}
short = lambda p: p.replace("tutorials/1_Advanced/", "").replace("tutorials/0_Foundational/", "")
# Slack summary
lines = [f"*user-resources validation — tutorials* ({today}, `{branch}` @ `{commit}`)",
         f"Errors: *{sev['error']}* | Warnings: {sev['warn']} | Info: {sev['info']}", ""]
for cat, items in sorted(by_cat.items(), key=lambda kv: -len(kv[1])):
    lines.append(f"*{LABEL.get(cat, cat)}* ({len(items)})")
    for f in items:
        loc = f":{f['line']}" if f.get("line") else ""
        lines.append(f"• `{short(f['file'])}{loc}` — {f['message']}")
    lines.append("")
wc = collections.Counter(f["category"] for f in F if f["severity"] == "warn")
lines.append("Warnings: " + ", ".join(f"{k} {v}" for k, v in wc.most_common()))
open("slack_summary.txt", "w").write("\n".join(lines))
# HTML report
color = {"error": "#c0392b", "warn": "#b9770e", "info": "#566573"}
rows = "".join(f"<tr class='{f['severity']}'><td style='color:{color[f['severity']]};font-weight:600'>{f['severity']}</td><td>{html.escape(f['category'])}</td>"
               f"<td><code>{html.escape(f['file'])}</code></td><td>{html.escape(str(f.get('line') or ''))}</td><td>{html.escape(f['message'])}</td></tr>"
               for f in sorted(F, key=lambda f: ({'error':0,'warn':1,'info':2}[f['severity']], f['category'], f['file'])))
open("report.html", "w").write(f"""<!DOCTYPE html><html><head><meta charset=utf-8><title>user-resources validation {today}</title>
<style>body{{font:14px -apple-system,Segoe UI,sans-serif;margin:24px;color:#222}}table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #eee;padding:6px 8px;text-align:left;vertical-align:top}}
th{{background:#f6f6f6;position:sticky;top:0}}code{{font-size:12px}}.pill{{display:inline-block;padding:4px 10px;border-radius:12px;margin-right:6px;color:#fff}}label{{margin-right:12px}}</style></head><body>
<h2>user-resources validation — tutorials</h2><p>{today} · branch <code>{branch}</code> @ <code>{commit}</code></p>
<p><span class=pill style='background:{color["error"]}'>{sev['error']} errors</span><span class=pill style='background:{color["warn"]}'>{sev['warn']} warnings</span><span class=pill style='background:{color["info"]}'>{sev['info']} info</span></p>
<p>Show: <label><input type=checkbox checked data-s=error> errors</label><label><input type=checkbox checked data-s=warn> warnings</label><label><input type=checkbox data-s=info> info</label></p>
<table><thead><tr><th>Severity</th><th>Category</th><th>File</th><th>Line</th><th>Problem</th></tr></thead><tbody>{rows}</tbody></table>
<script>const u=()=>document.querySelectorAll('input[data-s]').forEach(c=>document.querySelectorAll('tr.'+c.dataset.s).forEach(r=>r.style.display=c.checked?'':'none'));
document.querySelectorAll('input[data-s]').forEach(c=>c.onchange=u);u();</script></body></html>""")
print(f"Wrote report.html and slack_summary.txt — {sev['error']} errors, {sev['warn']} warnings, {sev['info']} info")
