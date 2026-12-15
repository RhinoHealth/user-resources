#!/usr/bin/env python3
"""
Read-only smoke test: runs the patterns the rhino-sdk skill teaches against a real Rhino environment.

    python live_smoke_test.py
        (asks for anything it needs: email, environment, project, column names, password)

    or with everything on the command line:
    python live_smoke_test.py --username you@rhinofcp.com --env SOLUTIONS_GCP_URL \
        --project "My Test Project" --numeric Height --category Gender

It only looks things up and computes metrics. It creates, changes and deletes nothing.
Use a project with at least one dataset containing a numeric and a categorical column.
"""
import argparse
import sys
import traceback
from getpass import getpass

import rhino_health as rh
from rhino_health.lib.constants import ApiEnvironment
from rhino_health.lib.metrics import Count, FilterType, Mean, StandardDeviation
from rhino_health.lib.metrics.filter_variable import FilterBetweenRange, FilterVariable

results = []


def check(name, fn):
    try:
        out = fn()
        results.append((name, True, ""))
        print(f"PASS  {name}")
        return out
    except Exception as e:  # noqa: BLE001
        results.append((name, False, f"{type(e).__name__}: {e}"))
        print(f"FAIL  {name}\n      {type(e).__name__}: {str(e).splitlines()[0] if str(e) else ''}")
        if "--debug" in sys.argv:
            traceback.print_exc()
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--username")
    ap.add_argument("--env", help="ApiEnvironment constant name, e.g. SOLUTIONS_GCP_URL")
    ap.add_argument("--project", help="project name")
    ap.add_argument("--numeric", help="a numeric column present in the project's datasets")
    ap.add_argument("--category", help="a categorical column present in the project's datasets")
    ap.add_argument("--mfa", action="store_true", help="prompt for an MFA code")
    ap.add_argument("--debug", action="store_true")
    args = ap.parse_args()

    envs = sorted(a for a in dir(ApiEnvironment) if not a.startswith("_"))
    if not args.env:
        print("Which environment?")
        for i, e in enumerate(envs, 1):
            print(f"  {i:2}. {e}")
        choice = input("Number (Enter for PROD_API_URL): ").strip()
        args.env = envs[int(choice) - 1] if choice.isdigit() and 0 < int(choice) <= len(envs) else "PROD_API_URL"
    args.username = args.username or input("Your Rhino login email: ").strip()
    args.project = args.project or input("Project name to test with: ").strip()
    args.numeric = args.numeric or input("A numeric column in that project's datasets (e.g. Height): ").strip()
    args.category = args.category or input("A categorical column (e.g. Gender): ").strip()
    if not args.mfa:
        args.mfa = input("Does your account use MFA? (y/N): ").strip().lower().startswith("y")

    url = getattr(ApiEnvironment, args.env, None)
    if url is None:
        sys.exit(f"Unknown environment {args.env}. Options: "
                 + ", ".join(a for a in dir(ApiEnvironment) if not a.startswith("_")))
    print(f"rhino-health {rh.__version__} -> {args.env} ({url})\n")

    kwargs = {"otp_code": input("MFA code: ")} if args.mfa else {}
    session = check("login", lambda: rh.login(username=args.username, password=getpass(), rhino_api_url=url, **kwargs))
    if session is None:
        return 1

    project = check("get_project_by_name returns a project",
                    lambda: session.project.get_project_by_name(args.project) or (_ for _ in ()).throw(
                        ValueError(f"project '{args.project}' not found")))
    if project is None:
        return 1
    check("get_project_by_name returns None for a missing name",
          lambda: session.project.get_project_by_name("__no_such_project_smoke_test__") is None or (_ for _ in ()).throw(
              AssertionError("expected None")))
    datasets = check("get_datasets", lambda: session.project.get_datasets(project.uid)) or []
    if not datasets:
        print("No datasets in this project; stopping.")
        return 1
    uids = [str(d.uid) for d in datasets]
    print(f"      {len(uids)} dataset(s)")

    n, c = args.numeric, args.category
    first_value = None

    def per_site():
        return session.dataset.get_dataset_metric(uids[0], Count(variable=n)).output

    check("per-site Count (get_dataset_metric)", per_site)
    pooled = check("pooled Mean (aggregate_dataset_metric)",
                   lambda: session.project.aggregate_dataset_metric(uids, Mean(variable=n)))
    if pooled is not None:
        print(f"      output={pooled.output} warnings={pooled.warnings}")
    grouped = check("group_by with string groupings",
                    lambda: session.project.aggregate_dataset_metric(
                        uids, Count(variable=n, group_by={"groupings": [c]})).output)
    if isinstance(grouped, dict) and grouped:
        first_value = next(iter(grouped))
        print(f"      groups: {list(grouped)[:5]}")
    if first_value is not None:
        check("data_filters dict with FilterType.EQUAL",
              lambda: session.project.aggregate_dataset_metric(uids, Mean(
                  variable=n,
                  data_filters=[{"filter_column": c, "filter_value": first_value, "filter_type": FilterType.EQUAL}],
              )).output)
        check("variable-level FilterVariable",
              lambda: session.project.aggregate_dataset_metric(uids, Mean(
                  variable=FilterVariable(data_column=n, filter_column=c, filter_value=first_value,
                                          filter_type=FilterType.EQUAL))).output)
    check("BETWEEN with FilterBetweenRange(lower, upper)",
          lambda: session.project.aggregate_dataset_metric(uids, StandardDeviation(
              variable=n,
              data_filters=[{"filter_column": n, "filter_type": FilterType.BETWEEN,
                             "filter_value": FilterBetweenRange(
                                 lower={"filter_value": -1e12, "filter_type": FilterType.GREATER_THAN_EQUAL},
                                 upper={"filter_value": 1e12, "filter_type": FilterType.LESS_THAN_EQUAL})}],
          )).output)

    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)} passed, {len(failed)} failed")
    print("RESULT: ALL CHECKS PASSED" if not failed else "RESULT: SOME CHECKS FAILED (see FAIL lines above)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
