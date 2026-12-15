#!/usr/bin/env python3
"""
Check every skill folder, then package each one as a .skill file ready to upload.

    python build_skills.py            # check, then build into ../dist/
    python build_skills.py --force    # build even if checks fail (not recommended)

For each folder next to this kit that contains a SKILL.md, this:
  1. runs validate_skills.py on it (a skill that fails is not built, unless --force; the others still are);
  2. writes dist/<skill-name>.skill, the file you upload to Claude;
  3. refreshes .claude/skills/<skill-name>/, the copy Claude in VS Code loads for behavior tests.
The skill name comes from the `name:` line at the top of SKILL.md.
"""
import argparse
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

KIT = Path(__file__).resolve().parent
ROOT = KIT.parent
DIST = ROOT / "dist"
LOCAL_SKILLS = ROOT / ".claude" / "skills"
SKIP = {"__pycache__", ".DS_Store"}


def skill_name(folder: Path) -> str:
    m = re.search(r"^name:\s*\"?([^\"\n]+)\"?", (folder / "SKILL.md").read_text(encoding="utf-8"), re.M)
    return m.group(1).strip() if m else folder.name


def files_in(folder: Path):
    for p in sorted(folder.rglob("*")):
        if p.is_file() and not (set(p.parts) & SKIP):
            yield p


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="build even if checks fail")
    args = ap.parse_args()

    skills = [d for d in sorted(ROOT.iterdir()) if d.is_dir() and (d / "SKILL.md").exists() and d.name != ".claude"]
    if not skills:
        sys.exit(f"No skill folders found in {ROOT}")

    print("Step 1 of 2: checking the skills\n")
    ready, blocked = [], []
    for folder in skills:
        check = subprocess.run([sys.executable, str(KIT / "validate_skills.py"), str(folder)],
                               capture_output=True, text=True)
        if check.returncode == 0 or args.force:
            ready.append(folder)
            print(f"  OK       {folder.name}")
        else:
            blocked.append(folder)
            print(f"  FAILED   {folder.name}")
            print("\n".join("           " + l for l in check.stdout.splitlines() if l.startswith(("FAIL", "      "))))

    print("\nStep 2 of 2: packaging\n")
    DIST.mkdir(exist_ok=True)
    for folder in ready:
        name = skill_name(folder)
        target = DIST / f"{name}.skill"
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            for f in files_in(folder):
                z.write(f, Path(name) / f.relative_to(folder))
        local = LOCAL_SKILLS / name
        if local.exists():
            shutil.rmtree(local)
        shutil.copytree(folder, local, ignore=shutil.ignore_patterns(*SKIP))
        print(f"  {folder.name}/  ->  dist/{target.name}   (skill name: {name})")

    if blocked:
        print(f"\nNOT BUILT: {', '.join(f.name for f in blocked)}. Fix the failures listed above, then run this again.")
        print("(Its old file in dist/, if any, was left unchanged; don't upload it as a new version.)")
        sys.exit(1)
    print(f"\nDone. Upload the files in {DIST} to Claude (see START-HERE.md, step 6).")


if __name__ == "__main__":
    main()
