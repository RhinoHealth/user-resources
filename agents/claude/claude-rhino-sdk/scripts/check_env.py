#!/usr/bin/env python3
"""
Check your rhino-health SDK setup.

    python check_env.py

Prints the installed SDK version, your Python version, the latest release on PyPI,
and exactly what to run if you need to update. Makes no calls to any Rhino environment.
"""
import json
import subprocess
import sys
import urllib.request

SKILL_CHECKED_VERSION = "2.3.0"  # kept in sync by generate_references.py
MIN_PYTHON = (3, 10)


def parse(v):
    return tuple(int(p) for p in v.split(".") if p.isdigit())


def latest_on_pypi():
    try:
        with urllib.request.urlopen("https://pypi.org/pypi/rhino-health/json", timeout=10) as r:
            info = json.load(r)["info"]
            return info["version"], info.get("requires_python")
    except Exception as e:  # offline, proxy, firewall
        return None, f"could not reach PyPI ({e.__class__.__name__})"


def main():
    py = sys.version_info
    print(f"Python:            {py.major}.{py.minor}.{py.micro}  ({sys.executable})")
    try:
        import rhino_health

        installed = rhino_health.__version__
        print(f"rhino-health:      {installed}")
    except ImportError:
        installed = None
        print("rhino-health:      NOT INSTALLED in this Python")

    latest, note = latest_on_pypi()
    print(f"Latest on PyPI:    {latest or note}")
    print(f"Skill checked at:  {SKILL_CHECKED_VERSION}")
    print()

    pip = f"{sys.executable} -m pip"
    if (py.major, py.minor) < MIN_PYTHON:
        print(f"ACTION: Python {py.major}.{py.minor} is too old for current releases. Install Python "
              f"{MIN_PYTHON[0]}.{MIN_PYTHON[1]}+ and reinstall the SDK there.")
    elif installed is None:
        print(f"ACTION: install the SDK:  {pip} install rhino-health")
    elif latest and parse(installed) < parse(latest):
        print(f"ACTION: update available:  {pip} install --upgrade rhino-health")
        print("        (in Jupyter: %pip install --upgrade rhino-health, then restart the kernel)")
    else:
        print("OK: you are on the latest release.")

    if installed and parse(installed) != parse(SKILL_CHECKED_VERSION):
        older = parse(installed) < parse(SKILL_CHECKED_VERSION)
        print(f"NOTE: the skill was checked against {SKILL_CHECKED_VERSION}; you have {installed}. "
              + ("Some names it uses may not exist in your version." if older
                 else "Newer features may exist that the skill does not list."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
