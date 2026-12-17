#!/usr/bin/env python3
"""Small SDK helpers for /validate-tutorial. Never prints secrets.

Usage (from repo root):
  python .claude/skills/validate-tutorial/scripts/rhino_helper.py check-login --config <tutorial>/validation.yml
  python .claude/skills/validate-tutorial/scripts/rhino_helper.py find --config <cfg> --kind project|dataset|data_schema|code_object --name "<name>" [--project-uid <uid>]
  python .claude/skills/validate-tutorial/scripts/rhino_helper.py wait-run --config <cfg> --uid <code_run_uid> [--timeout-min 60]

The password comes ONLY from the RHINO_PASSWORD environment variable, which the person running
the skill sets themselves before starting Claude Code (see README.md). It is never read from files.
"""
import argparse, json, os, sys, time

def load_cfg(path):
    import re
    cfg = {}
    for line in open(path):
        m = re.match(r'^([A-Za-z_]+):\s*(.*?)\s*(#.*)?$', line)
        if m and m.group(2) and not m.group(2).startswith("-"):
            cfg[m.group(1)] = m.group(2).strip().strip('"')
    return cfg

def login(cfg):
    import rhino_health as rh
    pw = os.environ.get("RHINO_PASSWORD")
    if not pw:
        sys.exit("RHINO_PASSWORD is not set. Ask the user to exit Claude Code, run the README's password step, and restart. Do NOT ask them to paste the password into chat.")
    kw = {}
    if cfg.get("api_url") and cfg["api_url"] != "default":
        kw["rhino_api_url"] = cfg["api_url"]
    return rh.login(username=cfg["username"], password=pw, **kw)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check-login", "find", "wait-run"])
    ap.add_argument("--config", required=True)
    ap.add_argument("--kind"); ap.add_argument("--name"); ap.add_argument("--project-uid")
    ap.add_argument("--uid"); ap.add_argument("--timeout-min", type=float, default=60)
    a = ap.parse_args()
    cfg = load_cfg(a.config)
    s = login(cfg)
    if a.cmd == "check-login":
        u = s.current_user
        print(json.dumps({"ok": True, "user": getattr(u, "email", None) or getattr(u, "full_name", None),
                          "workgroup_uid": getattr(u, "primary_workgroup_uid", None)}))
    elif a.cmd == "find":
        out = []
        if a.kind == "project":
            out = [p for p in s.project.get_projects() if a.name.lower() in p.name.lower()]
        elif a.kind in ("dataset", "data_schema", "code_object"):
            proj = s.project.get_projects([a.project_uid])[0] if a.project_uid else None
            items = {"dataset": proj.datasets if proj else [], "data_schema": proj.data_schemas if proj else [],
                     "code_object": proj.code_objects if proj else []}[a.kind]
            out = [x for x in items if a.name.lower() in x.name.lower()]
        print(json.dumps([{"name": x.name, "uid": x.uid, "version": getattr(x, "version", None)} for x in out], indent=1))
    elif a.cmd == "wait-run":
        deadline = time.time() + a.timeout_min * 60
        while True:
            r = s.code_run.get_code_run(a.uid)
            st = getattr(r, "status", "?"); status = getattr(st, "value", str(st))
            print(f"[{time.strftime('%H:%M:%S')}] status={status}", flush=True)
            # Terminal states per rhino_health CodeRunStatus
            if status in ("Completed", "Failed", "Halted: Success", "Halted: Failure", "Timeout Exceeded"):
                print(json.dumps({"uid": a.uid, "status": status, "start_time": getattr(r, "start_time", None),
                                  "end_time": getattr(r, "end_time", None), "output_dataset_uids": getattr(r, "output_dataset_uids", None),
                                  "results_report": getattr(r, "results_report", None)}, default=str, indent=1))
                sys.exit(0 if status in ("Completed", "Halted: Success") else 1)
            if time.time() > deadline:
                sys.exit(f"TIMEOUT after {a.timeout_min} min, last status={status}")
            time.sleep(60)

if __name__ == "__main__":
    main()
