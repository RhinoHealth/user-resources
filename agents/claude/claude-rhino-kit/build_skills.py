#!/usr/bin/env python3
"""
build_skills.py: check every skill, then package each one as the .skill file you upload.

Usually run through:  bash claude-rhino-kit/build.sh                     (claude/README.md step 3)
    python build_skills.py            check, then build into ../dist/
    python build_skills.py --force    build even if checks fail (not recommended)

WHICH SKILLS
  Every folder next to claude-rhino-kit/ that contains a SKILL.md. A new skill folder is built automatically.

WHAT HAPPENS, FOR EACH SKILL FOLDER
  1. Runs validate_skills.py on it. A skill that fails isn't built (unless --force); its last good build stays
     in dist/ untouched. The other skills are still built.
  2. Reads `version:` from SKILL.md's metadata and `name:` from its frontmatter.
  3. Moves that skill's older builds from dist/ to dist/previous/, keeping their version in the file name.
  4. Writes dist/<folder>-v<version>.skill, e.g. dist/claude-rhino-sdk-v1.0.2.skill. It is a zip file whose
     top folder is the skill's name: (e.g. rhino-sdk/SKILL.md, rhino-sdk/references/...), which is the
     layout Claude expects. __pycache__ and .DS_Store files are left out.
       * If a build of the same version already holds exactly the same files, it is kept as is.
       * If the same version exists with different files, it is replaced and the output reminds you to
         raise version:, so two different builds never share a version number.
  5. Refreshes .claude/skills/<name>/, a plain copy that lets Claude Code use the skills while you work in
     this folder. The behavior tests don't use this copy; they always use dist/.

The file name comes from the folder; the skill's identity in Claude comes from name:. Keep name: the same
between versions, or an upload creates a second skill instead of replacing the old one.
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
PREVIOUS = DIST / "previous"
LOCAL_SKILLS = ROOT / ".claude" / "skills"
SKIP = {"__pycache__", ".DS_Store"}
CHANGELOG = ROOT / "CHANGELOG.md"


def has_changelog_entry(name: str, version: str) -> bool:
    """True when CHANGELOG.md has a "### <version>" heading inside the "## <skill name>" section."""
    if not CHANGELOG.exists():
        return False
    section = re.search(rf"^## {re.escape(name)}\s*$(.*?)(?=^## |\Z)", CHANGELOG.read_text(encoding="utf-8"), re.M | re.S)
    return bool(section and re.search(rf"^### {re.escape(version)}\b", section.group(1), re.M))


def skill_name(folder: Path) -> str:
    m = re.search(r"^name:\s*\"?([^\"\n]+)\"?", (folder / "SKILL.md").read_text(encoding="utf-8"), re.M)
    return m.group(1).strip() if m else folder.name


def skill_version(folder: Path) -> str:
    m = re.search(r"^\s+version:\s*[\"']?([^\"'\n]+)[\"']?", (folder / "SKILL.md").read_text(encoding="utf-8"), re.M)
    return m.group(1).strip() if m else "unversioned"


def archive_previous(folder: Path, target: Path):
    """Move this skill's older builds in dist/ into dist/previous/. A build of the same version as `target`
    is left in place to be overwritten. Returns the archived file names."""
    moved = []
    for old in sorted(DIST.glob(f"{folder.name}*.skill")):
        if old.name != target.name and (old.stem == folder.name or old.stem.startswith(f"{folder.name}-v")):
            PREVIOUS.mkdir(parents=True, exist_ok=True)
            shutil.move(str(old), PREVIOUS / old.name)
            moved.append(old.name)
    return moved


def build_matches(target: Path, folder: Path) -> bool:
    """True when the .skill file already holds exactly the files in the skill folder."""
    with zipfile.ZipFile(target) as z:
        built = {n.split("/", 1)[1]: z.read(n) for n in z.namelist() if not n.endswith("/") and "/" in n}
    return built == {f.relative_to(folder).as_posix(): f.read_bytes() for f in files_in(folder)}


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
        version = skill_version(folder)
        target = DIST / f"{folder.name}-v{version}.skill"
        same_version = target.exists()
        unchanged = same_version and build_matches(target, folder)
        moved = archive_previous(folder, target)
        if not unchanged:
            with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
                for f in files_in(folder):
                    z.write(f, Path(name) / f.relative_to(folder))
        local = LOCAL_SKILLS / name
        if local.exists():
            shutil.rmtree(local)
        shutil.copytree(folder, local, ignore=shutil.ignore_patterns(*SKIP))
        print(f"  {folder.name}/  ->  dist/{target.name}   (skill name: {name})")
        for old in moved:
            print(f"      previous build moved to dist/previous/{old}")
        if not has_changelog_entry(name, version):
            print(f"      WARNING: CHANGELOG.md has no entry for {name} {version}. Add one under '## {name}' "
                  f"('### {version} (date)' plus what changed) so people know what's new.")
        if unchanged:
            print(f"      no changes since the last build; the existing v{version} file was kept as is")
        elif same_version:
            print(f"      replaced the existing v{version} build with your changes "
                  "(raise version: in SKILL.md to keep both)")

    if blocked:
        print(f"\nNOT BUILT: {', '.join(f.name for f in blocked)}. Fix the failures listed above, then run this again.")
        print("(Its old file in dist/, if any, was left unchanged; don't upload it as a new version.)")
        sys.exit(1)
    print(f"\nDone. Upload the files in {DIST} to Claude (see 'Install the skills' in claude/README.md).")


if __name__ == "__main__":
    main()
