#!/usr/bin/env python3
"""
live_smoke_test.py: run the SDK patterns the skills teach against a real Rhino environment. Read-only.

Usually run through:  bash claude-rhino-kit/smoke-test.sh                (claude/README.md step 4)
    python live_smoke_test.py          asks for everything, one numbered list at a time
    python live_smoke_test.py --env PROD_AWS_URL --username you@example.com \
        --project "My Test Project" --dataset "My Dataset" --dataset-version 2 --numeric Height --category Gender
                                       anything left out is still asked for

WHY
  check.sh proves the skills' code matches the SDK's signatures, but only against mocks. This proves the same
  patterns work end to end against a real Rhino server: real login, real lookups, real federated metrics.
  It applies to skills that teach rhino-health SDK code (today: claude-rhino-sdk). It doesn't use any
  skill files, so it doesn't depend on which skills exist.

WHERE IT RUNS
  The environment you pick (default PROD_AWS_URL; customer environments are listed first, Rhino-internal
  ones after). Your password is read with getpass: never shown, saved or logged.

WHAT YOU PICK
  Project, then one dataset version (each version is listed separately, newest first, with row count and
  site), then one numeric and one category column from that dataset's data schema (numeric types are marked).
  Every check runs on that single dataset version, and the exact project, dataset, version and columns are
  printed before the checks start.

WHAT IS CHECKED (each line prints PASS or FAIL)
  login                                           rh.login with the chosen environment (and MFA code if any)
  get_projects / get_project_by_name              listing projects; lookup by name returns the project
  get_project_by_name returns None for a missing name   the "check every lookup for None" rule the skill teaches
  get_datasets                                    listing the project's datasets
  read the dataset's data schema                  columns and types come from session.data_schema
  per-site Count (get_dataset_metric)             a metric on one dataset
  pooled Mean (aggregate_dataset_metric)          the multi-dataset endpoint (called with the one dataset)
  group_by with string groupings                  Count grouped by the category column
  data_filters dict with FilterType.EQUAL         a row filter on the first category value returned
  variable-level FilterVariable                   a filter applied to the metric's variable only
  BETWEEN with FilterBetweenRange(lower, upper)   the range filter shape the skill teaches
  A FAIL shows the server's HTTP status, message and trace id. Add --debug for the full traceback.

It only looks things up and computes aggregate metrics. It creates, changes and deletes nothing.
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
NUMERIC_TYPES = {"int", "integer", "float", "double", "decimal", "number", "numeric", "real", "bigint", "smallint"}


def describe_error(e):
    """One readable message. RhinoSDKException puts the server's reason on later lines, so don't cut it off."""
    status = getattr(e, "status_code", None)
    if status is None:
        text = str(e).splitlines()
        return f"{type(e).__name__}: {text[0] if text else ''}"
    detail = getattr(e, "errors", None) or getattr(e, "content", b"")
    if isinstance(detail, bytes):
        detail = detail.decode("utf-8", "replace")
    elif isinstance(detail, (list, tuple)):
        detail = "; ".join(str(x) for x in detail)
    detail = " ".join(str(detail).split())[:500]
    return f"{type(e).__name__}: HTTP {status}: {detail} (trace id {getattr(e, 'trace_id', None)})"


def check(name, fn):
    try:
        out = fn()
        results.append((name, True, ""))
        print(f"PASS  {name}")
        return out
    except Exception as e:  # noqa: BLE001
        message = describe_error(e)
        results.append((name, False, message))
        print(f"FAIL  {name}\n      {message}")
        if "--debug" in sys.argv:
            traceback.print_exc()
        return None


# Customer environments, shown first. Every other ApiEnvironment entry is for Rhino-internal use only
# (development, QA, staging, demos, local testing). PROD_API_URL is an alias of PROD_AWS_URL, so it isn't listed.
CUSTOMER_ENVS = ["PROD_AWS_URL", "PROD_GCP_URL", "PROD_US2_GCP_URL"]
DEFAULT_ENV = "PROD_AWS_URL"
HIDDEN_ENVS = {"PROD_API_URL"}


def pick(prompt, options, label, default=None):
    """Show numbered options and return the chosen one. Enter picks `default` (an index) when given."""
    for i, option in enumerate(options, 1):
        print(f"  {i:3}. {label(option)}")
    hint = f" (Enter for {default + 1})" if default is not None else ""
    while True:
        choice = input(f"{prompt}{hint}: ").strip()
        if not choice and default is not None:
            return options[default]
        if choice.isdigit() and 1 <= int(choice) <= len(options):
            return options[int(choice) - 1]
        print(f"  Type a number from 1 to {len(options)}.")


def is_numeric(field):
    return (field.type or "").strip().lower() in NUMERIC_TYPES


def choose_env(args):
    names = [a for a in dir(ApiEnvironment) if not a.startswith("_")]
    if args.env:
        if args.env not in names:
            sys.exit(f"Unknown environment {args.env}. Customer environments: {', '.join(CUSTOMER_ENVS)}")
        return args.env
    internal = sorted(n for n in names if n not in CUSTOMER_ENVS and n not in HIDDEN_ENVS)
    options = CUSTOMER_ENVS + internal
    print("Which environment?")
    print("  Customer environments (most people want 1, PROD_AWS_URL):")
    for i, env in enumerate(CUSTOMER_ENVS, 1):
        print(f"  {i:3}. {env}  ({getattr(ApiEnvironment, env)})")
    print("  Rhino-internal environments (for Rhino staff only; customers should not use these):")
    for i, env in enumerate(internal, len(CUSTOMER_ENVS) + 1):
        print(f"  {i:3}. {env}")
    while True:
        choice = input(f"Number (Enter for 1, {DEFAULT_ENV}): ").strip()
        if not choice:
            return DEFAULT_ENV
        if choice.isdigit() and 1 <= int(choice) <= len(options):
            return options[int(choice) - 1]
        print(f"  Type a number from 1 to {len(options)}.")


def choose_project(session, args):
    if args.project:
        project = check("get_project_by_name returns a project",
                        lambda: session.project.get_project_by_name(args.project) or (_ for _ in ()).throw(
                            ValueError(f"project '{args.project}' not found (names are case-sensitive)")))
        return project
    projects = check("get_projects", lambda: sorted(session.project.get_projects(), key=lambda p: p.name.lower()))
    if not projects:
        print("No projects visible to this account in this environment; stopping.")
        return None
    print("\nWhich project?")
    project = pick("Project number", projects, lambda p: p.name)
    check("get_project_by_name returns a project",
          lambda: session.project.get_project_by_name(project.name) or (_ for _ in ()).throw(
              ValueError(f"project '{project.name}' not found by name")))
    return project


def choose_dataset(session, datasets, args):
    workgroup_names = {}

    def site(d):
        wg = getattr(d, "workgroup_uid", None)
        if wg not in workgroup_names:
            try:
                workgroup_names[wg] = d.workgroup.name
            except Exception:  # noqa: BLE001 - the site name is only for display
                workgroup_names[wg] = "unknown site"
        return workgroup_names[wg]

    datasets = sorted(datasets, key=lambda d: (d.name.lower(), -(d.version or 0)))
    if args.dataset:
        matches = [d for d in datasets if args.dataset in (d.name, str(d.uid))]
        if args.dataset_version is not None:
            matches = [d for d in matches if d.version == args.dataset_version]
        if not matches:
            sys.exit(f"No dataset '{args.dataset}'" + (f" version {args.dataset_version}" if args.dataset_version
                                                       is not None else "") + " in this project.")
        return matches[0]  # newest version first
    print("\nWhich dataset? (each version is listed separately; the newest version of each comes first)")
    return pick("Dataset number", datasets,
                lambda d: f"{d.name}  v{d.version}  ({d.num_cases} rows, {site(d)})")


def choose_columns(fields, args):
    by_name = {f.name: f for f in fields}
    for given in (args.numeric, args.category):
        if given and given not in by_name:
            sys.exit(f"The dataset has no column '{given}' (names are case-sensitive). Columns: "
                     + ", ".join(by_name))
    if args.numeric and args.category:
        return by_name[args.numeric], by_name[args.category]
    print("\nColumns in this dataset (type from its data schema):")
    for i, f in enumerate(fields, 1):
        print(f"  {i:3}. {f.name}  [{f.type or 'unknown type'}]{'  <- number' if is_numeric(f) else ''}")

    def ask(prompt, suggestion):
        default = fields.index(suggestion) + 1 if suggestion else None
        hint = f" (Enter for {default}, {suggestion.name})" if default else ""
        while True:
            choice = input(f"{prompt}{hint}: ").strip()
            if not choice and default:
                return suggestion
            if choice.isdigit() and 1 <= int(choice) <= len(fields):
                return fields[int(choice) - 1]
            print(f"  Type a number from 1 to {len(fields)}.")

    numeric = by_name.get(args.numeric)
    while numeric is None:
        numeric = ask("Pick a NUMERIC measurement column, not an ID or code (e.g. Height, Age)",
                      next((f for f in fields if is_numeric(f)), None))
        if not is_numeric(numeric) and not input(
                f"  '{numeric.name}' is type '{numeric.type}', not a number, so Mean and standard deviation will "
                "fail on it. Use it anyway? (y/N): ").strip().lower().startswith("y"):
            numeric = None
    category = by_name.get(args.category)
    while category is None:
        category = ask("Pick a CATEGORY column to group by, with a few repeated values, not an ID "
                       "(e.g. Gender, Site)", None)
        if category is numeric:
            print("  Pick a different column from the numeric one.")
            category = None
    return numeric, category


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--env", help=f"ApiEnvironment name (default {DEFAULT_ENV}; customer environments: "
                                  f"{', '.join(CUSTOMER_ENVS)})")
    ap.add_argument("--username")
    ap.add_argument("--project", help="project name (otherwise pick from a list)")
    ap.add_argument("--dataset", help="dataset name or uid (otherwise pick from a list)")
    ap.add_argument("--dataset-version", type=int, help="dataset version (default: the newest)")
    ap.add_argument("--numeric", help="numeric column in that dataset (otherwise pick from a list)")
    ap.add_argument("--category", help="categorical column in that dataset (otherwise pick from a list)")
    ap.add_argument("--mfa", action="store_true", help="prompt for an MFA code")
    ap.add_argument("--debug", action="store_true")
    args = ap.parse_args()

    args.env = choose_env(args)
    url = getattr(ApiEnvironment, args.env)
    args.username = args.username or input("Your Rhino login email: ").strip()
    if not args.mfa:
        args.mfa = input("Does your account use MFA? (y/N): ").strip().lower().startswith("y")
    print(f"rhino-health {rh.__version__} -> {args.env} ({url})\n")

    kwargs = {"otp_code": input("MFA code: ")} if args.mfa else {}
    session = check("login", lambda: rh.login(username=args.username, password=getpass(), rhino_api_url=url, **kwargs))
    if session is None:
        return 1

    project = choose_project(session, args)
    if project is None:
        return 1
    check("get_project_by_name returns None for a missing name",
          lambda: session.project.get_project_by_name("__no_such_project_smoke_test__") is None or (_ for _ in ()).throw(
              AssertionError("expected None")))
    datasets = check("get_datasets", lambda: session.project.get_datasets(project.uid)) or []
    if not datasets:
        print("No datasets in this project; stopping.")
        return 1
    dataset = choose_dataset(session, datasets, args)
    schema = check("read the dataset's data schema",
                   lambda: session.data_schema.get_data_schemas([dataset.data_schema_uid])[0])
    if schema is None or not list(schema.schema_fields):
        print("Can't list this dataset's columns; stopping.")
        return 1
    numeric, category = choose_columns(list(schema.schema_fields), args)
    n, c = numeric.name, category.name
    uids = [str(dataset.uid)]
    print(f"\nTesting on: project '{project.name}', dataset '{dataset.name}' v{dataset.version} "
          f"({dataset.num_cases} rows), numeric '{n}' [{numeric.type}], category '{c}' [{category.type}]")
    print("(The 'pooled' checks call the multi-dataset endpoint with just this dataset.)\n")
    first_value = None

    check("per-site Count (get_dataset_metric)",
          lambda: session.dataset.get_dataset_metric(uids[0], Count(variable=n)).output)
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
